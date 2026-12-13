#!/usr/bin/env python3
"""応募者ページ（マイページ）の読み取り専用チェッカー。

なぜ必要か: 締切・合否・「未エントリー」「受検済」といった状態は、メールに書かれず
応募者ページにしか出ないことが多い。ログイン直後のトップ画面を保存して、AI が読めるようにする。

## 認証情報の扱い（厳守）
- 共通パスワードは実行時に .env の JOB_HUNT_PORTAL_PASSWORD から読むだけ。
  引数・標準出力・保存ファイルには出さない（scrub() で保存物から除去する）。
- ID とログイン URL は .private/portal-accounts.yaml に置く（雛形は templates/portal-accounts.example.yaml）。
  ここに無い会社は先に追記する（tools/portal_account_add.py）。
- .env と .private/ は gitignore 済み。`chmod 600` にしておく。

## 読み取り専用の担保
- ログインボタン以外は押さない。フォーム送信・辞退・キャンセル・申込・受検開始はしない。
- 合否の本文が「確認」ボタンの内側にある画面は、このスクリプトでは開かない。本人が手で開く（意図的な制限）。
- 画面の要素を一覧する処理（tools/portal_read.py）も、テキスト入力欄・パスワード欄の値は返さない。

## 下位ページの保存（--subpages・既定は無効）
トップだけではイベント一覧・メッセージ・アーカイブを取りこぼすので、ログイン後のトップにある
同一 origin のリンクのうち、文字がイベント・セミナー・メッセージ・お知らせ・アーカイブ等を含むものを
最大8本まで開き、本文を <key>_sub<N>.txt に保存する（select_subpage_links が選ぶ純粋関数）。
- 開くのは GET の遷移（page.goto）だけ。javascript: リンク・フォーム送信・ボタンのクリックはしない。
- 予約・申込・応募・キャンセル・送信・削除・確定・同意・ログアウト・エントリー・提出・既読化等
  （英語の語幹を含む）を、リンクの文字（全文。切ってから判定しない）かパス・クエリに含むものは開かない。
- data/url_policies.yaml の **clickable** に無いパスと forbidden は開かない
  （方針が無い方式は何も開かない。許可判定 url_ok は必須で、無ければ全拒否）。さらに下位ページ用に絞る
  （SUBPAGE_PATHS。方針ファイルは変えず、コードの中で持つ）。URL の除外語は会社の接頭辞を除いた部分にだけ掛ける。
  forbidden の緩和は本人の判断が要るので、ここで迂回しない。方針ファイルは会社ループの前に1回だけ読み、
  壊れていれば --subpages だけを無効にして警告する（top・groups の保存は続ける）。
- メッセージ・レターの個別ページ（既読になる）は開かない。一覧だけ。
- **遷移は送る前に止める**（予防）。開く前に page.request.get(max_redirects=0) で 302 の連鎖を1ホップずつ手で辿り、
  各 Location を送る前に url_allowed（同じ origin・除外語・方針）で検査する。許可外のホップが1つでもあれば、
  そのリンクは開かない。`Location` にバックスラッシュ・制御文字・タブ・改行・空白があれば、ブラウザと Python で
  読み方が違うので、検査できないものとして開かない。
  加えて page.route と context.route で、ナビゲーション要求を GET 以外・許可外なら abort する。
  `--subpages` のときだけ Service Worker をブロックする（その要求は route に来ない）。
  **限界（予防できないもの）**
  - Playwright の route は、サーバ側リダイレクトの2ホップ目以降を呼ばない。route だけでは 302 の途中を止められず、
    事前検査がその代わり。
  - 事前検査はブラウザの遷移とは別の HTTP クライアントで、**同じ URL に GET をもう1回送る（二重取得）**。
    ブラウザと違う連鎖を返すサーバでは、事前検査を通っても本番の遷移が許可外へ飛びうる。
  - **meta refresh・JS による新しい遷移**は、そこから先の 302 の2ホップ目以降を事前検査も route も見ない。
  - ナビゲーション以外の要求（ページ自身の JS が出す XHR/fetch/画像など）は止めない（止めると描画されない）。
- 付くのは <key>_sub<N>.txt/.png と、_report.json の "subpages"・"subpages_note"。
  url はホスト＋パスだけで、トークンを含むパスは伏せる。

## 実行方法
    .venv/bin/pip install playwright
    .venv/bin/python -m playwright install chromium
    .venv/bin/python tools/portal_check.py <出力ディレクトリ> [キー ...]
キー省略時は PORTALS 全件。PORTALS は空なので、先に自分の会社を足す（下の PORTALS の例）。

## プラットフォーム別のログイン（画面の作りで選ぶ）
- i-web  : input[name=gksid] / input[name=gkspw] → loginSubmit()
    └ 1つの入口に複数の法人が載っている場合は、PORTALS の第3要素（法人コード）で formGroupcoSubmit(n) を呼んで切り替える
- axol   : input[name=id] / input[name=password] → button[name=submit]（ラベルは「規約に同意してログイン」）
- snar   : input[name=id] / input[name=password] → a[onclick*="form.submit"]（ログインは <a> で button ロールに出ない）
    └ 深夜〜早朝はサイト全体がメンテナンス中で入れないことがある。日中に実行する。
- e2r    : input[name=userid] / input[name=password] → button「ログイン」
- タレントパレット : input#UserAccount / input#Password → button[type=submit]
画面の作りは先方が変える。ログインできなくなったら、ログイン画面の入力欄の name を確かめ直す。
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import pathlib
import re
import sys
import unicodedata
import urllib.parse

import yaml
from playwright.sync_api import sync_playwright

from tools.scrub_util import scrub_deep

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _password(key: str = "JOB_HUNT_PORTAL_PASSWORD") -> str:
    """.env（無ければ環境変数）から指定キーの値を読む。

    キーは完全一致で判定する。前方一致だと JOB_HUNT_PORTAL_PASSWORD_OTHER のような別のキーを
    共通PWとして誤読し、.env の行順次第で全社のログインが静かに失敗する。
    """
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            name, _, value = s.partition("=")
            if name.strip() == key:
                return value.strip().strip('"').strip("'")
    if os.environ.get(key):  # .env に無ければ環境変数（テストはこちらでダミー値を渡す）
        return os.environ[key]
    raise SystemExit(f"{key} が .env にありません")


def _accounts() -> dict:
    path = ROOT / ".private" / "portal-accounts.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["accounts"]


def _optional_password(key: str) -> str:
    """キーが無い・.env が読めない（無い・不正な UTF-8 等）ときは "" を返す（scrub 用。例外を出さない）。"""
    try:
        return _password(key)
    except (SystemExit, OSError, UnicodeError):
        return ""


# .env が無くても import できるようにする（テスト・--help のため）。実際にログインする入口
# （main 関数）は require_secret() で、共通PWが無ければ止まる。
SECRET = _optional_password("JOB_HUNT_PORTAL_PASSWORD")


def require_secret() -> None:
    """共通PWが .env に無ければ、ログインを始める前に止める（空のPWで試してロックを招かない）。"""
    if not SECRET:
        raise SystemExit("JOB_HUNT_PORTAL_PASSWORD が .env にありません（templates/env.example を .env にコピーして埋める）")


# login で実際に読んだPWを覚えておく。login の後に .env から消えても scrub が効くように
# （scrub は読み直しだけに頼ると漏れる）。
_LEARNED_SECRETS: set[str] = set()


# 会社ごとに共通PWと違うPWを使うサイト用。
# .env に `JOB_HUNT_PORTAL_PASSWORD_FOR_<KEY大文字>=...` を書けば、そのサイトだけその値で入る。
PER_PORTAL_PASSWORD_PREFIX = "JOB_HUNT_PORTAL_PASSWORD_FOR_"


@contextlib.contextmanager
def portal_secret(key: str):
    """key 専用のPWが .env にあれば、ログインの間だけ SECRET をそれに差し替える。無ければ何もしない。

    ログイン関数はモジュールの SECRET を呼ばれた時に読むので、差し替えはここ1か所で済む。
    使った値は scrub の対象に覚えさせ、終わったら共通PWに戻す（例外でも戻す）。
    差し替えている間も共通PWを scrub の対象に残す。
    global を書き換えるので、同期の逐次ループ専用（スレッド・async で並べて使わない）。
    呼ぶ所は portal_check の main・portal_login_shared・portal_read の3か所（テストで固定）。
    """
    global SECRET
    override = _optional_password(PER_PORTAL_PASSWORD_PREFIX + key.upper())
    if not override:
        yield
        return
    _LEARNED_SECRETS.add(override)
    _LEARNED_SECRETS.add(SECRET)
    saved = SECRET
    SECRET = override
    try:
        yield
    finally:
        SECRET = saved


def scrub(text: str) -> str:
    # 長い順に置換する。PWどうしが部分文字列の関係でも、短い方が先に消えて断片が残らないように。
    secrets = {SECRET, *_LEARNED_SECRETS} - {""}
    for secret in sorted(secrets, key=len, reverse=True):
        text = text.replace(secret, "***REDACTED***")
    return text


# ログイン失敗ページに出る文言。1つでも本文に含まれていれば失敗と判定する。
# 「パスワード欄が無ければ成功」と判定すると、エラーページにもPW欄が無いため失敗を成功と誤報告する。
_LOGIN_ERROR_MARKERS = (
    "正しくない",
    "ログインできませんでした",
    "違います",
    "再度お取り組み",
    "認証に失敗",
    "IDまたはパスワード",
    "エラーが発生しました",
)


def _judge_logged_in(page, record: dict) -> bool:
    """ログイン成否を判定する。エラー文言を優先し、無いことを条件に加える。"""
    try:
        body = page.evaluate("() => document.body ? document.body.innerText : ''")
    except Exception:  # noqa: BLE001 - 本文が取れないときは従来判定にフォールバック
        body = ""
    hit = [m for m in _LOGIN_ERROR_MARKERS if m in body]
    if hit:
        record["login_error_marker"] = hit[0]
        return False
    return page.locator("input[type=password]").count() == 0


def save(page, out: pathlib.Path, tag: str) -> str:
    body = page.evaluate("() => document.body ? document.body.innerText : ''")
    links = page.evaluate(
        """() => Array.from(document.querySelectorAll('a'))
             .map(a => ({t:(a.innerText||'').replace(/\\s+/g,' ').trim().slice(0,80), h:a.href}))
             .filter(x => x.t)"""
    )
    # URL・タイトル・リンク先も保存物なので scrub を通す（本文だけ消しても他の欄に残れば同じこと）。
    # 保存するのは innerText とリンク（a の文字と href）だけ。input・textarea・select の value は読まない。
    (out / f"{tag}.txt").write_text(
        scrub(
            f"URL: {page.url}\nTITLE: {page.title()}\n\n--- BODY ---\n{body}\n\n--- LINKS ---\n"
            + "\n".join(f"{l['t']} -> {l['h']}" for l in links)
        ),
        encoding="utf-8",
    )
    page.screenshot(path=str(out / f"{tag}.png"), full_page=True)
    return body


# ---- 下位ページ（--subpages） ------------------------------------------------

SUBPAGE_LIMIT = 8
SUBPAGE_TEXT_CAP = 2000  # リンク文字はここまで取り、超えたら開かない（切ってから判定すると除外語が切れる）
# リンクの文字に含まれていたら開く候補にする語（NFKC・小文字化して比較する）。
# 「レター」は axol の「レターボックス」（英語の Letter だけでは拾えない）。
SUBPAGE_KEYWORDS = ("イベント", "セミナー", "説明会", "event", "message", "メッセージ", "お知らせ",
                    "letter", "レター", "アーカイブ", "動画")
SUBPAGE_LIST_WORD = "一覧"
SUBPAGE_HOME_WORDS = ("top", "トップ")  # 「マイページTOP」自身は「一覧」に数えない
# 文字に含まれていたら開かない語（日本語は部分一致、英語は語幹の部分一致。スペース・記号を除いた形でも見る）。
# 読み取り専用を守るための除外（予約・申込・提出・既読化・破壊的操作）。
# 「申し込」「辞退」「退会」「取消」「取り消」「よやく」は仕様の語の言い換え・同類、
SUBPAGE_DENY_TEXT = ("予約", "よやく", "申込", "申し込", "応募", "キャンセル", "送信", "削除", "確定", "同意",
                     "ログアウト", "辞退", "退会", "取消", "取り消", "エントリー", "提出", "既読", "参加登録",
                     "logout", "logoff", "signout", "reserv", "cancel", "apply", "delete", "remove", "submit",
                     "confirm", "agree", "regist", "withdraw", "unsubscrib", "send", "entry", "markasread",
                     "readall", "markall")
# URL に含まれていたら開かない語。語幹（部分一致）と、他の語の一部になりやすい語（トークン一致）に分ける。
SUBPAGE_DENY_URL_STEMS = ("logout", "logoff", "signout", "reserv", "cancel", "apply", "delete", "remove", "submit",
                          "confirm", "agree", "regist", "withdraw", "unsubscrib", "予約", "申込", "申し込", "応募",
                          "キャンセル", "送信", "削除", "確定", "同意", "ログアウト", "辞退", "退会", "取消", "取り消",
                          "提出", "既読", "エントリー")
SUBPAGE_DENY_URL_TOKENS = frozenset({"read", "send", "entry", "all", "readall", "markasread", "mark"})
_SUBPAGE_FILE_EXT = (".pdf", ".zip", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv",
                     ".png", ".jpg", ".jpeg", ".gif", ".mp4", ".mov")
# メッセージ・レターの個別ページ（開くと既読になる）。i-web: /applicant/message/detail/msgcd/N、
# axol: /mypage/letter/detail?seq=N。
_MESSAGE_DETAIL_RE = re.compile(r"(?:message|letter|msg)[^?#]*/detail|[?&](?:seq|msgcd)=|/msgcd/", re.I)
_DEFAULT_PORTS = {"http": 80, "https": 443}
_COMPANY_PREFIX_RE = re.compile(r"^.*?(?=/(?:applicant|mypage)(?:/|$))")
# 下位ページとして開いてよいパス。方針（data/url_policies.yaml）の clickable を、さらに下位ページ用に絞ったもの
# （clickable の /applicant/message/ 全体では、メッセージ配信の解除・設定・個別メッセージの別名まで
# 通る）。方針ファイルは変えず、コードの中で持つ。照合は portal_read.path_matches（セグメント単位・会社の接頭辞は無視）。
# i-web: メッセージ一覧とメッセージ見出し。axol: レター一覧（個別ページ detail は除く）とブログ（アーカイブ動画ほか）。
SUBPAGE_PATHS = {
    "iweb": ("/applicant/message/index", "/applicant/top/messageheader"),
    "axol": ("/mypage/letter", "/mypage/blog/"),
}


def _norm(text: str) -> str:
    """NFKC・小文字化し、ゼロ幅文字（書式制御文字 Cf）を除く。「予\u200b約」を「予約」に戻す。"""
    text = unicodedata.normalize("NFKC", text or "").lower()
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def _origin(parts):
    """(scheme, host, port)。https から http への格下げ・別ポートを同じ origin と見なさない。"""
    try:
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in _DEFAULT_PORTS or not parts.hostname:
        return None
    return parts.scheme, parts.hostname.lower(), port or _DEFAULT_PORTS[parts.scheme]


def _public_url(url: str) -> str:
    """_report.json 用。クエリ・フラグメントを落とし、i-web の `/pra/<トークン>` を伏せる。"""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return "(解釈できない URL)"
    path = re.sub(r"/pra/[^/]+", "/pra/…", parts.path)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc.rsplit("@", 1)[-1], path, "", ""))


def url_allowed(url: str, base_url: str, url_ok, text: str = "") -> bool:
    """この URL を GET で開いてよいか。リンク選び（select_subpage_links）と、リダイレクトの各ホップの
    検査（make_nav_guard）で同じ判定を使う。

    条件: http/https・トップと同じ origin（scheme・host・port）・userinfo なし・文字と URL に除外語がない・
    ファイルでない・メッセージの個別ページでない・url_ok が真。**url_ok が None なら拒否**（フェイルクローズ）。
    """
    if url_ok is None:
        return False
    try:
        parts = urllib.parse.urlsplit(url or "")
        base = urllib.parse.urlsplit(base_url)
    except ValueError:        # `http://[::1` のような解釈できない URL
        return False
    origin = _origin(parts)
    if origin is None or parts.username or parts.password or origin != _origin(base):
        return False
    # 除外語は文字とパス・クエリに掛ける（ホストは同じ origin と確認済みなので見ない）。パスは会社の接頭辞
    # （`/<会社>/applicant/`・`/zw/s/<会社>/mypage/` の手前）を除いた部分だけ。会社名に entry を含む接頭辞（`example-entry2028` など）の entry で
    # メッセージ一覧が開かれなくなるのを防ぐ。
    own_path = _COMPANY_PREFIX_RE.sub("", parts.path, count=1)
    decoded = _norm(urllib.parse.unquote(own_path + ("?" + parts.query if parts.query else "")))
    t = _norm(text)
    t_compact = re.sub(r"[\s_\-・･]", "", t)
    letters = re.sub(r"[^a-z0-9ぁ-んァ-ヶ一-龥ー]", "", decoded)
    tokens = set(re.findall(r"[a-z]+", decoded))
    if any(d in t or d in t_compact for d in SUBPAGE_DENY_TEXT):
        return False
    if any(d in letters for d in SUBPAGE_DENY_URL_STEMS) or tokens & SUBPAGE_DENY_URL_TOKENS:
        return False
    if parts.path.lower().endswith(_SUBPAGE_FILE_EXT) or _MESSAGE_DETAIL_RE.search(decoded):
        return False
    return bool(url_ok(urllib.parse.urlunsplit(parts._replace(fragment=""))))


def select_subpage_links(links: list[dict], base_url: str, url_ok, limit: int = SUBPAGE_LIMIT) -> list[dict]:
    """トップのリンク一覧から、下位ページとして開いてよいものを最大 limit 本選ぶ（ブラウザ不要の純粋関数）。

    links: [{"t": リンクの文字（全文）, "h": 絶対 URL, "truncated": 文字が上限で切れたか}, ...]（ページ上の順）。
    返すのも同じ形で、ページ上の順。
    url_ok: 許可判定 `url -> bool`（data/url_policies.yaml の判定を渡す）。**必須。None なら何も選ばない。**

    開かないもの: url_allowed が否のもの（http/https 以外・別 origin・除外語・ファイル・メッセージの個別ページ・
    url_ok が否）、文字が上限を超える／切れたもの、トップ自身、重複、キーワードに合わないもの。
    """
    base = urllib.parse.urlsplit(base_url)   # url_ok が None なら url_allowed がすべて拒否する（何も選ばれない）
    picked, seen = [], {urllib.parse.urlunsplit(base._replace(fragment=""))}
    for link in links:
        text, href = link.get("t") or "", link.get("h") or ""
        if link.get("truncated") or len(text) > SUBPAGE_TEXT_CAP:
            continue  # 全文で判定できないものは開かない
        try:
            key = urllib.parse.urlunsplit(urllib.parse.urlsplit(href)._replace(fragment=""))
        except ValueError:
            continue
        if key in seen:
            continue
        t = _norm(text)
        wanted = any(k in t for k in SUBPAGE_KEYWORDS) or (
            SUBPAGE_LIST_WORD in t and not any(h in t for h in SUBPAGE_HOME_WORDS))
        if not wanted or not url_allowed(href, base_url, url_ok, text):
            continue
        seen.add(key)
        picked.append({"t": text, "h": href})
        if len(picked) >= limit:
            break
    return picked


def collect_links(page) -> list[dict]:
    """文字は SUBPAGE_TEXT_CAP まで全文で取る（80字で切ってから除外語を判定すると、81字目以降の「予約」が切れる）。"""
    return page.evaluate(
        """() => Array.from(document.querySelectorAll('a[href]')).map(a => {
             const raw = (a.innerText||a.title||'').replace(/\\s+/g,' ').trim();
             return {t: raw.slice(0, %d), h: a.href, truncated: raw.length > %d};
           }).filter(x => x.t && x.h)""" % (SUBPAGE_TEXT_CAP, SUBPAGE_TEXT_CAP)
    )


MAX_PREFLIGHT_HOPS = 5
# ブラウザ（WHATWG）は Location の `\` を `/` として、タブ・改行を無視して読む。Python の urljoin は違う読み方をする
# （`\\evil.test\x` を同じ origin の相対パスと読む）ので、`\`・制御文字を含む Location は検査できない＝通さない。
_BAD_LOCATION_RE = re.compile(r"[\\\x00-\x20\x7f-\x9f]")


def preflight_redirects(page, url: str, base_url: str, url_ok, text: str = "") -> tuple[bool, str]:
    """リダイレクトの連鎖を、ブラウザが辿る前に1ホップずつ手で辿って検査する。(通してよいか, 止めたホップの URL)。

    page.route はサーバ側リダイレクトの2ホップ目以降を呼ばない（Playwright の仕様）ので、その代わり。
    page.request は BrowserContext と cookie を共有する。max_redirects=0 なので自動では辿らず、
    各 Location を url_allowed で検査してから、許可内のものだけ次の GET を送る＝許可外のホップへは一度も送らない。
    検査できない（リクエスト失敗・ホップが多すぎる）ときは通さない（フェイルクローズ）。
    """
    current = url
    for _ in range(MAX_PREFLIGHT_HOPS + 1):
        response = page.request.get(current, max_redirects=0, fail_on_status_code=False, timeout=30000)
        if not 300 <= response.status < 400:
            return True, ""                      # ここで止まるページ。ナビゲーションも同じ連鎖を辿る
        location = (response.headers or {}).get("location")
        if not location:
            return True, ""
        try:
            nxt = urllib.parse.urljoin(current, location)
        except ValueError:                       # `http://[::1` のような解釈できない Location
            return False, location
        if _BAD_LOCATION_RE.search(location) or not url_allowed(nxt, base_url, url_ok, text):
            return False, nxt
        current = nxt
    return False, current


def make_nav_guard(base_url: str, url_ok, current: dict, blocked: list):
    """page.route 用ハンドラ。ナビゲーション要求を**送る前に**検査し、許可されなければ abort する。

    検査は url_allowed（同じ origin・除外語・方針）と、GET であること。current["text"] はいま開いているリンクの文字。
    守れるもの: 開くリンク自身の要求、JS・meta refresh による新しい遷移。
    **守れないもの**: サーバ側リダイレクトの2ホップ目以降（page.route が呼ばれない。preflight_redirects が代わり）、
    ナビゲーション以外の要求（ページ自身の JS が出す XHR/fetch/画像など。止めるとページが描画されない）。
    """
    def handler(route, request):
        if request.is_navigation_request() and (
                request.method != "GET" or not url_allowed(request.url, base_url, url_ok, current["text"])):
            blocked.append(_public_url(request.url))
            route.abort()
            return
        route.continue_()
    return handler


def save_subpages(page, out: pathlib.Path, key: str, links: list[dict], base_url: str, url_ok) -> list[dict]:
    """select_subpage_links が選んだリンクを GET で開き、<key>_sub<N>.txt/.png に保存する。

    開くのは page.goto だけ（クリック・フォーム送信なし）。開く前に 302 の連鎖を手で辿って各ホップを検査し
    （preflight_redirects）、許可外のホップがあれば開かない。さらに page.route で、ナビゲーション要求を
    GET 以外・許可外なら abort する（make_nav_guard）。着地先の事後検査（トップへ戻された等）も残してあるが、
    こちらは保存を止めるだけの検知で予防ではない。限界はモジュール冒頭の docstring を参照。
    """
    results, blocked, current = [], [], {"text": ""}
    handler = make_nav_guard(base_url, url_ok, current, blocked)
    # ページとコンテキストの両方に付ける。page.route はポップアップ（window.open）の最初の要求を傍受しない
    # （Playwright の仕様）ので、context.route でも受ける。ページのルートが優先され、同じハンドラなので二重に害はない。
    context = page.context
    page.route("**/*", handler)
    context.route("**/*", handler)
    try:
        for n, link in enumerate(select_subpage_links(links, base_url, url_ok), 1):
            tag = f"{key}_sub{n}"
            rec = {"tag": tag, "text": link["t"][:80], "url": _public_url(link["h"])}
            current["text"] = link["t"]
            del blocked[:]
            try:
                allowed, stopped = preflight_redirects(page, link["h"], base_url, url_ok, link["t"])
                if not allowed:
                    rec["blocked"] = [_public_url(stopped)]
                    rec["skipped"] = "リダイレクトの途中に許可外のホップがあるため開かない（そのホップへは送っていない）"
                    results.append(rec)
                    continue
                page.goto(link["h"], timeout=45000, wait_until="domcontentloaded")
                page.wait_for_timeout(3000)
                if not select_subpage_links([{"t": link["t"], "h": page.url}], base_url, url_ok):
                    rec["skipped"] = "着地先が許可外（別 origin・forbidden・ログアウト・トップへ戻された等）"
                else:
                    save(page, out, tag)
                    rec["saved"] = True
            except Exception as exc:  # noqa: BLE001 - 1ページの失敗で全体を止めない
                rec["error"] = scrub(f"{type(exc).__name__}: {exc}")[:200]
            if blocked:
                rec["blocked"] = list(blocked)  # 送る前に止めた遷移先（ホスト＋パスだけ）
                rec.setdefault("skipped", "遷移を送る前に止めた（別 origin・ログアウト・forbidden 等）")
            results.append(rec)
    finally:
        for target in (page, context):
            try:
                target.unroute("**/*", handler)
            except Exception:  # noqa: BLE001 - 後始末の失敗で保存済みの結果を捨てない
                pass
    return results


def _validate_policy_data(data) -> dict:
    """data/url_policies.yaml の構造を確かめる。壊れていたら ValueError（呼び出し側で --subpages を無効にする）。"""
    if not isinstance(data, dict):
        raise ValueError("ルートが辞書でない")
    platforms = data.get("platforms") or {}
    if not isinstance(platforms, dict):
        raise ValueError("platforms が辞書でない")
    for name, pol in platforms.items():
        if not isinstance(pol, dict):
            raise ValueError(f"platforms.{name} が辞書でない")
        for field in ("readable", "clickable", "forbidden"):
            vals = pol.get(field) or []
            if not isinstance(vals, list) or not all(isinstance(v, str) for v in vals):
                raise ValueError(f"platforms.{name}.{field} が文字列のリストでない")
    overrides = data.get("overrides") or {}
    if not isinstance(overrides, dict) or not all(isinstance(v, dict) for v in overrides.values()):
        raise ValueError("overrides が辞書の辞書でない")
    return data


def load_subpage_policies(keys: list[str]) -> dict:
    """{key: (policy または None, platform 名)}。方針ファイルを会社ループの前に1回だけ読む。

    読めない・壊れている場合は例外（呼び出し側が警告して --subpages を無効にし、既存の保存は続ける）。
    ファイルが無い／空なら全社 None（何も開かない）。platform の決め方と overrides の合成は
    portal_read.load_url_policy と同じ（テストで全 PORTALS について一致を確認している）。
    """
    from tools import portal_read
    path = portal_read.URL_POLICY_FILE
    loaded = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    data = _validate_policy_data(loaded or {})   # 無い・空のファイルは「方針なし」（エラーにしない）
    result = {}
    for key in keys:
        if key not in PORTALS:
            continue
        platform = portal_read.LOGIN_TO_PLATFORM.get(getattr(PORTALS[key][1], "__name__", ""), "")
        policy = dict((data.get("platforms") or {}).get(platform) or {})
        for field, extra in ((data.get("overrides") or {}).get(key) or {}).items():
            policy[field] = list(policy.get(field) or []) + list(extra or [])
        result[key] = (policy or None, platform)
    return result


def make_url_ok(policy, platform: str = ""):
    """遷移先の許可判定。方針の **clickable** に合い（forbidden は clickable より強い）、さらに下位ページ用の
    パス（SUBPAGE_PATHS）に合うものだけ。方針が無い・platform に下位ページ用のパスが無ければ全拒否。
    readable より狭い: i-web の /applicant/esheet/input や会員規約表示、axol の /mypage/form/ は開かない。"""
    from tools.portal_read import normalize_path, path_matches, url_verdict
    entries = SUBPAGE_PATHS.get(platform, ())

    def ok(url: str) -> bool:
        if url_verdict(url, policy, "clickable")[0] != "allow":
            return False
        path, undecidable = normalize_path(urllib.parse.urlsplit(url).path or "/")
        return (undecidable is None and "detail" not in path.lower().split("/")
                and any(path_matches(path, e) for e in entries))
    return ok


def login_iweb(page, url: str, uid: str) -> None:
    page.goto(url, timeout=45000, wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    page.fill("input[name=gksid]", uid)
    page.fill("input[name=gkspw]", SECRET)
    page.evaluate("() => loginSubmit()")
    page.wait_for_timeout(7000)


def login_axol(page, url: str, uid: str) -> None:
    page.goto(url, timeout=45000, wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    page.fill("input[name=id]", uid)
    page.fill("input[name=password]", SECRET)
    # job.axol.jp/hy/c/ 系は button ではなく input[type=submit]「規約に同意してログイン」
    page.click("button[name=submit], input[type=submit][name=submit]")
    page.wait_for_timeout(7000)


def login_snar(page, url: str, uid: str) -> None:
    page.goto(url, timeout=45000, wait_until="domcontentloaded")
    page.wait_for_timeout(3000)
    if "メンテナンス" in (page.title() or ""):
        raise RuntimeError("サイトがメンテナンス中（深夜帯は入れない。日中に再実行）")
    page.fill("input[name=id]", uid)
    page.fill("input[name=password]", SECRET)
    # ログインは <a href="javascript:void(0)" onclick="form.submit();"> で、
    # button ロールでも input[type=submit] でも拾えない
    anchor = page.locator("a[onclick*='form.submit']")
    login_btn = page.locator("a.loginBtn")
    if anchor.count():
        anchor.first.click()
    elif login_btn.count():
        # <a class="loginBtn" onclick="login();">（中で form.submit）型もある。Enter では送信されない
        login_btn.first.click()
    else:
        submit = page.locator("input[type=submit]")
        submit.first.click() if submit.count() else page.keyboard.press("Enter")
    page.wait_for_timeout(8000)


def login_e2r(page, url: str, uid: str) -> None:
    """e2r (*.e2r.jp) : input[name=userid] / input[name=password] → button「ログイン」
    注意: 登録直後は、会社から届いた仮パスワードのままの場合があり、共通PW
    (JOB_HUNT_PORTAL_PASSWORD) でのログインが失敗しうる。
    パスワードを自分で変更済みと確認できるまでは実行しないこと（誤ったパスワードの試行を重ねるとロックされる）。
    """
    page.goto(url, timeout=45000, wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    page.fill("input[name=userid]", uid)
    page.fill("input[name=password]", SECRET)
    page.click("button:has-text('ログイン')")
    page.wait_for_timeout(7000)


def login_talentp(page, url: str, uid: str) -> None:
    """タレントパレット (recruit.talent-p.net/Auth/Login/...) : input#UserAccount /
    input#Password → button[type=submit]「ログイン」。
    """
    page.goto(url, timeout=45000, wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    page.fill("input#UserAccount", uid)
    page.fill("input#Password", SECRET)
    page.click("button[type=submit]")
    page.wait_for_timeout(7000)


def _login_email_password(page, url: str, uid: str, email_sel: str, pw_sel: str, submit_sel: str,
                          settle_ms: int = 7000, logged_in_sel: str | None = None) -> None:
    """「メール（または ID）＋パスワード＋ログインボタン」型の画面の共通部分。専用のログイン関数を自分で書くときの土台。

    submit_sel は Google・LINE ログインのボタンも同じ type=submit なので、文字が完全一致する
    :text-is() で1つに絞り、strict=True で複数該当なら押さずに例外にする（誤って SNS ログインへ飛ばない）。
    文字が子要素（span 等）の中にある画面は、直下の子要素の :text-is で絞る（`button:has(> span:text-is('ログイン'))`）。
    「ログイン状態を保持」系のチェックボックスには触らない（ブラウザに永続Cookieを残さない）。
    """
    page.goto(url, timeout=45000, wait_until="domcontentloaded")
    try:
        page.wait_for_selector(email_sel, timeout=10000)
    except Exception:  # noqa: BLE001 - フォームが出ない理由を下で切り分ける
        # ブラウザで既にログイン済みだと、ログインページからホームへ転送されて入力欄が無い（fill が30秒待って失敗する）。
        # 403・メンテナンス・Bot 確認・未ログインで見える公開ページもフォームが無いので、
        # ログイン後にしか無い要素（logged_in_sel。ゲストで 0 件を確認済み）があるときだけログイン済みと見なす。
        if logged_in_sel and page.locator(logged_in_sel).count() > 0:
            return
        raise RuntimeError(f"ログインフォームもログイン後の画面の目印も見つからない: url={page.url}")
    page.fill(email_sel, uid)
    page.fill(pw_sel, SECRET)
    page.click(submit_sel, strict=True)
    page.wait_for_timeout(settle_ms)


# ---- 就活サービス（スカウト・口コミ・学生向け媒体）のログイン ---------------------------------------
# 各サービスの利用規約で、自動のログインや機械による閲覧が禁じられていることがある。
# 使う前に各サービスの規約を自分で確かめ、禁じられていれば使わない。
# パスワードは他と同じ読み方（共通PW。サービスごとに変えたいときは portal_secret が読む
# JOB_HUNT_PORTAL_PASSWORD_FOR_<KEY大文字>）。入力欄の selector は先方が変えるので、動かなければ確かめ直す。

def login_brcampus(page, url: str, uid: str) -> None:
    """ビズリーチ・キャンパス: input#email / input#password → button[type=submit]「ログイン」。
    Apple・Facebook のボタンも submit なので、文字が完全一致するボタンだけを押す。
    """
    page.goto(url, timeout=45000, wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    page.fill("input#email", uid)
    page.fill("input#password", SECRET)
    page.click("button[type=submit]:text-is('ログイン')", strict=True)
    page.wait_for_timeout(6000)


def login_bizreach_campus(page, url: str, uid: str) -> None:
    """login_brcampus をそのまま呼ぶ薄い別名（同じサービスを別のキーで登録したいとき用）。"""
    login_brcampus(page, url, uid)


def login_typeshukatsu(page, url: str, uid: str) -> None:
    """type就活: input[name=_USR_MAIL] / input[name=_USR_PASS] / <input type=button value="ログインする">（submit ではない）。
    「次回から自動でログインする」には触らない（ブラウザに永続Cookieを残さない）。
    """
    page.goto(url, timeout=45000, wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    page.fill("input[name=_USR_MAIL]", uid)
    page.fill("input[name=_USR_PASS]", SECRET)
    page.click("input[type=button][value='ログインする']", strict=True)
    page.wait_for_timeout(6000)


def login_offerbox(page, url: str, uid: str) -> None:
    """OfferBox: input[name=LOGINID] / input[name=PASSWORD] / button「ログイン」（Google・LINE も submit なので文字で選ぶ）。"""
    _login_email_password(page, url, uid, "input[name=LOGINID]", "input[name=PASSWORD]",
                          "form#form-login button[type=submit]:text-is('ログイン')",
                          logged_in_sel="form[action*='logout']")


def login_gaishi(page, url: str, uid: str) -> None:
    """外資就活ドットコム: name/id が毎回変わる React フォームなので、
    input[type=email] / input[type=password] / button[type=submit] の直下の span「ログインする」で選ぶ
    （「LINEでログインする」等を拾わないよう、完全一致）。
    """
    _login_email_password(page, url, uid, "input[type=email]", "input[type=password]",
                          "button[type=submit]:has(> span:text-is('ログインする'))",
                          logged_in_sel="a[href='/mypage/notifications']")


def login_openwork(page, url: str, uid: str) -> None:
    """OpenWork: input#_username / input#_password / button#log_in（Google ログインは別 form）。"""
    _login_email_password(page, url, uid, "input#_username", "input#_password", "button#log_in")


