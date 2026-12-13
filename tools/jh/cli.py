"""jh command-line interface (SPEC §3).

Write commands validate, mutate ``data/`` and then auto-``build`` (unless
``--no-build``), all under an exclusive ``.jh.lock``. Exit codes: 0 success,
2 validation error, 1 other error.
"""

import argparse
import sqlite3
import sys

from .build import do_build
from .errors import JhError, ValidationError
from .lock import file_lock
from .repo import Repo, find_root
from .morning import parse_input as parse_morning_input
from .morning import write_morning
from .schema import DEADLINE_KINDS, TASK_OWNERS
from .schema import DEADLINE_STATES as SCHEMA_DEADLINE_STATES
from .store import Store
from .util import now_iso, parse_dt, today_ymd

WRITE_CMDS = {
    "company",
    "set",
    "deadline",
    "deadline-done",
    "deadline-undone",
    "deadline-status",
    "deadline-edit",
    "deadline-remove",
    "event",
    "submit",
    "result",
    "task",
    "morning",
}

INT_DOTPATHS = {"cluster", "axes.w", "axes.f", "axes.m", "axes.e", "axes.r"}
# 文字列配列フィールド。`jh set` では CSV / JSON配列のどちらでも指定できる。
LIST_DOTPATHS = {"flags", "watch_urls"}
_TASK_BOOL_KEYS = {"applyDecision", "locked"}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def make_event(ts, company, etype, payload=None, note=None, by="agent"):
    ev = {"ts": ts}
    if company:
        ev["company"] = company
    ev["type"] = etype
    if payload:
        ev["payload"] = payload
    if note:
        ev["note"] = note
    ev["by"] = by
    return ev


def parse_axes(spec):
    if not spec:
        return {"w": 3, "f": 3, "m": 3, "e": 3, "r": 3}
    parts = [p.strip() for p in spec.split(",")]
    if len(parts) != 5:
        raise ValidationError("--axes must be 5 comma-separated ints: w,f,m,e,r")
    try:
        vals = [int(p) for p in parts]
    except ValueError:
        raise ValidationError("--axes values must be integers")
    return dict(zip(["w", "f", "m", "e", "r"], vals))


def parse_layer(raw):
    return float(raw) if "." in str(raw) else int(raw)


def parse_kv(pairs):
    out = {}
    for item in pairs or []:
        key, sep, val = item.partition("=")
        if not sep:
            raise ValidationError(f"expected key=value, got {item!r}")
        out[key.strip()] = val
    return out


def set_dotpath(d, key, value):
    parts = key.split(".")
    cur = d
    for p in parts[:-1]:
        nxt = cur.get(p)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[p] = nxt
        cur = nxt
    cur[parts[-1]] = value


def parse_string_list(key, raw):
    """CSV または JSON配列を文字列リストへ。

    `flags=A,B` と `flags=["A","B"]` の両方を受ける。後者も
    実際に試されるため、黙って1要素の文字列にせず正しく解釈する。
    """
    s = raw.strip()
    if s.startswith("["):
        try:
            import json

            value = json.loads(s)
        except ValueError:
            raise ValidationError(f"{key}: JSON配列として解釈できません: {raw!r}")
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise ValidationError(f"{key}: must be a list of strings, got {raw!r}")
        items = value
    else:
        items = s.split(",")
    return [x.strip() for x in items if x.strip()]


def coerce_company_value(key, raw):
    if key in INT_DOTPATHS:
        try:
            return int(raw)
        except ValueError:
            raise ValidationError(f"{key} must be an integer, got {raw!r}")
    if key == "layer":
        try:
            return parse_layer(raw)
        except ValueError:
            raise ValidationError(f"layer must be a number, got {raw!r}")
    if key in LIST_DOTPATHS:
        return parse_string_list(key, raw)
    return raw


def coerce_task_value(key, raw):
    if key in _TASK_BOOL_KEYS:
        low = raw.strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
        raise ValidationError(f"{key} must be a boolean")
    if key == "due" and raw.strip().lower() in ("", "null", "none"):
        return None
    return raw


