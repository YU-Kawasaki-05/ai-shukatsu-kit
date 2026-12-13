"""Audit rules R1–R14 (SPEC §5).

Severity: R1–R5 are errors (``--strict`` makes them exit 2); R6–R10 are
warnings (always exit 0). R11 (coverage) defaults to warn but is configurable
to error via ``data/config.yaml`` ``audit.coverage`` — an error there blocks
``--strict`` but is never a ``--ci`` blocker (not in ``CI_BLOCKING_RULES``).
Non-strict runs display everything and exit 0.

``--ci`` mode (SPEC §3 extension) blocks a build only on
R1/R2/R4/R5 errors. R3 (期限切れdeadline) は運用課題であってCIブロッカーには
しない — 期限切れはデータの手入れで解消すべき事象で、CIをその都度赤にすると
「常時赤」で意味を失うため、error 表示のまま exit 0 で通す。

R10 (view hand-edit detection) runs by default: every view is registered
in ``tools.jh.views.GENERATORS``, so R10 regenerates them in memory and warns on
any built view whose on-disk bytes differ. Views not yet built are skipped —
absence is not a hand-edit. The legacy ``--check-views`` flag is retained for
compatibility but is now a no-op.
"""

import re

import yaml

from . import yamlio
from .build import generate_views, load_context
from .schema import validate_company, validate_event, validate_tasks
from .store import Store
from .util import local_date, now_jst, parse_dt

ERROR_RULES = {"R1", "R2", "R3", "R4", "R5"}
# CIをブロックするerrorルール。R3(期限切れ)は運用課題のため除外し表示のみ通す。
CI_BLOCKING_RULES = ERROR_RULES - {"R3"}

# --- R5 secret patterns -------------------------------------------------
_SECRET_PATTERNS = [
    ("phone", re.compile(r"(?<!\d)0\d{1,4}-\d{1,4}-\d{3,4}(?!\d)")),
    ("phone", re.compile(r"(?<!\d)0[789]0\d{8}(?!\d)")),
    ("phone", re.compile(r"\+81[-\d]{9,}")),
    ("postal", re.compile(r"〒\s*\d{3}-?\d{4}")),
    # 文脈なしの `\d{3}-\d{4}` は数値レンジ（例「年収900-1200万」）を誤検知するため、
    # 同一行に住所・郵便番号の文脈がある場合のみ検知する。〒付きは上のパターンが拾う。
    (
        "postal",
        re.compile(r"(?<!\d)\d{3}-\d{4}(?!\d)"),
        re.compile(r"〒|郵便番号|住所|[都道府県].{0,20}[市区町村]"),
    ),
    # : 語だけの出現は漏洩ではないため、代入記号を伴って
    # 値が続く場合のみ検知する。語だけを拾っていた頃は「ログイン画面(ID/PASSWORD)」
    # （画面構成の説明）や「個別応募者ページ ID/パスワードは保存しない」（方針の記述）を
    # error と判定し、追記専用の data/events/ では訂正できないため CI が恒久的に赤だった。
    # 値は lookahead で確認するだけでマッチに含めない（_mask が末尾2文字を残すため、
    # 含めると値の先頭1文字がレポートに露出する）。
    (
        "keyword",
        re.compile(
            r"(?:パスワード|受験ID|受験番号|password)\s*[:：=＝](?=\s*\S)",
            re.IGNORECASE,
        ),
    ),
    ("address", re.compile(r"[都道府県].{0,15}[市区町村].{0,12}\d+\s*[-−丁目番地号]")),
    # Google Calendar イベントID（base32hex 26桁・前後が英数字でない）。
    ("calendar_id", re.compile(r"(?<![A-Za-z0-9])[a-v0-9]{26}(?![A-Za-z0-9])")),
]

# 住所・郵便番号は error にしない。
# 企業の所在地（勤務地）は重要な判断軸で data/ に正当に記録されるため、
# error にすると `--strict` が恒久的に赤くなる（本社所在地を理由欄に書いただけで error になる等）。
# パスワード・受験ID・電話番号・calendar_id は回収不能な漏洩なので error 据え置き。
_WARN_ONLY_SECRET_NAMES = {"address", "postal"}