def login_labbase(page, url: str, uid: str) -> None:
    """LabBase 就職: input[name=email] / input[name=password] / button[type=submit]「ログイン」（Google は type=button）。"""
    _login_email_password(page, url, uid, "input[name=email]", "input[name=password]",
                          "button[type=submit]:text-is('ログイン')")


# key -> (表示名, ログイン方式, 追加で開く法人コード)
# 自分が受ける会社をここに足す。key は .private/portal-accounts.yaml のキーと同じにする。
# ログイン方式は、応募者ページのログイン画面の作りで選ぶ（モジュール冒頭の「プラットフォーム別のログイン」）:
#   login_iweb / login_axol / login_snar / login_e2r / login_talentp
#   就活サービス向け: login_brcampus / login_bizreach_campus / login_typeshukatsu / login_offerbox /
#                     login_gaishi / login_openwork / login_labbase（利用規約を先に確かめる）
# 上のどれでもない画面は、_login_email_password を使う関数を自分で書く（入力欄の selector と、文字が完全一致する
# ログインボタンの selector を渡す）。実際に画面の入力欄の name を確かめてから書くこと。
# 失敗した会社は、アカウントのロックを避けるため、原因を調べるまで再試行しない。
#
# 架空の例（株式会社アルファ。ログイン画面が i-web 型）:
#   "alpha": ("株式会社アルファ", login_iweb, ()),
# 専用のログイン関数の例（株式会社ベータ。https://example.com/beta/mypage のメール＋パスワード型）:
#   def login_email_password_example(page, url, uid):
#       _login_email_password(page, url, uid, "input[name=email]", "input[name=password]",
#                             "button[type=submit]:text-is('ログイン')")
#   "beta": ("株式会社ベータ", login_email_password_example, ()),
PORTALS: dict[str, tuple[str, object, tuple[int, ...]]] = {
}


