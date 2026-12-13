"""承認のカード（``notes/todos/承認待ち/*.md``）の読み取り。

frontmatter は ``yaml.safe_load``。CRLF・BOM・可変長のコードフェンス（```・````）に対応する。
欄の型が合わないときは、その欄だけ捨てる（カードは読む）。frontmatter 自体が壊れた
ファイルは ValueError を投げる（呼び出し側が「読めないファイル」として数える）。
"""

import re
from datetime import date, datetime

import yaml

_LIMIT_RE = re.compile(r"[（(](\d+)字[）)]")
_FENCE_OPEN = re.compile(r"^(`{3,})\s*([A-Za-z0-9_-]*)\s*$")


def _text_of(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        return str(value)
    return ""


def _str_list(value):
    if isinstance(value, list) and all(isinstance(x, str) for x in value):
        return [x for x in value if x.strip()]
    return []


def split_frontmatter(text):
    """(frontmatter dict, body str)。frontmatter が無い・壊れていれば ValueError。"""
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    if not text.startswith("---\n"):
        raise ValueError("frontmatter がありません")
    end = text.find("\n---", 3)
    while end != -1 and text[end + 4:end + 5] not in ("", "\n"):
        end = text.find("\n---", end + 1)
    if end == -1:
        raise ValueError("frontmatter が閉じていません")
    try:
        meta = yaml.safe_load(text[4:end])
    except yaml.YAMLError as exc:
        raise ValueError(f"frontmatter が読めません: {exc}")
    if not isinstance(meta, dict):
        raise ValueError("frontmatter が辞書ではありません")
    return meta, text[end + 4:].lstrip("\n")


def parse_questions(body):
    """``## 見出し`` ごとに、最初の ```text ブロックを回答として取り出す。"""
    questions = []
    heading = None
    prose = []
    lines = body.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        m = _FENCE_OPEN.match(line)
        if m:
            ticks, info = m.group(1), m.group(2).lower()
            j = i + 1
            block = []
            while j < len(lines):
                cl = lines[j].strip()
                if len(cl) >= len(ticks) and set(cl) == {"`"}:
                    break
                block.append(lines[j])
                j += 1
            if heading is not None and info in ("text", ""):
                limits = _LIMIT_RE.findall(heading)
                questions.append({
                    "heading": heading,
                    "prompt": " ".join(p.strip() for p in prose if p.strip()),
                    "answer": "\n".join(block).strip("\n"),
                    "limit": int(limits[-1]) if limits else None,
                })
                heading = None
                prose = []
            i = j + 1
            continue
        if line.startswith("## "):
            heading = line[3:].strip()
            prose = []
        elif heading is not None:
            prose.append(line)
        i += 1
    return questions


def parse_card(path):
    """1枚のカードを辞書にする。読めなければ ValueError / OSError。"""
    text = path.read_text(encoding="utf-8")
    meta, body = split_frontmatter(text)
    score = meta.get("score")
    return {
        "id": path.stem,
        "file": path.name,
        "company_id": _text_of(meta.get("company_id")).strip(),
        "company": _text_of(meta.get("company")).strip(),
        "title": _text_of(meta.get("title")).strip(),
        "deadline": _text_of(meta.get("deadline")).strip(),
        "status": _text_of(meta.get("status")).strip(),
        "score": score if isinstance(score, int) and not isinstance(score, bool) else None,
        "score_note": _text_of(meta.get("score_note")).strip(),
        "facts": _str_list(meta.get("facts")),
        "asked": _str_list(meta.get("asked"))[:3],
        "questions": parse_questions(body),
    }