def _autobuild(repo, args):
    if not getattr(args, "no_build", False):
        do_build(repo)


# --------------------------------------------------------------------------
# write commands
# --------------------------------------------------------------------------
def cmd_company_add(repo, args):
    store = Store(repo)
    if store.company_exists(args.id):
        raise JhError(f"company already exists: {args.id}")
    data = {
        "id": args.id,
        "name": args.name,
        "cluster": args.cluster,
        "tier": args.tier,
        "axes": parse_axes(args.axes),
        "lane": args.lane,
        "flags": [],
        "updated": today_ymd(),
    }
    if args.layer is not None:
        data["layer"] = parse_layer(args.layer)
    for attr in ("stage", "next_action", "win_path", "concerns", "note"):
        val = getattr(args, attr, None)
        if val:
            data[attr] = val
    store.save_company(data)
    _autobuild(repo, args)
    print(f"added company: {args.id}")
    return 0


def cmd_set(repo, args):
    store = Store(repo)
    data = store.load_company(args.id)
    for kv in args.kv:
        key, sep, raw = kv.partition("=")
        if not sep:
            raise ValidationError(f"expected key=value, got {kv!r}")
        set_dotpath(data, key.strip(), coerce_company_value(key.strip(), raw))
    data["updated"] = today_ymd()
    store.save_company(data, expected_id=args.id)
    _autobuild(repo, args)
    print(f"updated company: {args.id}")
    return 0


def cmd_deadline(repo, args):
    store = Store(repo)
    data = store.load_company(args.id)
    try:
        parse_dt(args.date)
    except ValueError:
        raise ValidationError(f"invalid date: {args.date!r}")
    data.setdefault("deadlines", []).append(
        {"date": args.date, "label": args.label, "kind": args.kind}
    )
    data["updated"] = today_ymd()
    store.save_company(data, expected_id=args.id)
    store.append_event(
        make_event(
            now_iso(),
            args.id,
            "deadline_set",
            {"date": args.date, "label": args.label, "kind": args.kind},
        )
    )
    _autobuild(repo, args)
    print(f"deadline added to {args.id}: {args.date} {args.label}")
    return 0


def cmd_event(repo, args):
    store = Store(repo)
    company = None if args.id == "-" else args.id
    if company and not store.company_exists(company):
        raise JhError(f"company not found: {company}")
    store.append_event(
        make_event(now_iso(), company, args.type, parse_kv(args.payload), args.note, args.by)
    )
    _autobuild(repo, args)
    print(f"event recorded: {args.type} ({company or '-'})")
    return 0


def cmd_deadline_done(repo, args):
    """提出/完了済みの締切に done:true を付け、ビュー・R3から除外する。

    **複数マッチは既定で拒否する。** 以前は部分一致した全件を無警告で
    完了にしていたため、ラベルの注記が別の締切にも部分一致すると、
    **取りこぼした締切が「完了」として画面から消える**ことがあった。
    意図して複数を閉じるときは `--all` を明示する。
    """
    store = Store(repo)
    data = store.load_company(args.id)
    candidates = []
    for d in data.get("deadlines") or []:
        if d.get("done"):
            continue
        date_s = str(d.get("date", ""))
        label_s = str(d.get("label", ""))
        if date_s.startswith(args.match) or args.match in label_s:
            candidates.append((d, f"{date_s} {label_s}"))
    if len(candidates) > 1 and not getattr(args, "all", False):
        print(
            f"error: {args.match!r} matched {len(candidates)} open deadlines in "
            f"{args.id}. 意図した1件だけを閉じるには、より具体的な文字列"
            f"（日付 YYYY-MM-DD など）を指定してください。"
            f"全件を閉じる意図なら --all を付けてください:",
            file=sys.stderr,
        )
        for _, label in candidates:
            print(f"  - {label}", file=sys.stderr)
        return 1
    hits = []
    for d, label in candidates:
        d["done"] = True
        hits.append(label)
    if not hits:
        print(
            f"error: no open deadline matching {args.match!r} in {args.id}",
            file=sys.stderr,
        )
        return 1
    data["updated"] = today_ymd()
    store.save_company(data, expected_id=args.id)
    store.append_event(
        make_event(now_iso(), args.id, "deadline_done", {"matched": hits})
    )
    _autobuild(repo, args)
    for h in hits:
        print(f"deadline done: {h} ({args.id})")
    return 0


