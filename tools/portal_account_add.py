#!/usr/bin/env python3
""".private/portal-accounts.yaml にアカウント（login_url・user_id）を1件追記する。

    .venv/bin/python tools/portal_account_add.py <key> --url <login_url> --id <user_id>

既存の内容は表示しない（AI が .private を読まずに ID を回収できるようにするため）。
コメントを壊さないよう yaml を書き直さずに末尾へ追記し、追記後に読み直して検証する。
accounts が最後のトップレベルキーでない・同じキーが既にある・字下げを判定できない場合は何もしない。
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

PATH = Path(__file__).resolve().parent.parent / ".private" / "portal-accounts.yaml"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("key")
    ap.add_argument("--url", required=True)
    ap.add_argument("--id", required=True, dest="user_id")
    args = ap.parse_args()

    text = PATH.read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    accounts = data.get("accounts") or {}
    if args.key in accounts:
        print(f"skip: {args.key} は既にある")
        return 1
    first = next(iter(accounts), None)
    m = first and re.search(rf"^([ \t]+){re.escape(first)}:", text, re.M)
    if not m:
        print("error: アカウントの字下げを判定できない")
        return 2
    ind = m.group(1)
    sub = re.search(rf"^{re.escape(ind)}{re.escape(first)}:\n([ \t]+)\S", text, re.M)
    ind2 = sub.group(1) if sub else ind * 2
    entry = (f"{ind}{args.key}:\n"
             f"{ind2}login_url: {args.url}\n"
             f"{ind2}user_id: \"{args.user_id}\"\n")
    lines = text.splitlines(keepends=True)
    start = next((i for i, l in enumerate(lines) if re.match(r"^accounts:\s*$", l)), None)
    if start is None:
        print("error: accounts: の行が見つからない")
        return 2
    # accounts ブロックの終わり＝次のトップレベルキーの行。その直前の桁0のコメント・空行は次のキーに属するとみなす
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^[^\s#]", lines[i])), len(lines))
    while end > start + 1 and re.match(r"^(#|\s*$)", lines[end - 1]):
        end -= 1
    if lines[end - 1] and not lines[end - 1].endswith("\n"):
        lines[end - 1] += "\n"
    new = "".join(lines[:end]) + entry + "".join(lines[end:])
    parsed = yaml.safe_load(new)
    check = (parsed.get("accounts") or {}).get(args.key) or {}
    others_same = {k: v for k, v in parsed.items() if k != "accounts"} == {k: v for k, v in data.items() if k != "accounts"}
    accounts_same = {k: v for k, v in parsed["accounts"].items() if k != args.key} == accounts
    if (check.get("login_url") != args.url or str(check.get("user_id")) != args.user_id
            or not others_same or not accounts_same):
        print("error: 追記後の検証に失敗したので書き込まない")
        return 2
    PATH.write_text(new, encoding="utf-8")
    print(f"ok: {args.key} を追記した")
    return 0


if __name__ == "__main__":
    sys.exit(main())
