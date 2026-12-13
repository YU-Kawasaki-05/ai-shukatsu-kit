#!/usr/bin/env python3
"""ES 承認カード（notes/todos/承認待ち/*.md）の各設問の「最初の一文」を並べる。

各設問の最初の一文を並べて、結論から書けているかを見直す道具。合否は判定しない。
最初の一文が長い（60字超）か、設問の言葉を受けて答えていない書き出し（「私は〜という経験から」等）に印を付けるだけ。

    .venv/bin/python tools/es_first_sentence.py                 # status が open/revise のカード
    .venv/bin/python tools/es_first_sentence.py --all           # 全カード
    .venv/bin/python tools/es_first_sentence.py path/to/card.md # 指定したカード
"""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

CARDS = pathlib.Path(__file__).resolve().parent.parent / "notes" / "todos" / "承認待ち"
LONG = 60
# 経緯や前置きから入る書き出し（結論が後ろに回りやすい）
PREAMBLE = re.compile(r"^(私は(これまで|大学|学生|高校)|これまで|大学では|学生時代|幼少期|高校時代|現在、|昨今|近年)")


def parse(text: str) -> tuple[dict, list[tuple[str, str]]]:
    meta = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip().strip('"')
        text = text[m.end():]
    answers = []
    for sec in re.split(r"^## ", text, flags=re.M)[1:]:
        head, _, body = sec.partition("\n")
        block = re.search(r"```(?:text)?\n(.*?)```", body, re.S)
        if block and block.group(1).strip():
            answers.append((head.strip(), block.group(1).strip()))
    return meta, answers


def first_sentence(answer: str) -> str:
    m = re.search(r"^(.+?[。！？])", answer.replace("\n", ""))
    return m.group(1) if m else answer.replace("\n", "")[:LONG + 20]


def marks(sentence: str) -> str:
    out = []
    if len(sentence) > LONG:
        out.append(f"長い{len(sentence)}字")
    if PREAMBLE.search(sentence):
        out.append("前置きから")
    return ("⚠ " + "・".join(out)) if out else "—"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    files = [pathlib.Path(p) for p in args.paths] or sorted(CARDS.glob("*.md"))
    shown = 0
    for f in files:
        meta, answers = parse(f.read_text(encoding="utf-8"))
        if not args.paths and not args.all and meta.get("status") not in ("open", "revise"):
            continue
        print(f"\n■ {meta.get('company', '?')}｜{meta.get('title', f.stem)}（{meta.get('status', '?')}・{f.name}）")
        for head, ans in answers:
            s = first_sentence(ans)
            print(f"  [{marks(s)}] {head}\n      {s}")
        shown += 1
    print(f"\n{shown} 枚")
    return 0


if __name__ == "__main__":
    sys.exit(main())