def cmd_deadline_undone(repo, args):
    """`deadline-done` の取り違えを戻す。

    done を付け間違えると締切がビュー・ics・R3 から消え、取りこぼしが
    「完了」として見えなくなる。events は追記専用なので訂正イベントを残す。
    こちらも複数マッチは既定で拒否する。
    """
    store = Store(repo)
    data = store.load_company(args.id)
    candidates = []
    for d in data.get("deadlines") or []:
        if not d.get("done"):
            continue
        date_s = str(d.get("date", ""))
        label_s = str(d.get("label", ""))
        if date_s.startswith(args.match) or args.match in label_s:
            candidates.append((d, f"{date_s} {label_s}"))
    if not candidates:
        print(
            f"error: no done deadline matching {args.match!r} in {args.id}",
            file=sys.stderr,
        )
        return 1
    if len(candidates) > 1 and not getattr(args, "all", False):
        print(
            f"error: {args.match!r} matched {len(candidates)} done deadlines in "
            f"{args.id}. 具体的な文字列を指定するか --all を付けてください:",
            file=sys.stderr,
        )
        for _, label in candidates:
            print(f"  - {label}", file=sys.stderr)
        return 1
    hits = []
    for d, label in candidates:
        d.pop("done", None)
        hits.append(label)
    data["updated"] = today_ymd()
    store.save_company(data, expected_id=args.id)
    payload = {"restored": hits}
    if getattr(args, "reason", None):
        payload["reason"] = args.reason
    store.append_event(
        make_event(now_iso(), args.id, "deadline_undone", payload)
    )
    _autobuild(repo, args)
    for h in hits:
        print(f"deadline restored (done を解除): {h} ({args.id})")
    return 0


def _match_deadlines(deadlines, match):
    """Indices of deadlines matched by a date prefix or a label substring."""
    hits = []
    for i, d in enumerate(deadlines):
        date_s = str(d.get("date", ""))
        label_s = str(d.get("label", ""))
        if date_s.startswith(match) or (match and match in label_s):
            hits.append(i)
    return hits


def cmd_deadline_status(repo, args):
    """deadline_status を設定（締切確認状態の構造化。SPEC §2.1/§3）。"""
    store = Store(repo)
    data = store.load_company(args.id)
    ds = {"state": args.state, "checked": args.checked or today_ymd()}
    if args.source:
        ds["source"] = args.source
    if args.next_check:
        ds["next_check"] = args.next_check
    if args.reason:
        ds["reason"] = args.reason
    if args.decided_by:
        ds["decided_by"] = args.decided_by
    data["deadline_status"] = ds
    data["updated"] = today_ymd()
    store.save_company(data, expected_id=args.id)
    store.append_event(make_event(now_iso(), args.id, "deadline_status_set", dict(ds)))
    _autobuild(repo, args)
    print(f"deadline status set for {args.id}: {args.state}")
    return 0


def cmd_deadline_edit(repo, args):
    """一致締切の属性（label/date/kind）を訂正。"""
    store = Store(repo)
    data = store.load_company(args.id)
    deadlines = data.get("deadlines") or []
    idxs = _match_deadlines(deadlines, args.match)
    if not idxs:
        print(f"error: no deadline matching {args.match!r} in {args.id}", file=sys.stderr)
        return 1
    if args.date is not None:
        try:
            parse_dt(args.date)
        except ValueError:
            raise ValidationError(f"invalid date: {args.date!r}")
    changes = []
    for i in idxs:
        d = deadlines[i]
        before = {"date": d.get("date"), "label": d.get("label"), "kind": d.get("kind")}
        if args.label is not None:
            d["label"] = args.label
        if args.date is not None:
            d["date"] = args.date
        if args.kind is not None:
            d["kind"] = args.kind
        after = {"date": d.get("date"), "label": d.get("label"), "kind": d.get("kind")}
        changes.append({"before": before, "after": after})
    data["updated"] = today_ymd()
    store.save_company(data, expected_id=args.id)
    store.append_event(make_event(now_iso(), args.id, "deadline_edit", {"changes": changes}))
    _autobuild(repo, args)
    print(f"deadline edited in {args.id}: {len(changes)} match(es)")
    return 0


