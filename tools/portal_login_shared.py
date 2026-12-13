#!/usr/bin/env python3
"""専用 Chrome（CDP・127.0.0.1 のデバッグポート）に接続して応募者ページへログインし、**そのまま開いたまま残す**。

## なぜこれが要るか
人と AI が同じブラウザを見ながら作業したいことがある。ところが他の2つの経路はこれを満たせない。

| 経路 | 人が同じ画面を見られるか | パスワードの扱い |
|---|---|---|
| `tools/portal_read.py` | ✗（専用ブラウザ・実行終了で閉じる） | ◎ プロセス内だけ |
| ブラウザ操作の MCP | ◎ 共有ブラウザを操作できる | ✗ **ツール引数に平文で載り会話ログに残る** |

このスクリプトは両方を満たす。**専用 Chrome に CDP で後から接続**し、パスワードは
このPythonプロセスの中だけで扱う（`.env` から読み、標準出力にも出さない）。
ログイン後はブラウザを閉じないので、続きを人が触れる。

## 引き換えに失われるもの（理解して使う）
ログイン後の操作は `portal_read.py` の**読み取り専用ゲートを通らない**。
つまり提出・送信ボタンも技術的には押せる状態になる。
**最終提出は本人**という境界は、ツールではなく運用で守る。AI に提出ボタンを押させない。

## 守ること
- デバッグポート（既定 9222）が開いている間は、同じパソコンのどのプログラムからでもそのブラウザを操作できる。
  `tools/start-shared-chrome.sh` は 127.0.0.1 だけで待ち受け、専用のプロファイルで起動する。
  使うときだけ開いて、終わったら閉じる。ふだん使いのブラウザでは開かない。
- このスクリプトの接続先は 127.0.0.1 に固定してある。

## 使い方
    .venv/bin/python tools/portal_login_shared.py alpha
    .venv/bin/python tools/portal_login_shared.py alpha --port 9222

    # 専用Chromeが立っていない場合は先に
    ./tools/start-shared-chrome.sh

出力はログイン後のURLとタイトルだけ（ID・PWは出さない）。
"""
from __future__ import annotations

import argparse
import pathlib
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))


def safe_login(login, page, url: str, uid: str, scrub) -> str | None:
    """login() を呼び、失敗したら例外の型名と scrub 済みの本文（300字まで）を返す。成功なら None。

    scrub を先にかけてから切り詰める（逆だと秘密が切れ目をまたいで平文で残る。portal_check と同じ順）。
    """
    try:
        login(page, url, uid)
    except Exception as exc:  # 1回の失敗でトレースバックに秘密を出さない
        return scrub(f"{type(exc).__name__}: {exc}")[:300]
    return None

def main() -> int:
    ap = argparse.ArgumentParser(
        description="専用Chromeに接続して応募者ページへログインし、開いたまま残す")
    ap.add_argument("key", help="PORTALS のキー（例: alpha）")
    ap.add_argument("--port", type=int, default=9222, help="専用ChromeのCDPポート（既定9222。127.0.0.1 だけに接続する）")
    ap.add_argument("--timeout", type=int, default=30000)
    # i-webs 等は複数社が同じホストを共有するため、別エージェントが開いている他社タブを奪わないよう新規タブを強制できる
    ap.add_argument("--new-tab", action="store_true", help="同じホストのタブがあっても新しいタブで開く")
    args = ap.parse_args()

    from playwright.sync_api import sync_playwright

    # portal_check の資産（ログイン方式・PORTALS・判定・scrub）を再利用する。
    # import 時に .env から SECRET を読むので、ここで初めて import する。
    from tools.portal_check import (PORTALS, _accounts, _judge_logged_in, portal_secret,
                                    require_secret, scrub)

    if args.key not in PORTALS:
        print(f"error: PORTALS に {args.key} がない。定義済み: {', '.join(PORTALS) or '(なし)'}",
              file=sys.stderr)
        return 2
    require_secret()
    label, login, _groups = PORTALS[args.key]
    account = _accounts().get(args.key, {})
    url, uid = account.get("login_url"), account.get("user_id")
    if not (url and uid):
        print(f"error: {args.key}: .private/portal-accounts.yaml に login_url / user_id がない",
              file=sys.stderr)
        return 2

    endpoint = f"http://127.0.0.1:{args.port}"
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.connect_over_cdp(endpoint, timeout=90000)  # タブが多いと既定30秒で切れる
        except Exception as e:  # 専用Chromeが立っていない
            print(f"error: {endpoint} に接続できない（{type(e).__name__}）。\n"
                  f"  先に ./tools/start-shared-chrome.sh を実行してください。", file=sys.stderr)
            return 2

        if not browser.contexts:
            print("error: 専用Chromeにブラウザコンテキストが無い", file=sys.stderr)
            return 2
        context = browser.contexts[0]

        host = urllib.parse.urlparse(url).netloc
        # 既に同じホストのタブが開いていればそれを使う（タブを増やさない）
        page = None if args.new_tab else next(
            (p for p in context.pages if urllib.parse.urlparse(p.url).netloc == host), None)
        if page is None:
            page = context.new_page()
        page.set_default_timeout(args.timeout)
        page.bring_to_front()

        # ログイン方式は portal_check.py の関数をそのまま使う。
        # **パスワードはこのプロセスの中だけ**で扱われ、引数にも標準出力にも出ない。
        # Playwright の例外文字列（Call log）には fill した値が載りうるので、
        # scrub してから表示する。
        with portal_secret(args.key):  # 会社専用のPWが .env にあればそれで入る（無ければ共通PW）
            err = safe_login(login, page, url, uid, scrub)
        if err:
            print(f"error: [{label}] ログインの操作で失敗: {err}", file=sys.stderr)
            return 1

        record: dict = {}
        logged_in = _judge_logged_in(page, record)
        print(f"[{label}] logged_in={logged_in}")
        print(f"[{label}] url={scrub(page.url)}")
        print(f"[{label}] title={page.title()!r}")
        marker = record.get("login_error_marker") or record.get("error_marker")
        if marker:
            print(f"[{label}] ⚠ エラー文言を検出: {marker}")
        if not logged_in:
            print(f"[{label}] ⚠ ログインが成立していない。画面を本人が確認してください。",
                  file=sys.stderr)

        # **browser.close() を呼ばない。** 呼ぶと専用Chromeごと落ちる。
        # CDP接続だけ手放して、ブラウザとタブはそのまま残す。
    print("\n専用Chromeにログイン済みのタブを残しました。"
          "続きは本人とAIの双方が同じ画面で操作できます。")
    print("※ここから先は portal_read.py の読み取り専用ゲートが効きません。"
          "提出・送信の確定操作は本人が行ってください。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