class Finding:
    def __init__(self, rule, message, severity=None):
        self.rule = rule
        self.message = message
        # severity明示指定は per-finding の格下げ/格上げに使う（例: R5のlegacy引用はwarn）
        self.severity = severity or ("error" if rule in ERROR_RULES else "warn")

    def __str__(self):
        tag = "ERROR" if self.severity == "error" else "warn "
        return f"[{self.rule}] {tag} {self.message}"


def _load_raw_companies(repo):
    """Load each company file resiliently. Returns (rows, parse_errors).

    rows: list of (id_from_filename, data_or_None). parse_errors: R1 messages.
    """
    rows = []
    errors = []
    d = repo.companies_dir
    if not d.exists():
        return rows, errors
    for path in sorted(d.glob("*.yaml")):
        cid = path.stem
        try:
            with path.open("r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as exc:
            errors.append(f"{path.name}: YAML parse error: {exc}")
            rows.append((cid, None))
            continue
        rows.append((cid, data))
    return rows, errors


def _resolve_ref_date(as_of=None):
    """R3/R11の日付経過判定に使う基準日を返す（JST暦日）。

    以前は「イベントログ全体で最後に書き込まれた時刻」を基準日にしていたため、
    誰も書き込まない期間は基準日が凍結して警告が出ず、久々に何か書き込むと基準日が
    一気に進んで蓄積分が噴出する逆転構造になっていた。基準日は常に実行時の今日を使う。
    ``as_of``（``YYYY-MM-DD``）を渡すと過去データの検証・テストのために固定できる。
    """
    if as_of:
        return local_date(parse_dt(as_of)[0])
    return local_date(now_jst())


def run_audit(repo, strict=False, check_views=False, ci=False, as_of=None):
    findings = []
    store = Store(repo)

    rows, parse_errors = _load_raw_companies(repo)
    companies = [d for _cid, d in rows if isinstance(d, dict)]
    company_ids = {d.get("id") for d in companies if isinstance(d.get("id"), str)}

    for msg in parse_errors:
        findings.append(Finding("R1", msg))

    ref_date = _resolve_ref_date(as_of)

    _rule_r1_r4_r8_companies(rows, findings)
    _rule_r1_r8_tasks(store, findings)
    _rule_r1_events(store, findings)
    _rule_r1_morning_cards(store, findings)
    _rule_r2(repo, store, company_ids, findings)
    _rule_r3(companies, store, findings, ref_date)
    _rule_r5(repo, findings)
    _rule_r6(companies, findings)
    _rule_r7(companies, findings)
    _rule_r8_duplicate_companies(rows, findings)
    _rule_r9(store, company_ids, findings)
    _rule_r11(companies, store, findings, ref_date)
    _rule_r12(repo, companies, findings)
    _rule_r13(companies, findings)
    _rule_r14(companies, findings)

    r10_note = _rule_r10(repo, findings, check_views)

    has_error = any(f.severity == "error" for f in findings)
    ci_blocking = any(
        f.severity == "error" and f.rule in CI_BLOCKING_RULES for f in findings
    )
    if ci:
        exit_code = 2 if ci_blocking else 0
    elif strict:
        exit_code = 2 if has_error else 0
    else:
        exit_code = 0
    return findings, exit_code, r10_note


def _rule_r1_r4_r8_companies(rows, findings):
    for cid, data in rows:
        if not isinstance(data, dict):
            continue
        for msg in validate_company(data, expected_id=cid):
            rule = "R4" if "(R4)" in msg else "R1"
            findings.append(Finding(rule, f"{cid}: {msg}"))


def _rule_r1_r8_tasks(store, findings):
    try:
        tasks = store.load_tasks()
    except Exception as exc:  # noqa: BLE001 - surface as R1
        findings.append(Finding("R1", f"tasks.yaml: {exc}"))
        return
    for msg in validate_tasks(tasks):
        rule = "R8" if "(R8)" in msg else "R1"
        findings.append(Finding(rule, msg))


def _rule_r1_events(store, findings):
    try:
        events = store.load_events()
    except Exception as exc:  # noqa: BLE001
        findings.append(Finding("R1", f"events: {exc}"))
        return
    for ev in events:
        for msg in validate_event(ev):
            findings.append(Finding("R1", f"event {ev.get('ts', '?')}: {msg}"))


def _rule_r1_morning_cards(store, findings):
    """朝の報告・承認のカードで読めないもの（today.html の下にも出る）。"""
    _rows, bad_morning = store.load_morning()
    for name in bad_morning:
        findings.append(Finding("R1", f"notes/todos/morning/{name}: 読めません（形が違う）"))
    _cards, bad_cards = store.load_cards()
    for name in bad_cards:
        findings.append(Finding("R1", f"notes/todos/承認待ち/{name}: 読めません（frontmatter が壊れている）"))


def _rule_r2(repo, store, company_ids, findings):
    try:
        tasks = store.load_tasks()
    except Exception:  # noqa: BLE001 - reported by R1
        tasks = []
    for t in tasks:
        if not isinstance(t, dict):
            continue
        comp = t.get("company")
        if comp and comp != "-" and comp not in company_ids:
            findings.append(
                Finding("R2", f"task {t.get('id')!r}: company {comp!r} does not exist")
            )
    for _cid, data in _iter_company_dicts(store):
        links = data.get("links") or {}
        research = links.get("research")
        if research and not repo.resolve(research).exists():
            findings.append(
                Finding("R2", f"{data.get('id')}: links.research not found: {research}")
            )


def _iter_company_dicts(store):
    for cid in store.company_ids():
        try:
            data = store.load_company(cid)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(data, dict):
            yield cid, data


def _rule_r3(companies, store, findings, ref_date):
    try:
        tasks = store.load_tasks()
    except Exception:  # noqa: BLE001
        tasks = []
    open_by_company = {}
    for t in tasks:
        if isinstance(t, dict) and t.get("kind") != "done" and t.get("company"):
            open_by_company.setdefault(t["company"], []).append(t)

    for c in companies:
        cid = c.get("id")
        for d in c.get("deadlines") or []:
            if d.get("done"):  # 完了済み締切はR3の対象外
                continue
            try:
                ddate = local_date(parse_dt(d["date"])[0])
            except (ValueError, KeyError, TypeError):
                continue
            if ddate >= ref_date:
                continue
            if not (c.get("stage") or "").strip():
                findings.append(
                    Finding(
                        "R3",
                        f"{cid}: deadline {d['date']} passed but stage is empty",
                    )
                )
            for t in open_by_company.get(cid, []):
                if not t.get("due"):
                    continue
                try:
                    tdue = local_date(parse_dt(t["due"])[0])
                except (ValueError, TypeError):
                    continue
                if tdue <= ddate:
                    findings.append(
                        Finding(
                            "R3",
                            f"{cid}: task {t.get('id')!r} incomplete for passed "
                            f"deadline {d['date']}",
                        )
                    )


def _rule_r5(repo, findings):
    files = []
    if repo.data_dir.exists():
        files += sorted(repo.data_dir.rglob("*.yaml"))
        files += sorted(repo.data_dir.rglob("*.jsonl"))
    for rel in ("notes/todos/digest.md", "notes/todos/jobhunt.ics"):
        p = repo.resolve(rel)
        if p.exists():
            files.append(p)
    if repo.morning_dir.exists():
        files += sorted(repo.morning_dir.glob("*.json"))
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if path.suffix == ".jsonl":
            # JSONLは行単位で判定。type=legacy行（旧tracker原文の引用）は
            # mainに既存のテキストであり新規漏洩ではないため warn に格下げし、
            # パターンごとに集約して報告する（SPEC §5 R5）。
            hits = {}
            for lineno, line in enumerate(text.splitlines(), 1):
                is_legacy = '"type": "legacy"' in line
                for name, m in _scan_secrets(line):
                    key = (name, is_legacy)
                    if key not in hits:
                        hits[key] = [0, lineno, _mask(m.group(0))]
                    hits[key][0] += 1
            for (name, is_legacy), (count, first, masked) in sorted(hits.items()):
                sev = "warn" if (is_legacy or name in _WARN_ONLY_SECRET_NAMES) else None
                suffix = "（legacy引用・新規漏洩ではない/要目視）" if is_legacy else ""
                findings.append(
                    Finding(
                        "R5",
                        f"{_relname(repo, path)}: possible {name} leak "
                        f"({masked}) x{count} first@L{first}{suffix}",
                        severity=sev,
                    )
                )
        else:
            # 文脈つきパターンの判定単位をJSONLと揃えるため行単位で走査する。
            # 報告はパターン種別ごとに1件だが、**件数と最初の行番号を出す**
            # （JSONL経路と同形式）。以前は1件目の存在だけを告げていたため、同じ種別が
            # 複数あると2件目以降が見えず、1件直して再監査したときに「消えた」と
            # 誤解しうる状態だった。
            hits = {}
            for lineno, line in enumerate(text.splitlines(), 1):
                for name, m in _scan_secrets(line):
                    if name not in hits:
                        hits[name] = [0, lineno, _mask(m.group(0))]
                    hits[name][0] += 1
            for name, (count, first, masked) in sorted(hits.items()):
                findings.append(
                    Finding(
                        "R5",
                        f"{_relname(repo, path)}: possible {name} leak "
                        f"({masked}) x{count} first@L{first}",
                        severity="warn" if name in _WARN_ONLY_SECRET_NAMES else None,
                    )
                )


def scan_text_for_secrets(text):
    """複数行テキストから秘匿情報の疑いを ``[(name, matched_text), ...]`` で返す。

    **リポジトリ外（CI等）から秘匿検査を呼ぶときは必ずこの公開関数を使う。**
    `_SECRET_PATTERNS` を直接アンパックしてはならない — 要素数はパターン仕様の
    変更で増え、アンパックすると
    `ValueError: too many values to unpack` で落ちる。

    3要素パターンは同一行に文脈語が必要なため、行単位で走査する。
    """
    out = []
    for line in str(text).splitlines():
        for name, m in _scan_secrets(line):
            out.append((name, m.group(0)))
    return out


def _scan_secrets(line):
    """Yield (name, match) for each secret pattern hitting `line`.

    3要素のパターンは第3要素が同一行に必要な文脈正規表現。
    """
    for entry in _SECRET_PATTERNS:
        name, pat = entry[0], entry[1]
        context = entry[2] if len(entry) > 2 else None
        if context is not None and not context.search(line):
            continue
        m = pat.search(line)
        if m:
            yield name, m


def _mask(s):
    if len(s) <= 4:
        return "*" * len(s)
    return s[:2] + "*" * (len(s) - 4) + s[-2:]


def _relname(repo, path):
    try:
        return str(path.relative_to(repo.root))
    except ValueError:
        return str(path)


def _rule_r6(companies, findings):
    # Interpret SPEC's "tier=△" (not a valid tier) as a low tier: 🛡 or ✕.
    low_tiers = {"🛡", "✕"}
    for c in companies:
        axes = c.get("axes") or {}
        if axes.get("m") == 5 and c.get("tier") in low_tiers and not (c.get("flags") or []):
            findings.append(
                Finding(
                    "R6",
                    f"{c.get('id')}: m=5 but tier={c.get('tier')} with no flags "
                    f"justifying the low rating",
                )
            )


def _rule_r7(companies, findings):
    for c in companies:
        if c.get("lane") in ("now", "active") and not (c.get("next_action") or "").strip():
            findings.append(
                Finding("R7", f"{c.get('id')}: lane={c.get('lane')} but next_action is empty")
            )


def _rule_r8_duplicate_companies(rows, findings):
    by_id = {}
    for cid, data in rows:
        if isinstance(data, dict) and isinstance(data.get("id"), str):
            by_id.setdefault(data["id"], []).append(cid)
    for id_field, files in sorted(by_id.items()):
        if len(files) > 1:
            findings.append(
                Finding("R8", f"duplicate company id {id_field!r} in files {sorted(files)}")
            )


def _rule_r9(store, company_ids, findings):
    try:
        events = store.load_events()
    except Exception:  # noqa: BLE001
        return
    for ev in events:
        comp = ev.get("company")
        if comp and comp not in company_ids:
            findings.append(
                Finding("R9", f"event {ev.get('ts', '?')}: company {comp!r} does not exist")
            )


def _coverage_severity(store):
    """R11 severity from config (audit.coverage). 既定 warn。error 設定時は
    ERROR_RULES 相当（--strict でブロック）だが CI_BLOCKING_RULES には含めない。"""
    try:
        cfg = store.load_config()
    except Exception:  # noqa: BLE001
        return "warn"
    audit_cfg = cfg.get("audit") if isinstance(cfg, dict) else None
    if isinstance(audit_cfg, dict) and audit_cfg.get("coverage") == "error":
        return "error"
    return "warn"


def _has_future_open_deadline(c, ref_date):
    for d in c.get("deadlines") or []:
        if d.get("done"):
            continue
        try:
            if local_date(parse_dt(d["date"])[0]) >= ref_date:
                return True
        except (ValueError, KeyError, TypeError):
            continue
    return False


def _rule_r11(companies, store, findings, ref_date):
    """R11 締切カバレッジ。

    a) tier≠✕/lane≠done で deadline_status 無し b) unpublished/access_required/
    closed で checked または next_check 欠落 c) access_required に未完の company
    一致タスク無し d) confirmed に未来の未完 deadline 無し e) next_check が基準日
    より過去 f) not_target に reason/decided_by 欠落。severity は config で制御。

    基準日（``ref_date``）は実行時のJST今日。放置期間の長さで感度が変わらない。
    """
    sev = _coverage_severity(store)
    try:
        tasks = store.load_tasks()
    except Exception:  # noqa: BLE001
        tasks = []
    open_companies = {
        t["company"]
        for t in tasks
        if isinstance(t, dict) and t.get("kind") != "done" and t.get("company")
    }

    def add(cid, msg):
        findings.append(Finding("R11", f"{cid}: {msg}", severity=sev))

    for c in companies:
        if c.get("tier") == "✕" or c.get("lane") == "done":
            continue
        cid = c.get("id")
        ds = c.get("deadline_status")
        if not isinstance(ds, dict) or not ds.get("state"):
            add(cid, "deadline_status 未設定（tier≠✕・lane≠done は分類必須）")
            continue
        state = ds.get("state")
        if state in ("unpublished", "access_required", "closed"):
            if not ds.get("checked") or not ds.get("next_check"):
                add(cid, f"state={state} だが checked/next_check が欠落")
        if state == "access_required" and cid not in open_companies:
            add(cid, "access_required だが未完の本人確認タスク（company一致）がない")
        if state == "confirmed" and not _has_future_open_deadline(c, ref_date):
            add(cid, "confirmed だが未来の未完 deadline がない")
        if state == "not_target":
            if not ds.get("reason") or not ds.get("decided_by"):
                add(cid, "not_target だが reason/decided_by が欠落")
        nc = ds.get("next_check")
        if nc and ref_date:
            try:
                if local_date(parse_dt(nc)[0]) < ref_date:
                    add(cid, f"next_check {nc} が基準日 {ref_date.isoformat()} を過ぎている")
            except (ValueError, TypeError):
                pass


_R12_MAP_PATH = "notes/career-strategy/role-based-target-map.md"
_R12_SYMBOLS = {"◎", "○", "🎫", "🛡", "✕"}


def _r12_norm(s):
    """会社名の照合用正規化: 括弧書き・空白・中黒を除去。"""
    s = re.sub(r"[（(].*?[)）]", "", s or "")
    return re.sub(r"[\s・]", "", s)


def _rule_r14(companies, findings):
    """R14 巡回先の欠落。

    `portal=not_applicable` の会社は**企業応募者ページが存在しない**。応募は外部ATS
    （外部の採用管理サービス）や自社careersで完結するため、
    **登録しても募集告知メールが来ない**。求人が黙って増減する。
    したがってこの会社群は**求人一覧URLの定期巡回が唯一の検出手段**であり、
    `watch_urls` が空だと募集を検出する手段がゼロになる。
    """
    for c in companies:
        if not isinstance(c, dict):
            continue
        if c.get("tier") == "✕" or c.get("lane") == "done":
            continue
        if c.get("portal") != "not_applicable":
            continue
        if c.get("watch_urls"):
            continue
        findings.append(
            Finding(
                "R14",
                f"{c.get('id')}: portal=not_applicable だが watch_urls が空"
                "（通知が来ない会社なのに巡回先が無く、募集を検出できない）",
            )
        )


def _rule_r13(companies, findings):
    """R13 応募者ページ登録の未突合。

    多くの企業は募集を**応募者ページ登録者にのみ告知**する。
    つまり `deadline_status.state=access_required`（＝ログインしないと窓が見えない）
    なのに未登録だと、**公開ページにもメールにも出ない窓を構造的に取りこぼす。**

    `portal` が `registered` でない access_required 社を警告する。
    `not_applicable`（外部ATSで完結）も警告対象にする — access_required と
    not_applicable が同時に立つのは分類の矛盾であり、どちらかが誤っている。
    """
    for c in companies:
        if not isinstance(c, dict):
            continue
        if c.get("tier") == "✕" or c.get("lane") == "done":
            continue
        ds = c.get("deadline_status") or {}
        if ds.get("state") != "access_required":
            continue
        portal = c.get("portal") or "unknown"
        if portal == "registered":
            continue
        if portal == "not_applicable":
            msg = ("access_required だが portal=not_applicable "
                   "（ログイン必須と外部ATS完結は両立しない。どちらかが誤り）")
        else:
            msg = (f"access_required だが portal={portal} "
                   "（未登録だと募集告知が届かず窓を取りこぼす）")
        findings.append(Finding("R13", f"{c.get('id')}: {msg}"))


def _rule_r12(repo, companies, findings):
    """R12 戦略マップドリフト。

    ``role-based-target-map.md`` の role value（職種価値）と正本 tier
    （応募戦略区分）は意味が異なるため一致を強制しない。ただし
    role value=◎ の行だけは「本命候補が正本で埋もれる」事故の元なので、
    a) 正本に会社が存在しない b) 正本 tier が ◎ でない、を warn で可視化する
    （裁定待ちの提案であれば警告のまま置いてよい。正本が常に正）。
    """
    path = repo.resolve(_R12_MAP_PATH)
    if not path.exists():
        return
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    lookup = {}
    for c in companies:
        for key in (c.get("id"), c.get("name")):
            if isinstance(key, str) and key:
                lookup[_r12_norm(key)] = c
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [x.strip() for x in stripped.strip("|").split("|")]
        if len(cells) < 3 or not cells[0] or set(cells[0]) <= set("-: "):
            continue
        symbol = next((x for x in cells[1:] if x in _R12_SYMBOLS), None)
        if symbol != "◎":
            continue
        name = cells[0]
        n = _r12_norm(name)
        comp = lookup.get(n)
        if comp is None and n:
            comp = next(
                (v for k, v in sorted(lookup.items()) if n in k or k in n), None
            )
        if comp is None:
            findings.append(
                Finding(
                    "R12",
                    f"戦略マップ role value=◎「{name}」が正本 data/companies に無い"
                    "（登録漏れか名称揺れを確認）",
                )
            )
        elif comp.get("tier") != "◎":
            findings.append(
                Finding(
                    "R12",
                    f"「{name}」: role value=◎ だが正本 tier={comp.get('tier')}"
                    "（本人裁定待ちの提案なら維持可。正本が正）",
                )
            )


def _rule_r10(repo, findings, check_views=True):
    # R10 runs by default now that all views are registered. ``check_views``
    # is kept for signature/CLI compatibility but no longer gates the check.
    ctx = load_context(repo)
    # today.html は基準時刻（JH_TODAY_NOW）を先頭の `<!-- now: … -->` に刻む。
    # 再生成にはその値を使う（使わないと、見回りの直後以外は毎回差が出る）。
    today_file = repo.resolve("notes/todos/today.html")
    if today_file.exists():
        m = re.search(r"<!-- now: (\S+) -->", today_file.read_text(encoding="utf-8", errors="replace"))
        if m and m.group(1) != "none":
            try:
                ctx.today_now_override = parse_dt(m.group(1))[0]
            except (ValueError, TypeError):
                pass
    outputs = generate_views(ctx)
    checked = 0
    for relpath, expected in outputs.items():
        target = repo.resolve(relpath)
        if not target.exists():
            continue  # never built yet — absence is not a hand-edit
        checked += 1
        # Read raw so CRLF (ics) survives; Path.read_text would normalise newlines.
        if target.read_bytes() != expected.encode("utf-8"):
            findings.append(
                Finding("R10", f"{relpath}: on-disk content differs from build output")
            )
    return f"R10 checked {checked}/{len(outputs)} built views for hand-edits."