def cmd_deadline_remove(repo, args):
    """一致締切を削除（payload.removed に旧値を温存）。"""
    store = Store(repo)
    data = store.load_company(args.id)
    deadlines = data.get("deadlines") or []
    idxs = set(_match_deadlines(deadlines, args.match))
    if not idxs:
        print(f"error: no deadline matching {args.match!r} in {args.id}", file=sys.stderr)
        return 1
    removed = [deadlines[i] for i in sorted(idxs)]
    data["deadlines"] = [d for i, d in enumerate(deadlines) if i not in idxs]
    data["updated"] = today_ymd()
    store.save_company(data, expected_id=args.id)
    store.append_event(make_event(now_iso(), args.id, "deadline_removed", {"removed": removed}))
    _autobuild(repo, args)
    for d in removed:
        print(f"deadline removed from {args.id}: {d.get('date')} {d.get('label')}")
    return 0


def cmd_submit(repo, args):
    store = Store(repo)
    data = store.load_company(args.id)
    doc = {"type": args.type, "question": args.question, "file": args.file}
    if args.story:
        doc["story"] = [s.strip() for s in args.story.split(",") if s.strip()]
    if args.chars is not None:
        doc["chars"] = args.chars
    doc["submitted"] = today_ymd()
    doc["result"] = "待ち"
    data.setdefault("documents", []).append(doc)
    data["updated"] = today_ymd()
    store.save_company(data, expected_id=args.id)
    store.append_event(
        make_event(
            now_iso(),
            args.id,
            "es_submitted",
            {"type": args.type, "question": args.question, "file": args.file},
        )
    )
    _autobuild(repo, args)
    print(f"submitted document for {args.id}: {args.type}")
    return 0


def cmd_result(repo, args):
    store = Store(repo)
    data = store.load_company(args.id)
    if args.stage:
        data["stage"] = args.stage
    docs = data.get("documents") or []
    if docs:
        target = next(
            (d for d in reversed(docs) if d.get("result") in (None, "", "待ち")),
            docs[-1],
        )
        target["result"] = args.result
    data["updated"] = today_ymd()
    store.save_company(data, expected_id=args.id)
    payload = {"result": args.result}
    if args.stage:
        payload["stage"] = args.stage
    store.append_event(make_event(now_iso(), args.id, "result", payload))
    _autobuild(repo, args)
    print(f"result recorded for {args.id}: {args.result}")
    return 0


def cmd_task_add(repo, args):
    store = Store(repo)
    tasks = store.load_tasks()
    if any(isinstance(t, dict) and t.get("id") == args.id for t in tasks):
        raise JhError(f"task id already exists: {args.id}")
    t = {"id": args.id, "title": args.title, "kind": args.kind, "priority": args.priority}
    if args.company:
        t["company"] = args.company
    if args.owner:
        t["owner"] = args.owner
    if args.applyDecision:
        t["applyDecision"] = True
    if args.due:
        t["due"] = args.due
    if args.dueLabel:
        t["dueLabel"] = args.dueLabel
    if args.summary:
        t["summary"] = args.summary
    if args.effort:
        t["effort"] = args.effort
    if args.link:
        t["link"] = args.link
    if args.locked:
        t["locked"] = True
    tasks.append(t)
    store.save_tasks(tasks)
    _autobuild(repo, args)
    print(f"task added: {args.id}")
    return 0


