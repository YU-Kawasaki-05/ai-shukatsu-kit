"""保存物から共通PWを消すための小さなユーティリティ。

`portal_check.py` は import 時に `.env` を読む（SECRET を確定させる）。この関数を
そちらに置くと、テストや `portal_read.classify()` の呼び出しまで `.env` を要求して
しまうので、**認証情報に依存しない部分だけ**をここに切り出してある。

`json.dumps` を先に走らせてから文字列全体へ `scrub()` を掛けると、共通PWに `"` や
`\\` が含まれる場合に JSON エスケープで形が変わり（`Passw0rd"2026!` →
`Passw0rd\\"2026!`）、`str.replace(SECRET, ...)` が一致せず**平文のまま残る**。
読み手が `json.loads` すれば元のPWが完全復元できてしまう。
記号を必須とするサイトは実在するので、これは机上の想定ではない。**直列化の前に値へ掛けること。**
"""
from __future__ import annotations


def scrub_deep(obj, scrub):
    """dict / list を再帰的に走査し、すべての文字列に `scrub` を掛けて返す。

    フィールドを足したときの掛け忘れを、この再帰で構造的に防ぐ。
    文字列以外（数値・真偽値・None）はそのまま返す。
    """
    if isinstance(obj, str):
        return scrub(obj)
    if isinstance(obj, dict):
        return {scrub_deep(k, scrub): scrub_deep(v, scrub) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [scrub_deep(v, scrub) for v in obj]
    return obj


def shorten_deep(obj, limit: int):
    """dict / list を再帰的に走査し、長すぎる文字列を `limit` 文字へ切り詰める。

    **必ず `scrub_deep` の後に呼ぶこと。** 先に切り詰めると、共通PWが切り取り境界を
    またいだときに断片が平文で残る（21文字のPWのうち20文字が復元可能な形で残りうる）。切り詰めは表示・保存のためだけの操作であり、
    安全性の判断より後に置く。
    """
    if isinstance(obj, str):
        return obj if len(obj) <= limit else obj[:limit] + "…(切り詰め)"
    if isinstance(obj, dict):
        return {shorten_deep(k, limit): shorten_deep(v, limit) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [shorten_deep(v, limit) for v in obj]
    return obj