def build_arg_parser() -> argparse.ArgumentParser:
    """CLI引数パーサ。

    `sys.argv[1]` をノーチェックで出力先ディレクトリにすると、使い方を見るつもりで打った
    `portal_check.py --help` が「`--help`という名前のディレクトリを作り、全社ログインを実行する」
    事故になる。
    argparse化することで `-h`/`--help` は自動的にヘルプ表示のみで終了し、
    それ以外の未知の `-`始まり引数も「unrecognized arguments」として弾かれ、
    出力先ディレクトリとして解釈されることはない。
    """
    parser = argparse.ArgumentParser(
        prog="portal_check.py",
        description="応募者ページの読み取り専用チェッカー（詳細はファイル冒頭のdocstring）。",
        epilog="例: portal_check.py /tmp/portal alpha beta",
    )
    parser.add_argument(
        "out_dir", nargs="?", default="/tmp/portal",
        help="スクリーンショットと_report.jsonの保存先ディレクトリ（省略時 /tmp/portal）",
    )
    parser.add_argument(
        "keys", nargs="*", metavar="KEY",
        help="巡回するPORTALSのキー（省略時はPORTALS全件）",
    )
    parser.add_argument(
        "--subpages", action="store_true",
        help="ログイン後のトップにあるイベント・メッセージ・アーカイブ等のリンクを最大8本、GETで開いて"
             "<key>_sub<N>.txt に保存する（読み取り専用・既定は無効。詳細はファイル冒頭）",
    )
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.out_dir.startswith("-"):
        # argparseの通常経路では '-'始まりの値はここまで来ない想定だが、
        # 出力先パスの安全性は多層で守る（受け入れ基準どおりの明示的な弾き）。
        parser.error(f"出力先ディレクトリに '-' で始まる値は使えません: {args.out_dir!r}")
    return args