def cmd_task_done(repo, args):
    store = Store(repo)
    tasks = store.load_tasks()
    found = False
    for t in tasks:
        if isinstance(t, dict) and t.get("id") == args.id:
            t["kind"] = "done"
            found = True
    if not found:
        raise JhError(f"task not found: {args.id}")
    store.save_tasks(tasks)
    _autobuild(repo, args)
    print(f"task done: {args.id}")
    return 0


def cmd_task_set(repo, args):
    store = Store(repo)
    tasks = store.load_tasks()
    target = next((t for t in tasks if isinstance(t, dict) and t.get("id") == args.id), None)
    if target is None:
        raise JhError(f"task not found: {args.id}")
    for kv in args.kv:
        key, sep, raw = kv.partition("=")
        if not sep:
            raise ValidationError(f"expected key=value, got {kv!r}")
        key = key.strip()
        val = coerce_task_value(key, raw)
        if val is None:
            target.pop(key, None)
        else:
            target[key] = val
    store.save_tasks(tasks)
    _autobuild(repo, args)
    print(f"task updated: {args.id}")
    return 0


def cmd_morning(repo, args):
    """朝の報告を ``notes/todos/morning/<日付>.json`` に書く（形が違えば書かずに exit 2）。"""
    src = args.from_src
    if src == "-":
        if sys.stdin.isatty():
            raise ValidationError("--from -: 標準入力に JSON を渡してください（端末のままでは読めません）")
        raw = sys.stdin.read()
    else:
        try:
            with open(src, "r", encoding="utf-8") as f:
                raw = f.read()
        except (OSError, UnicodeDecodeError) as exc:
            raise JhError(f"--from: 読めません: {exc}")
    clean = parse_morning_input(raw)
    known = set(Store(repo).company_ids())
    seen = []
    for key in ("portal_failures", "good_news", "practice"):
        for item in clean.get(key, []):
            cid = item.get("company")
            if cid and cid not in known and cid not in seen:
                seen.append(cid)
    for cid in seen:
        print(f"warning: company {cid!r} は data/companies にありません（書いた上で、画面ではログインの行を作りません）",
              file=sys.stderr)
    target = write_morning(repo, clean)
    _autobuild(repo, args)
    print(f"morning written: {target.name}")
    return 0


# --------------------------------------------------------------------------
# read / build commands
# --------------------------------------------------------------------------
def cmd_build(repo, args):
    written = do_build(repo)
    print("built read model + views:")
    for rel in written:
        print(f"  {rel}")
    return 0


def cmd_audit(repo, args):
    from .audit import CI_BLOCKING_RULES, run_audit
    from .util import parse_dt

    as_of = getattr(args, "as_of", None)
    if as_of:
        try:
            parse_dt(as_of)
        except (ValueError, TypeError):
            print(f"error: invalid --as-of date {as_of!r} (expected YYYY-MM-DD)", file=sys.stderr)
            return 1

    ci = getattr(args, "ci", False)
    findings, exit_code, r10_note = run_audit(
        repo,
        strict=args.strict,
        check_views=args.check_views,
        ci=ci,
        as_of=as_of,
    )
    for f in findings:
        print(str(f))
    errors = sum(1 for f in findings if f.severity == "error")
    warns = sum(1 for f in findings if f.severity == "warn")
    print(f"— {len(findings)} findings ({errors} error, {warns} warn)")
    print(f"— {r10_note}")
    if ci:
        blocking = sum(
            1 for f in findings if f.severity == "error" and f.rule in CI_BLOCKING_RULES
        )
        r3 = sum(1 for f in findings if f.severity == "error" and f.rule == "R3")
        if exit_code == 0:
            note = f"（R3期限切れ {r3}件は運用課題として非ブロック）" if r3 else ""
            print(f"audit: OK (CI — R1/R2/R4/R5 のブロッカーなし){note}")
        else:
            print(
                f"audit: FAILED (CI — R1/R2/R4/R5 のブロッカー {blocking}件。"
                "期限切れR3は非ブロック)"
            )
    elif exit_code == 0:
        if not findings:
            print("audit: OK")
        elif errors:
            print(
                f"audit: {errors} error / {warns} warn"
                "（非strictのため exit 0。error は要対応）"
            )
        else:
            print("audit: warnings only (exit 0)")
    else:
        print("audit: FAILED (strict, R1-R5 violations)")
    return exit_code


def cmd_sql(repo, args):
    q = args.query.strip().rstrip(";").strip()
    if not q:
        print("error: empty query", file=sys.stderr)
        return 2
    if ";" in q:
        print("error: multiple statements are not allowed", file=sys.stderr)
        return 2
    head = q.lstrip("( \t\r\n").split(None, 1)[0].upper()
    if head not in ("SELECT", "WITH"):
        print("error: only SELECT/WITH queries are allowed", file=sys.stderr)
        return 2
    if not repo.index_db.exists():
        with file_lock(repo.lock_file, exclusive=True):
            if not repo.index_db.exists():
                do_build(repo)
    uri = f"file:{repo.index_db}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        cur = conn.execute(q)
        cols = [c[0] for c in cur.description] if cur.description else []
        if cols:
            print("\t".join(cols))
        for row in cur.fetchall():
            print("\t".join("" if v is None else str(v) for v in row))
    except sqlite3.Error as exc:
        print(f"error: sql: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    return 0


def cmd_doctor(repo, args):
    store = Store(repo)
    from . import SCHEMA_VERSION

    print(f"python: {sys.version.split()[0]}")
    try:
        import yaml

        print(f"PyYAML: {yaml.__version__}")
    except ImportError:
        print("PyYAML: MISSING")
    print(f"schema version: {SCHEMA_VERSION}")
    print(f"root: {repo.root}")
    print(f"data/: {'ok' if repo.data_dir.exists() else 'MISSING'}")
    print(f"lock: {repo.lock_file} (writable: {_writable(repo.lock_file.parent)})")
    print(f"index: {'present' if repo.index_db.exists() else 'absent (run jh build)'}")

    cids = store.company_ids()
    try:
        tasks = store.load_tasks()
    except JhError as exc:
        tasks = []
        print(f"tasks.yaml: ERROR {exc}")
    events = store.load_events()
    print(f"companies: {len(cids)}  tasks: {len(tasks)}  events: {len(events)}")

    orphans = _orphan_refs(repo, store, cids, tasks, events)
    if orphans:
        print("orphan references:")
        for o in orphans:
            print(f"  - {o}")
    else:
        print("orphan references: none")
    return 0


def _writable(path):
    import os

    return os.access(path if path.exists() else path.parent, os.W_OK)


def _orphan_refs(repo, store, cids, tasks, events):
    idset = set(cids)
    out = []
    for t in tasks:
        if isinstance(t, dict) and t.get("company") and t["company"] not in idset:
            out.append(f"task {t.get('id')!r} -> missing company {t['company']!r}")
    for cid in cids:
        try:
            data = store.load_company(cid)
        except JhError:
            continue
        research = (data.get("links") or {}).get("research")
        if research and not repo.resolve(research).exists():
            out.append(f"{cid} -> missing links.research {research}")
    for ev in events:
        if ev.get("company") and ev["company"] not in idset:
            out.append(f"event {ev.get('ts')} -> missing company {ev['company']!r}")
    return out


# --------------------------------------------------------------------------
# argument parser
# --------------------------------------------------------------------------
def build_parser():
    p = argparse.ArgumentParser(prog="jh", description="job-hunt OS v2 CLI")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_nobuild(sp):
        sp.add_argument("--no-build", action="store_true", help="skip auto-build")

    # company add
    pc = sub.add_parser("company", help="company operations")
    pcs = pc.add_subparsers(dest="action", required=True)
    pca = pcs.add_parser("add", help="create a company YAML")
    pca.add_argument("id")
    pca.add_argument("--name", required=True)
    pca.add_argument("--cluster", type=int, required=True)
    pca.add_argument("--tier", required=True)
    pca.add_argument("--lane", default="active")
    pca.add_argument("--axes", help="w,f,m,e,r (default 3,3,3,3,3)")
    pca.add_argument("--layer")
    pca.add_argument("--stage")
    pca.add_argument("--next-action", dest="next_action")
    pca.add_argument("--win-path", dest="win_path")
    pca.add_argument("--concerns")
    pca.add_argument("--note")
    add_nobuild(pca)

    # set
    ps = sub.add_parser("set", help="dot-path update of a company")
    ps.add_argument("id")
    ps.add_argument("kv", nargs="+", help="key=value (e.g. stage=一次面接 axes.w=5)")
    add_nobuild(ps)

    # deadline
    pd = sub.add_parser("deadline", help="append a deadline + event")
    pd.add_argument("id")
    pd.add_argument("date")
    pd.add_argument("--label", required=True)
    pd.add_argument("--kind", default="other")
    add_nobuild(pd)

    # deadline-done 
    pdd = sub.add_parser(
        "deadline-done",
        help="mark deadline(s) done — excluded from views/ics/digest/R3",
    )
    pdd.add_argument("id")
    pdd.add_argument("match", help="date prefix (YYYY-MM-DD) or label substring")
    pdd.add_argument(
        "--all", action="store_true",
        help="複数マッチを許可する（既定は拒否。 の巻き添え防止）",
    )
    add_nobuild(pdd)

    # deadline-undone 
    pdu = sub.add_parser(
        "deadline-undone",
        help="undo deadline-done — 締切をビュー/ics/R3 に戻す",
    )
    pdu.add_argument("id")
    pdu.add_argument("match", help="date prefix (YYYY-MM-DD) or label substring")
    pdu.add_argument("--reason", help="なぜ戻すのか（イベントに残す）")
    pdu.add_argument(
        "--all", action="store_true", help="複数マッチを許可する（既定は拒否）",
    )
    add_nobuild(pdu)

    # deadline-status (締切確認状態)
    pds = sub.add_parser(
        "deadline-status",
        help="set deadline_status (confirmed|unpublished|access_required|closed|not_target)",
    )
    pds.add_argument("id")
    pds.add_argument("state", choices=SCHEMA_DEADLINE_STATES)
    pds.add_argument("--source")
    pds.add_argument("--next-check", dest="next_check")
    pds.add_argument("--checked", help="last-checked date (default: today)")
    pds.add_argument("--reason")
    pds.add_argument("--decided-by", dest="decided_by", choices=["本人", "AI"])
    add_nobuild(pds)

    # deadline-edit (ラベル/日付/種別の訂正 —)
    pde = sub.add_parser("deadline-edit", help="edit matched deadline attributes")
    pde.add_argument("id")
    pde.add_argument("match", help="date prefix (YYYY-MM-DD) or label substring")
    pde.add_argument("--label")
    pde.add_argument("--date")
    pde.add_argument("--kind", choices=DEADLINE_KINDS)
    add_nobuild(pde)

    # deadline-remove (一致締切の削除)
    pdr = sub.add_parser("deadline-remove", help="remove matched deadline(s)")
    pdr.add_argument("id")
    pdr.add_argument("match", help="date prefix (YYYY-MM-DD) or label substring")
    add_nobuild(pdr)

    # event
    pe = sub.add_parser("event", help="append an event")
    pe.add_argument("id", help="company id, or '-' for none")
    pe.add_argument("type")
    pe.add_argument("--note")
    pe.add_argument("--payload", action="append", default=[], help="k=v (repeatable)")
    pe.add_argument("--by", default="agent")
    add_nobuild(pe)

    # submit
    psb = sub.add_parser("submit", help="append a document + es_submitted event")
    psb.add_argument("id")
    psb.add_argument("--type", required=True)
    psb.add_argument("--question", required=True)
    psb.add_argument("--file", required=True)
    psb.add_argument("--story")
    psb.add_argument("--chars", type=int)
    add_nobuild(psb)

    # result
    pr = sub.add_parser("result", help="record a result + event")
    pr.add_argument("id")
    pr.add_argument("result")
    pr.add_argument("--stage")
    add_nobuild(pr)

    # task
    pt = sub.add_parser("task", help="task operations")
    pts = pt.add_subparsers(dest="action", required=True)
    pta = pts.add_parser("add")
    pta.add_argument("--id", required=True)
    pta.add_argument("--title", required=True)
    pta.add_argument("--company")
    pta.add_argument("--kind", default="active")
    pta.add_argument("--owner", choices=TASK_OWNERS, help="you=あなたの番 / ai=AI の番（既定は kind で決まる）")
    pta.add_argument("--priority", default="normal")
    pta.add_argument("--due")
    pta.add_argument("--due-label", dest="dueLabel")
    pta.add_argument("--summary")
    pta.add_argument("--effort")
    pta.add_argument("--link")
    pta.add_argument("--apply-decision", dest="applyDecision", action="store_true")
    pta.add_argument("--locked", action="store_true")
    add_nobuild(pta)
    ptd = pts.add_parser("done")
    ptd.add_argument("id")
    add_nobuild(ptd)
    ptset = pts.add_parser("set")
    ptset.add_argument("id")
    ptset.add_argument("kv", nargs="+", help="key=value")
    add_nobuild(ptset)

    # morning
    pm = sub.add_parser("morning", help="朝の報告（JSON）を notes/todos/morning/ に書く")
    pm.add_argument("--from", dest="from_src", required=True, metavar="FILE|-",
                    help="JSON のファイル、または - （標準入力）")
    add_nobuild(pm)

    # build / audit / sql / doctor
    sub.add_parser("build", help="rebuild index + views")

    pa = sub.add_parser("audit", help="run audit rules R1-R11")
    pa_mode = pa.add_mutually_exclusive_group()
    pa_mode.add_argument(
        "--strict", action="store_true", help="R1-R5 のerrorで exit 2"
    )
    pa_mode.add_argument(
        "--ci",
        action="store_true",
        help="CIモード: R1/R2/R4/R5 のerrorのみ exit 2（R3期限切れは非ブロック）",
    )
    pa.add_argument("--check-views", action="store_true", help="enable R10 for registered views")
    pa.add_argument(
        "--as-of",
        metavar="YYYY-MM-DD",
        help="R3/R11の基準日を固定する（既定は実行時の今日。過去データの検証・テスト用）",
    )

    psql = sub.add_parser("sql", help="read-only SELECT against the index")
    psql.add_argument("query")

    sub.add_parser("doctor", help="environment / integrity self-check")
    return p


def dispatch(repo, args):
    cmd = args.cmd
    if cmd == "company":
        return {"add": cmd_company_add}[args.action](repo, args)
    if cmd == "task":
        return {"add": cmd_task_add, "done": cmd_task_done, "set": cmd_task_set}[args.action](
            repo, args
        )
    return {
        "set": cmd_set,
        "deadline": cmd_deadline,
        "deadline-done": cmd_deadline_done,
        "deadline-undone": cmd_deadline_undone,
        "deadline-status": cmd_deadline_status,
        "deadline-edit": cmd_deadline_edit,
        "deadline-remove": cmd_deadline_remove,
        "event": cmd_event,
        "submit": cmd_submit,
        "result": cmd_result,
        "morning": cmd_morning,
        "build": cmd_build,
        "audit": cmd_audit,
        "sql": cmd_sql,
        "doctor": cmd_doctor,
    }[cmd](repo, args)


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        repo = Repo(find_root())
    except JhError as e:
        print(f"error: {e}", file=sys.stderr)
        return e.exit_code
    try:
        if args.cmd in WRITE_CMDS or args.cmd == "build":
            with file_lock(repo.lock_file, exclusive=True):
                return dispatch(repo, args)
        return dispatch(repo, args)
    except ValidationError as e:
        for m in e.messages:
            print(f"validation error: {m}", file=sys.stderr)
        return e.exit_code
    except JhError as e:
        print(f"error: {e}", file=sys.stderr)
        return e.exit_code