def main() -> None:
    args = parse_args()
    require_secret()
    out = pathlib.Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    keys = args.keys or list(PORTALS)
    accounts = _accounts()
    report = []
    sub_policies, sub_off_reason = {}, ""
    if args.subpages:
        # 方針ファイルは会社ループの前に1回だけ読む。壊れていたら --subpages だけを無効にし、
        # 既存の保存（top・groups）は止めない。
        # portal_read は遅延 import（.env を読まず、portal_check を import しないので循環しない）。
        try:
            sub_policies = load_subpage_policies(keys)
        except Exception as exc:  # noqa: BLE001
            sub_off_reason = scrub(f"方針ファイルを読めない（{type(exc).__name__}: {str(exc)[:80]}）")
            print(f"警告: --subpages を無効にする。{sub_off_reason}。既存の保存は続ける", file=sys.stderr)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for key in keys:
            if key not in PORTALS:
                print(f"[{key}] PORTALS に定義がないのでスキップ")
                continue
            label, login, groups = PORTALS[key]
            account = accounts.get(key, {})
            url, uid = account.get("login_url"), account.get("user_id")
            record = {"key": key, "label": label}
            if not (url and uid):
                record["error"] = "portal-accounts.yaml に login_url または user_id がない"
                print(f"[{label}] {record['error']}")
                report.append(record)
                continue
            context_options = dict(
                locale="ja-JP",
                viewport={"width": 1440, "height": 1300},
                user_agent=("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"),
            )
            if args.subpages:
                # Service Worker 経由の要求は page.route に来ない（Playwright の仕様）ので、--subpages のときだけ止める。
                # 既定（オプション無し）の動きは変えない。
                context_options["service_workers"] = "block"
            context = browser.new_context(**context_options)
            page = context.new_page()
            try:
                with portal_secret(key):
                    login(page, url, uid)
                save(page, out, f"{key}_top")
                record["title"] = page.title()
                record["logged_in"] = _judge_logged_in(page, record)
                sub_links, sub_base, url_ok = [], page.url, None
                if args.subpages and record["logged_in"]:
                    policy, platform = sub_policies.get(key, (None, ""))
                    if sub_off_reason:
                        record["subpages_note"] = sub_off_reason
                    elif policy is None:
                        record["subpages_note"] = f"方針が無い方式のため開かない（platform={platform or '不明'}）"
                    else:
                        url_ok = make_url_ok(policy, platform)
                        try:
                            # トップの DOM はこの時点でしか読めない（下の groups ループが画面を切り替える）。
                            sub_links = collect_links(page)
                        except Exception as exc:  # noqa: BLE001 - リンクを読めなくても既存の保存は続ける
                            record["subpages_note"] = scrub(f"リンクを取得できない（{type(exc).__name__}）")
                for group in groups:
                    page.goto(url.rstrip("/") + "/applicant/top/index", wait_until="domcontentloaded")
                    page.wait_for_timeout(3000)
                    page.evaluate(f"() => formGroupcoSubmit({group})")
                    page.wait_for_timeout(6000)
                    save(page, out, f"{key}_group{group}")
                if sub_links:
                    # groups のあとに開くので、groups のある会社の _sub*.txt は最後に選んだグループの
                    # セッションで開いたもの（リンク一覧そのものは groups を切り替える前のトップから取っている）。
                    record["subpages"] = save_subpages(page, out, key, sub_links, sub_base, url_ok)
                    if not record["subpages"]:
                        record["subpages_note"] = "開く条件に合うリンクが無い（キーワード・除外語・方針のいずれか）"
                print(f"[{label}] logged_in={record['logged_in']} title={record['title']!r}"
                      + (f" subpages={len(record['subpages'])}" if "subpages" in record else ""))
            except Exception as exc:  # 1社の失敗で全体を止めない
                # scrub してから切り詰める。順序を逆にすると、共通PWが切り取り境界を
                # またいだときに断片が平文で残る。
                record["error"] = scrub(f"{type(exc).__name__}: {exc}")[:200]
                print(f"[{label}] ERROR {record['error']}")
            finally:
                context.close()
            report.append(record)
        browser.close()

    # record["error"] には例外文字列（＝ページ由来の任意文字列）が入りうる。**直列化の前に値へ掛ける**
    # （後から掛けると、PWに " や \\ が入っていた場合に JSON エスケープで一致しない）。
    (out / "_report.json").write_text(
        json.dumps(scrub_deep(report, scrub), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n保存先: {out}")


if __name__ == "__main__":
    main()
