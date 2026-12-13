#!/usr/bin/env python3
"""応募者ページ（マイページ）の「中に入って読む」ツール（読み取り専用・多層ゲート付き）。

## なぜ必要か
`tools/portal_check.py` はログイン直後のトップ画面しか保存しない。ところが応募者ページで
本当に必要な情報——メッセージ本文（合否・要対応の連絡）、エントリーボックスの中の設問文、
提出済み書類の内容、締切の実日付——は、`javascript:void(0)` のリンクや「回答/確認」ボタンの
内側にあり、トップ画面には出ない。

ブラウザ操作の MCP でこれをやると、パスワードがツール引数に平文で載る。だから経路をここに一本化する:
**パスワードはこのプロセスの中だけで扱い、AI には保存されたテキストと PNG だけを渡す。**

## 読み取り専用をどう担保するか（5層）
1. 要素種別のゲート: `<button>` / `input[type=submit|image]` は**常に**押さない。
   読むための導線は、たいてい `<a>` か `input[type=button]` である。
   送信系がこの2種を使っている場合は 2. で止まる。
2. 文言のゲート（**既定拒否**）: 危険語を列挙して弾くのではなく、
   **読み取り導線だと積極的に判断できたものだけ通す。** 検出網から漏れた文言は
   「安全」ではなく「判断できない」として拒否される。詳細は下の判定表の節。
   - 語幹の判定が**先**。危険語幹を含む文言は、末尾が読み取り語でも救済しない
     （「退会手続きの内容」「辞退届の内容を確認」は拒否）。
   - 語幹を含まないものは「末尾が読み取り語」なら通る。SOFT 語幹（提出・登録・
     応募・受検 等）を含むものは、状態語（済み・状況・履歴・一覧・結果）があるか、
     読み取り語が2つ重なる場合だけ通す（「提出済み書類」「登録内容の確認」は通り、
     「登録情報」「応募内容」は通らない）。
   - 判定は**完全文字列**で行う。切り詰めた文字列では判定しない（切った位置が
     たまたま読み取り語になって通るため）。2000字超は「判定不能」として拒否。
   - IRREVERSIBLE（辞退・キャンセル・提出・送信・同意・受検・アップロード・
     パスワード変更・Submit・Delete 等）は**解除手段なしで拒否**。
   - それ以外（CAUTION・判断不能）は既定で拒否だが、読みたい場合は
     `--allow-nav <文言>` で名指しして通す。対象は**リンク（CAUTION・判断不能とも）**と、
     **input[type=button] の CAUTION のみ**。
     `<button>` / `input[type=submit|image]` と IRREVERSIBLE には効かない。
     名指しは4文字以上の部分一致か、文言の完全一致。`--click` と位置で対応。
   - 「申込/確認」のように片が混じる場合は**危険な片が勝つ**（「確認」で救済しない）。
   - **過剰遮断は意図的**。読めないのは不便だが、不可逆な提出は戻せない。
3. 遷移先の制限: `--goto` はログインしたホストと netloc が完全一致するときだけ通す。
   さらにクリック直前に対象要素を再取得して判定し直す（DOM差し替え対策）。
4. ダイアログは常に dismiss: 確認ダイアログを伴う操作は必ず失敗する側に倒す。
5. ファイル選択は常に cancel: アップロードは物理的に成立させない。
6. 本文差分（**補助的な検知。防波堤ではない**）: クリック後の本文に「〜しました」等が
   **増えたら**警告する。クリックの後に走るので原理的に予防はできず、
   気づくための後追いにすぎない。**語尾の列挙は完全ではない。**
   停止するのは「URLが変わらないまま増えた」ときの `strict` だけ
   （遷移した場合は遷移先の過去の完了通知を拾ってしまうため）。

## プラットフォームごとの守りの厚さ
| 軸 | i-web / axol | snar |
|---|---|---|
| URL軸（押す前） | 効く（遷移先が href や form の action から読める） | **効かない**（遷移がほぼ全部 `__doPostBack`） |
| ラベル軸 | 効く | 効く（**これだけ**） |
| 着地検証 | 効く | **効かない**（自ページへ POST で URL が変わらない） |
| 本文差分（補助・完全性なし） | 参考警告のみ | 停止しうる（URL 不変時の strict） |

**snar 型は防波堤が実質1枚。**
`--url-gate strict` にしても URL 軸は無意味で、strict が効くのは本文差分だけ。
「strict にしたから守られている」と読まないこと。

加えて全操作を `_audit.jsonl` に残す（押した要素の文言・判定・理由・最終URL）。

## 認証情報の扱い（portal_check.py と同じ）
- 共通PWは `.env` から実行時に読むだけ。引数・標準出力・保存ファイルに出さない
  （`scrub()` で保存物から除去する）。
- IDとログインURLは `.private/portal-accounts.yaml`（`chmod 600`）。

## 入力欄の値は返さない
画面の要素を一覧する処理（`COLLECT_JS`・`READ_EL_JS`）が集めるのは `a`・`button`・
`input[type=button|submit|image]` だけで、テキスト・メール・パスワード・電話・数値・検索の入力欄、
`textarea`、`select` は集めない。さらに `value` を文言として読むのは、`input` の type が
button・submit・image・reset のときだけ（ボタンの表示文字）。ブラウザの自動入力が別のサイトの ID・
パスワードを入力欄に入れていても、この道具の出力には載らない。

## 使い方
    .venv/bin/python tools/portal_read.py <key> --out <dir> --list
        ログインして、押せる候補を allowed / DENIED の判定つきで一覧する。
        **--click / --goto と併用すると、そこまで進んだ先のページで一覧する。**
    .venv/bin/python tools/portal_read.py <key> --out <dir> \
        --click "全てのメッセージを見る" --click "選考結果" --goto <同一ホストのURL>
        指定した順に読み進め、各ステップで .txt と .png を保存する。
    オプション: --ctx TEXT（--click と同数並べ、同じ文言のボタンを周囲の見出しで特定）
               --allow-nav TEXT（--click と位置で対応。CAUTION のリンク／CAUTION の
               input[type=button] を読む目的で
                                 個別に許可する。4文字以上・ボタンには効かない）
               --nth N（同じ文言が複数あるとき何番目か・既定0。**--click と位置対応**）
               --timeout MS（各ステップの待ち・既定6000）

出力: <dir>/NN_<slug>.txt / .png、<dir>/_audit.jsonl
"""
from __future__ import annotations

import argparse
import collections
import datetime
import json
import pathlib
import posixpath
import re
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from tools.portal_login_shared import safe_login  # noqa: E402
from tools.scrub_util import scrub_deep, shorten_deep  # noqa: E402

# portal_check は import 時に .env を読む（SECRET を確定させる）。ゲートの判定だけを
# テストしたいときに .env を要求してしまうので、import は main() の中に置く。

# ==== ゲートの判定表 =========================================================
#
# 設計:
#
# 【採らない方式】危険語を列挙して当たったら拒否する**ブラックリスト方式**。
#   動詞形しか登録しないと「提出」「登録」が素通りし、文字数で切り分けると危険な長文が通り、
#   末尾の動詞で判定すると `提出をお願いします` `提出（必須）` `Submit` `提出です` `提出→次へ` などが素通りする。
#   どれも同じ型（網羅漏れ）。**列挙し続ける限り終わらない。**
#
# 【この方式】**既定は拒否。読み取りだと積極的に判断できるものだけ通す。**
#   検出網から漏れた文言は、安全審査を通過したのではなく **DENY** になる。
#   これで「知らない言い回し」が増えても危険側には倒れない。
#
# 判定の順序（ラベル片ごと）:
#   1. 常時禁止語（受検・アップロード・パスワード変更 等）        → irrev
#   2. 語幹 × 活用語尾（提出して・辞退する 等）                   → irrev / caution
#   3. 英語の操作語（Submit・Apply・Delete・Withdraw 等）         → irrev / caution
#   4. **末尾が読み取り語**（見る・確認・一覧・書類・情報 等）     → read（ここだけが通る道）
#   5. 語幹で終わる（提出・この内容で登録）                       → irrev / caution
#   6. 語幹を含む（提出をお願いします）                           → caution
#   7. それ以外                                                   → unknown（＝拒否）
#
# 片が1つでも危険なら全体が危険（読み取り語が隣にあっても救済しない）。
#   「申込/確認」→ 申込 が勝って拒否 ／ 「回答/確認」→ 確認 が読み取り語なので通る
#
# 過剰遮断は意図的に受け入れる。読めないのは不便だが、不可逆な提出は戻せない。
# 読みたいのに止まったものは `--allow-nav` で名指し解除する。
# 対象はリンク全般と input[type=button] の CAUTION のみ。irrev には効かない。

# 語幹は2種類に分ける。分ける理由は「読み取りリンクに自然に現れうるか」だけ。
#
# HARD: 読み取りリンクの文言に出てきたら、まず操作ボタンだと考えるべき語。
#   「退会手続きの内容」「辞退届の内容を確認」のように読み取り語で終わっていても
#   **救済しない**。
HARD_STEMS = (
    "辞退", "退会", "解約", "削除", "取消", "取り消し", "キャンセル",
    "支払", "決済", "購入", "同意", "承諾", "送信", "確定", "アップロード", "退室",
)
# SOFT: 読み取りリンクにも普通に現れる語（「提出済み書類」「応募状況一覧」）。
#   既定は拒否のままだが、**記録・状態を指していると積極的に判断できる場合だけ**通す。
#   判定は _soft_read_rescue() を参照。
SOFT_STEMS = (
    "提出", "登録", "応募", "エントリー", "修正", "完了", "受検", "受験",
    "申込", "申し込み", "申し込", "予約", "変更", "開始", "申請", "受付", "ログアウト",
)

# 活用形の展開に使う（従来どおりの2段: 不可逆 / 要注意）。
IRREVERSIBLE_STEMS = HARD_STEMS + ("提出", "登録", "応募", "エントリー", "修正", "完了")
CAUTION_STEMS = ("申込", "申し込み", "申し込", "予約", "変更", "開始", "申請", "受付", "ログアウト")

# 活用語尾。「提出+して」「辞退+する」のように展開する。
# 手書きで並べると必ず抜けるので、語幹との掛け合わせをコードで作る。
CONJUGATION = (
    r"(?:する|します|しました|しよう|して|しており|しない|しろ|せよ|させ|され|"
    r"いたし|致し|ください|下さい|願います|をお願い|お願い)"
)

# 「受検」を丸ごと禁止すると「適性検査の受検状況を見る」まで解除不可で止まる
#。受検そのものを始める形だけを禁止する。
ALWAYS_DENY = re.compile(
    r"パスワード変更|個人情報修正|情報配信停止|退室|"
    r"受検を開始|受検開始|受験開始|受検する|受検します|受験する|"
    r"アップロード|ファイルを選択|支払|決済|購入"
)


def _conjugated(stems: tuple[str, ...]) -> re.Pattern:
    return re.compile(r"(?:" + "|".join(re.escape(x) for x in stems) + r")" + CONJUGATION)


IRREVERSIBLE_CONJ = _conjugated(IRREVERSIBLE_STEMS)
CAUTION_CONJ = _conjugated(CAUTION_STEMS)

# 英語UI。日本語の正規表現では素通りするので別に持つ（小文字で比較）。
IRREVERSIBLE_EN = (
    "submit", "send", "delete", "remove", "withdraw", "cancel", "apply",
    "agree", "accept", "confirm", "register", "signup", "sign-up", "upload",
    "pay", "purchase", "entry", "enroll", "decline",
)
CAUTION_EN = ("reserve", "book", "booking", "change", "edit", "start", "begin", "update")

# 末尾がこれなら「読むための導線」。**通る道はここだけ。**
READ_TAIL = re.compile(
    r"(?:見る|閲覧|読む|参照|確認|一覧|履歴|状況|内容|詳細|結果|書類|情報|"
    r"ダウンロード|表示|戻る|トップ|ページ|メッセージ|お知らせ|通知|について|とは)$"
)
READ_TAIL_EN = (
    "view", "list", "detail", "details", "history", "status", "information",
    "info", "download", "message", "messages", "notice", "top", "back",
    "result", "results", "document", "documents", "faq", "home",
)

# 「記録・状態」を指す語。SOFT 語幹があっても、これがあれば読み取りとみなす。
STATE_MARKER = re.compile(r"済み|状況|履歴|一覧|結果")

# 文中のどこにあってもよい読み取り語（末尾限定の READ_TAIL とは別に数える）。
READ_WORD = re.compile(
    r"見る|閲覧|読む|参照|確認|一覧|履歴|状況|内容|詳細|結果|書類|情報|"
    r"ダウンロード|表示|トップ|ページ|メッセージ|お知らせ|通知"
)

# 「確認する」「表示します」のように読み取り語へ丁寧語が付く形を吸収してから末尾を見る。
# 危険語の活用形は先に判定済みなので、ここで「提出する」を救ってしまうことはない。
READ_POLITE_TAIL = re.compile(
    r"(?:する|します|しました|しよう|してください|して下さい|できます|いただけます)$"
)

# 「〜はこちら」「〜へ」は行き先を指すだけなので、剥がしてから末尾を見る。
# これが無いと「予約変更はこちら」の末尾が「こちら」になって操作語を見落とす。
POINTER_TAIL = re.compile(r"(?:はこちらから|こちらから|はこちら|こちら|より|へ)$")

# 「申込/確認」のように1つの要素へ複数のラベルが入ることがある。分割して個別に見る
# （「確認」だけを見て通すと、隣の「申込」を見落とす）。
LABEL_SPLIT = re.compile(r"[/／・|｜\s、,→>＞»＞]+")

# --allow-nav の文言はこの長さ以上でなければ受け付けない（名指しの担保）。
# ただし文言そのものを丸ごと打った場合（完全一致）は長さを問わない。
ALLOW_NAV_MIN_LEN = 4


def _is_read_tail(core: str) -> bool:
    stripped = READ_POLITE_TAIL.sub("", core) or core
    if READ_TAIL.search(stripped):
        return True
    low = stripped.lower().rstrip(")]）】.!?・")
    return any(low.endswith(w) for w in READ_TAIL_EN)


def _soft_read_rescue(core: str) -> bool:
    """SOFT 語幹を含む文言を「記録・状態の閲覧」とみなしてよいかを判定する。

    通すのは次のどちらか。それ以外は拒否側に倒す。
      (1) 状態語を含む      … 「提出済み書類」「応募状況一覧」「受検状況を見る」
      (2) 読み取り語が2つ以上重なり、かつ末尾も読み取り語
                            … 「登録内容の確認」「提出書類の詳細」
    これで「登録情報」「応募内容」「提出の詳細」のような、語幹に読み取り語が
    1つ付いただけのものは通らない。
    """
    if STATE_MARKER.search(core):
        return True
    return _is_read_tail(core) and len(READ_WORD.findall(core)) >= 2


def _token_verdict(token: str) -> str:
    """ラベル片1つを irrev / caution / read / unknown に分類する。

    既定は unknown（＝拒否）。read と判定できたものだけが通る。
    **危険語幹の判定は末尾判定より先に置く**（順序を逆にすると「退会手続きの内容」
    のように語幹を含むまま末尾だけ読み取り語のラベルが全部通る）。
    """
    token = token.strip()
    if not token:
        return "unknown"
    if ALWAYS_DENY.search(token):
        return "irrev"
    # 活用形は「これから動作する」宣言なので、文中のどこにあっても効かせる。
    if IRREVERSIBLE_CONJ.search(token):
        return "irrev"
    if CAUTION_CONJ.search(token):
        return "caution"

    low = token.lower().strip("()[]（）【】.,!?:：")
    if any(w == low or low.startswith(w) for w in IRREVERSIBLE_EN):
        return "irrev"
    if any(w == low or low.startswith(w) for w in CAUTION_EN):
        return "caution"

    core = POINTER_TAIL.sub("", token) or token

    # --- 危険語幹が先。末尾が読み取り語でも救済しない ---
    if any(x in core for x in HARD_STEMS):
        return "irrev"
    if any(x in core for x in SOFT_STEMS):
        if _soft_read_rescue(core):
            return "read"
        # 活用しない裸の語幹（「エントリーシート提出」等）を irrev に
        # 昇格させる経路が無かった。IRREVERSIBLE_STEMS の SOFT 側6語
        # （提出・登録・応募・エントリー・修正・完了）は、活用形（IRREVERSIBLE_CONJ）
        # と同じ severity にする。CAUTION_STEMS 側（申込・予約・変更・開始・申請・
        # 受付・ログアウト・受検・受験）は活用形も caution のままなので、
        # ここでも昇格させない。
        if any(x in core for x in IRREVERSIBLE_STEMS):
            return "irrev"
        return "caution"

    # --- 語幹を含まないものだけが、末尾判定で通る ---
    if _is_read_tail(core):
        return "read"
    return "unknown"


def verdict(text: str) -> tuple[str, str]:
    """文言全体の判定と、そう判定した根拠のラベル片を返す。

    片が1つでも危険なら全体を危険とみなす（読み取り語が隣にあっても救済しない）。
    """
    tokens = [t for t in LABEL_SPLIT.split(text) if t.strip()] or [text]
    marks = [(t, _token_verdict(t)) for t in tokens]
    for level in ("irrev", "caution"):
        for token, mark in marks:
            if mark == level:
                return level, token
    if any(m == "read" for _, m in marks):
        return "read", text
    return "unknown", text


def _named(text: str, allow_nav: tuple[str, ...]) -> str | None:
    """--allow-nav で「名指し」できているかを判定する。

    4文字以上の部分一致、または文言そのものの完全一致のみを名指しとみなす。
    """
    for a in allow_nav:
        if not a:
            continue
        if a == text or (len(a) >= ALLOW_NAV_MIN_LEN and a in text):
            return a
    return None


def classify(el: dict, allow_nav: tuple[str, ...] = ()) -> tuple[bool, str]:
    """(押してよいか, 理由) を返す。**既定は拒否。**"""
    text = (el.get("text") or "").strip()
    tag = el.get("tag")
    typ = (el.get("type") or "").lower()
    if not text:
        return False, "文言が無い要素は対象外"

    if el.get("truncated"):
        return False, f"文言が長すぎて判定できない（{TEXT_CAP}字超）— 切り詰めた文字列では判定しない"

    is_link = tag == "a"
    is_read_button = tag == "input" and typ == "button"
    level, token = verdict(text)

    if level == "irrev":
        return False, f"IRREVERSIBLE と判定（根拠のラベル片: {token!r}）— 解除不可"
    if not (is_link or is_read_button):
        return False, f"{tag}{'[' + typ + ']' if typ else ''} は既定で押さない（送信系の可能性）"

    if level == "read":
        kind = "リンク" if is_link else "input[type=button]"
        return True, f"{kind}（末尾が読み取り語）"

    # ここから下は read と判断できなかったもの。既定は拒否で、名指しでのみ解除できる。
    #
    # 解除できる範囲:
    #   - <a>                : CAUTION も 判断不能 も名指しで解除できる（従来どおり）
    #   - input[type=button] : **CAUTION のみ**名指しで解除できる。判断不能は拒否のまま。
    # 理由: エントリーの入口が input[type=button] の「申込/確認」になっている画面があり、
    # ここを開かないと設問文が読めない。そのため範囲を「CAUTION の input[type=button]」に限って
    # 名指しで解除できるようにしてある。IRREVERSIBLE は上で早期 return しており解除できない。
    # <button> / input[type=submit|image] も上の分岐で落ちるため対象外。
    why = ("CAUTION と判定（根拠のラベル片: {t!r}）" if level == "caution"
           else "読み取り導線と判断できない（末尾が読み取り語でない）").format(t=token)
    releasable = is_link or (is_read_button and level == "caution")
    if releasable:
        kind = "リンク" if is_link else "input[type=button]"
        name = _named(text, allow_nav)
        if name:
            return True, f"{why} だが --allow-nav {name!r} で名指し許可された{kind}"
        if any(a for a in allow_nav):
            return False, (f"{why} — --allow-nav の文言が短すぎる"
                           f"（{ALLOW_NAV_MIN_LEN}文字以上か、文言の完全一致で名指しすること）")
    if is_read_button and level != "caution":
        return False, (f"{why} — input[type=button] を名指しで解除できるのは CAUTION のときだけ"
                       f"（判断不能は拒否のまま）")
    return False, f"{why} — 読みたい場合のみ --allow-nav で名指しする"


# ==== 第一の軸: URLパス ======================================================
# i-web 型は有用な導線がほぼ全部 `javascript:void(0)` なので、href を見るだけではURL軸が効かない。
# そこで COLLECT_JS が form の action や onclick の中身から遷移先を段階的に解決する。
#
# ラベル文字列には「その操作が可逆か」の情報が十分に無く、しかも文言を書くのは先方である。
# ラベル軸だけに全体重を載せると破られ続ける。遷移先のパスは先方のアプリ構造そのもので、
# こちらが実測して固定できる。
#
# 既定は **observe**: 判定はするが強制しない。「strict なら拒否していた」を
# 監査ログに残し、誤検知の実数を測ってから strict へ上げる。

URL_POLICY_FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "url_policies.yaml"

# ログイン方式からプラットフォームを決める（.private を読まずに済ませる）
LOGIN_TO_PLATFORM = {
    "login_iweb": "iweb", "login_axol": "axol",
    "login_snar": "snar", "login_e2r": "e2r",
}


POLICY_STALE_DAYS = 90


def policy_freshness_warning(policy: dict | None, today=None) -> str | None:
    """方針が古い / 未検証なら警告文を返す（設計書 §3 の約束の実装）。

    先方の画面は変わる。`verified` を書いておきながら誰も読まないと、
    「文書が主張する強度と実装が一致していない」状態になる。
    """
    # None は「未記載サイト（方針そのものが無い）」で、別の経路で拒否される。
    # 空の dict は「方針はあるのに中身が無い」なので警告する。
    if policy is None:
        return None
    verified = policy.get("verified")
    if not verified:
        return "この方針は未検証（verified が空）。--discover で実測してから使うこと"
    try:
        day = datetime.date.fromisoformat(str(verified))
    except ValueError:
        return f"verified の日付を解釈できない（{verified!r}）"
    age = ((today or datetime.date.today()) - day).days
    if age > POLICY_STALE_DAYS:
        return (f"方針の実測から {age} 日経っている（{verified}）。"
                f"先方の画面が変わっている可能性がある。--discover で取り直すこと")
    return None


def load_url_policy(key: str, login_fn) -> tuple[dict | None, str]:
    """(policy, platform名) を返す。policy が None なら「方針未設定」。"""
    platform = LOGIN_TO_PLATFORM.get(getattr(login_fn, "__name__", ""), "")
    if not URL_POLICY_FILE.exists():
        return None, platform
    import yaml
    data = yaml.safe_load(URL_POLICY_FILE.read_text(encoding="utf-8")) or {}
    pol = dict((data.get("platforms") or {}).get(platform) or {})
    if not pol:
        return None, platform
    for field, extra in ((data.get("overrides") or {}).get(key) or {}).items():
        pol[field] = list(pol.get(field) or []) + list(extra or [])
    return pol, platform


def audit_lines(audit: list, scrub, limit: int = 300) -> list[str]:
    """監査ログの各行を JSON 文字列にして返す。

    **順序が仕様**: `scrub` → 切り詰め → 直列化。逆にすると壊れる:
      - 直列化を先にすると、共通PWに `"` や `\\` が含まれるとき JSON エスケープで
        形が変わり `str.replace` が一致しない
      - 切り詰めを先にすると、PWが切り取り境界をまたいだとき断片が平文で残る

    呼び出し側で組み立てると必ず順序を間違えるので、ここ以外で作らないこと。
    """
    return [json.dumps(shorten_deep(scrub_deep(a, scrub), limit), ensure_ascii=False)
            for a in audit]


def normalize_path(path: str) -> tuple[str, str | None]:
    """URLパスを判定用に正規化する。(正規化後のパス, 判定不能の理由 or None)

    なぜ必要か: `--goto` は生の文字列を受け取るので、
    `/applicant/top/../event/index/` のようなドットセグメントを解決しないまま
    照合すると `/applicant/top/` に一致して allow が出る。実際にブラウザが開くのは
    正規化後の `/applicant/event/index/`（forbidden）である。
    `--click` の dest はブラウザのURL正規化を経由するので影響を受けないが、
    判定は1箇所なので両方ここを通す。

    エンコードされた区切り（%2e / %2f / %5c）は、サーバとブラウザで解釈が割れうる。
    既定拒否の方針に従い、**正規化を試みず「判定不能」として拒否側へ倒す**。
    """
    low = (path or "").lower()
    for enc in ("%2e", "%2f", "%5c"):
        if enc in low:
            return path, f"パス区切り・ドットがエンコードされている（{enc}）"
    norm = posixpath.normpath(path or "/")
    if not norm.startswith("/"):
        norm = "/" + norm
    return norm, None


def _segments(path: str) -> list[str]:
    return [seg for seg in path.split("/") if seg]


def path_matches(path: str, entry: str) -> bool:
    """URLパスが方針エントリに一致するか。**照合はここ1箇所だけで行う。**

    2つの落とし穴があり、どちらも実際に踏んだ:

    1. **先頭一致にしてはいけない。** パスの先頭には企業ごとの接頭辞が付く
       （i-web `/example2028/applicant/...`、axol `/zw/s/example_28/mypage/...`）。
       `startswith` で書くと方針が存在する限り全件不一致になる。
    2. **素朴な包含判定でもいけない。** `/applicant/esheet/index` が
       `/applicant/esheet/index_submit` に、`/mypage/top` が `/mypage/topsecretdelete` に
       一致してしまい、未レビューのパスへ allow が出る（逆に `/mypage/ment` が
       `/mypage/mentaiko` を過遮断する）。

    そこで**セグメント列の連続一致**で見る。`/a/b` は `/a/b` と `/a/b/...` に一致し、
    `/a/bc` には一致しない。

    判定関数を分けると必ず片方だけ直し忘れるので（実際 `on_clickable` が
    `startswith` のまま取り残されていた）、呼び出し側はこの関数だけを使うこと。
    """
    want = _segments(entry)
    if not want:
        return False
    have = _segments(path)
    n = len(want)
    return any(have[i:i + n] == want for i in range(len(have) - n + 1))


def policy_hit(path: str, policy: dict | None, field: str) -> str | None:
    """policy[field] のうち path に一致したエントリを返す（無ければ None）。"""
    for entry in (policy or {}).get(field) or []:
        if path_matches(path, entry):
            return entry
    return None


def goto_verdict(dest: str, policy: dict | None, host: str) -> tuple[bool, str]:
    """`--goto` を通してよいかを判定する。**`--url-gate` の値に関わらず常に strict。**

    なぜ observe を効かせないか:
    `--click` はラベル軸とURL軸の**2枚**で守られているが、`--goto` は
    **URL軸の1枚しかない**。observe は「URL軸を観測モードにする」ためのモードなので、
    `--goto` に適用すると**唯一のゲートを外す**ことになる。実際、既定が observe の状態で
    パスワード変更・ログアウト・イベント申込のページへ遷移できていた。

    そもそも `--goto` のURLはこちら側が書くものなので、誤検知を観測する必要がない。
    方針に無いパスへ行きたいときは、`--discover` で実測してから
    `data/url_policies.yaml` に追記する——それが設計した運用（設計書 §8）。
    """
    parsed = urllib.parse.urlparse(dest)
    if parsed.scheme not in ("http", "https"):
        return False, f"scheme が http/https でない（{parsed.scheme or '無し'}）"
    # 前方一致だと mypage.example.jp.evil.com や mypage.example.jp@evil.com を通す。
    if parsed.netloc != host:
        return False, f"ログイン先ホスト({host})の外（{parsed.netloc or '無し'}）"
    level, reason = url_verdict(dest, policy, "readable")
    if level == "allow":
        return True, reason
    if level == "unknown":
        return False, (f"{reason} — --discover で実測してから "
                       f"data/url_policies.yaml に追記すること")
    return False, reason


BODY_TEXT_JS = ("() => document.body ? document.body.innerText"
                ".replace(/\\s+/g, ' ').trim() : ''")

# 「処理が済んだ」ことを示す言い回し。
#
# **この検出は補助的なもので、完全性を主張しない。** 日本語の言い回しは無限にあり、
# 列挙で閉じないことは7ラウンドの検査で実証済み（同じ型の指摘が繰り返し出た）。
# 実際の防波堤は URL軸・ラベル軸・着地検証の3つであって、ここは
# **「起きてしまったかもしれないことに気づくための後追いの検知器」**である。
# クリックの後に走る以上、原理的に**予防はできない**。
COMPLETION_SUFFIX = (
    r"(?:しました|されました|いたしました|致しました|完了しました|が完了|"
    r"を受け付け|受け付けました|承りました|を承り|済みとなりました|"
    r"されています|済みです|が受理|を受理)"
)

# 語幹を伴わずに単体で「済んだ」ことを示す言い回し。
COMPLETION_STANDALONE = (
    r"受理(?:いたし|致し|され|し)ました|処理(?:され|いたし|致し)ました|"
    r"取(?:り)?消されました|承りました|送信済みです"
)


def _completion_pattern() -> re.Pattern:
    stems = "|".join(re.escape(x) for x in HARD_STEMS + SOFT_STEMS)
    return re.compile(r"(?:" + stems + r")" + COMPLETION_SUFFIX
                      + r"|(?:" + COMPLETION_STANDALONE + r")")


COMPLETION_EVIDENCE = _completion_pattern()


def completion_evidence(before: str, after: str) -> list[str]:
    """クリック後に「処理が済んだ」文言が**増えた**かを見る（補助的な検知）。

    なぜ必要か: snar（ASP.NET WebForms）は自ページへPOSTするので
    **クリックしてもURLが変わらない**。そのため URL軸も着地検証も機能せず、
    ラベル軸1枚しか残らない。実際に「キャンセルされました」が処理されたのに
    着地検証は `level=allow` を返していた。

    **集合ではなく出現回数で比較する**。同じ文言が
    もう1件増えた場合——「予約がキャンセルされました」が履歴に1行足された場合——
    集合差分だと新規発生を見逃す。

    **完全性は主張しない。**語尾の列挙は閉じない。ここで拾えなかったものは
    拾えないままである。
    """
    was = collections.Counter(COMPLETION_EVIDENCE.findall(before or ""))
    now = collections.Counter(COMPLETION_EVIDENCE.findall(after or ""))
    return sorted(phrase for phrase in now if now[phrase] > was[phrase])


def check_landing(page_url: str, policy: dict | None, audit: list, url_gate: str,
                  enforce: bool = False, exc=RuntimeError) -> None:
    """着地したURLを検証する。`enforce=True` なら url_gate に関わらず止める。

    `--goto` は「これから開くURL」を事前検証するだけでは足りない。サーバが302で
    forbidden へ飛ばす経路が実在する（直接 goto するとトップへ飛ばされるページがある）。
    """
    level, reason = url_verdict(page_url, policy, "readable")
    audit.append({"action": "landing", "url": page_url, "level": level, "reason": reason,
                  "url_gate": url_gate,
                  "enforced": "always-strict" if enforce else url_gate})
    if level != "deny":
        return
    if enforce or url_gate == "strict":
        raise exc(f"着地したURLが許可外: {page_url} — {reason}")
    print(f"    [observe] 着地が strict なら停止対象: {page_url} — {reason}")


def make_dialog_handler(audit: list, scrub=lambda t: t):
    """確認ダイアログのハンドラを作る。**常に dismiss する（accept しない）。**

    確認ダイアログを伴う操作は「失敗する側」に倒すのが読み取り専用の担保。

    併せて**本文を監査ログに残す**: `alert()` でしか出ない完了通知は本文差分の
    対象外なので、ここで記録しておかないと痕跡が残らない。
    """
    def _on_dialog(dialog):
        audit.append({"action": "dialog", "type": dialog.type, "message": dialog.message})
        print(f"    ⚠ ダイアログを却下した（type={dialog.type}）: {scrub(dialog.message)[:120]}")
        dialog.dismiss()
    return _on_dialog


def make_filechooser_handler(audit: list):
    """ファイル選択のハンドラを作る。**常に空で確定する（アップロードを成立させない）。**"""
    def _on_filechooser(chooser):
        audit.append({"action": "filechooser", "cancelled": True})
        print("    ⚠ ファイル選択を取り消した（アップロードはしない）")
        chooser.set_files([])
    return _on_filechooser


def do_goto(page, dest: str, policy: dict | None, host: str, audit: list,
            url_gate: str = "observe", timeout: int = 6000) -> None:
    """`--goto` の1ステップ: 事前検証 → 遷移 → **着地検証**。

    事前検証だけでは足りない。サーバが302で forbidden へ飛ばす経路が実在する
    （直接 goto するとトップへ飛ばされるページがある）。
    どちらの検証も `--url-gate` の値に関わらず常時 strict。

    `main()` の中に直接書くとテストから触れないので、ここに切り出してある。
    """
    check_goto(dest, policy, host, audit, url_gate)
    audit.append({"action": "goto", "url": dest})
    page.goto(dest, timeout=45000, wait_until="domcontentloaded")
    page.wait_for_timeout(timeout)
    check_landing(page.url, policy, audit, url_gate, enforce=True, exc=SystemExit)


def check_goto(dest: str, policy: dict | None, host: str, audit: list,
               url_gate: str = "observe") -> None:
    """`--goto` の可否を判定し、通らなければ `SystemExit` で止める。

    **`url_gate` は記録のためだけに受け取る。判定には使わない**（常に strict）。
    強制を `main()` の中に書くとテストから触れないので、ここに切り出してある。
    """
    ok, reason = goto_verdict(dest, policy, host)
    audit.append({"action": "goto_gate", "url": dest, "allowed": ok, "reason": reason,
                  "url_gate": url_gate, "enforced": "always-strict"})
    if not ok:
        raise SystemExit(
            f"URLゲートで拒否（--goto は --url-gate に関わらず常に strict）: {dest} — {reason}")


def url_verdict(dest: str, policy: dict | None, field: str = "readable") -> tuple[str, str]:
    """遷移先URLを allow / deny / unknown に判定する。

    unknown は「判定できない」であって「安全」ではない。呼び出し側が
    第二の軸（ラベル）と第三の軸（着地検証）で埋める。
    """
    if policy is None:
        return "unknown", "url_policies に方針が無い"
    if not dest:
        return "unknown", "遷移先を解決できなかった"
    path, undecidable = normalize_path(urllib.parse.urlparse(dest).path or "/")
    if undecidable:
        return "deny", undecidable
    bad = policy_hit(path, policy, "forbidden")
    if bad:
        return "deny", f"forbidden に一致（{bad}）"
    good = policy_hit(path, policy, field)
    if good:
        return "allow", f"{field} に一致（{good}）"
    return "deny", f"{field} に無いパス（{path}）"


# 走査した要素に印を付ける。index（nth）で後から掴み直すと、evaluate とクリックの間に
# DOM が変わったとき別の要素を押しうる。属性で固定する。
MARK_ATTR = "data-portal-read-uid"

# 判定に使う文言は**切り詰めない**。120字で切ってから判定すると、切った位置が
# たまたま読み取り語になって通る（「…退会することに同意します」を切ると read になる）。上限を超えたものは判定不能として拒否する。
TEXT_CAP = 2000

# 画面の要素の文言を返す JS。**テキスト入力欄・パスワード欄・textarea・select の値は返さない。**
# value を読むのは input の type が button・submit・image・reset のとき（ボタンの表示文字）だけ。
# ブラウザの自動入力が入れた別サイトの ID・パスワードが、出力に載らないようにするため。
READ_EL_JS = """e => {
  const tag0 = e.tagName.toLowerCase();
  const typ0 = (e.getAttribute('type') || '').toLowerCase();
  const val = (tag0 === 'input' && ['button', 'submit', 'image', 'reset'].includes(typ0)) ? e.value : '';
  const raw = (e.innerText || val || e.getAttribute('alt') || '')
                .replace(/\\s+/g, ' ').trim();
  return {
    tag: e.tagName.toLowerCase(),
    type: e.getAttribute('type') || '',
    text: raw.slice(0, 2000),
    truncated: raw.length > 2000,
  };
}"""

# 集める対象はボタン類（a・button・input[type=button|submit|image]）だけ。
# input[type=text|email|password|tel|number|search]・textarea・select は集めない（値を返さない）。
# value を文言として読むのは input の type が button・submit・image・reset のときだけ。
COLLECT_JS = r"""() => {
  const sel = 'a, button, input[type=button], input[type=submit], input[type=image]';
  const BTN_TYPES = ['button', 'submit', 'image', 'reset'];
  const out = [];
  // form の action 属性が無いと f.action は現在URLを返す。これを遷移先として
  // 採用すると「同じページに留まる＝安全」と誤読してしまう（実測: i-web の
  // formDetail は action 無しで、実際は /applicant/message/detail/ へ飛ぶ）。
  // 行き先はサーバ側が決めるので、**解決不能として扱う**。
  const formDest = (f) => (f.getAttribute('action') || '').trim();


  document.querySelectorAll(sel).forEach((e, i) => {
    // 判定した要素とクリックする要素を同一に保つための印（index では DOM 変化でズレる）
    e.setAttribute('data-portal-read-uid', String(i));
    const tag = e.tagName.toLowerCase();
    const typ = (e.getAttribute('type') || '').toLowerCase();
    const val = (tag === 'input' && BTN_TYPES.includes(typ)) ? e.value : '';
    const raw = (e.innerText || val || e.getAttribute('alt') || '')
                  .replace(/\s+/g, ' ').trim();
    // 判定は完全文字列で行う。切り詰めた文字列で判定すると、切った位置が
    // たまたま読み取り語になって通る。
    const text = raw.slice(0, 2000);
    const truncated = raw.length > 2000;
    // 「回答/確認」のように文言が同じボタンを取り違えないよう、周囲の見出しを添える
    let ctx = '', pp = e.parentElement;
    while (pp && pp !== document.body) {
      const t = (pp.innerText || '').replace(/\s+/g, ' ').trim();
      if (t.length > text.length + 8) { ctx = t.slice(0, 90); break; }
      pp = pp.parentElement;
    }
    const rawHref = e.getAttribute('href') || '';
    const onclick = e.getAttribute('onclick') || '';
    const src = rawHref + ' ' + onclick;
    let dest = '', how = '';

    // 段1: 通常のリンク（e.href プロパティは相対パスが解決済みで返る）
    if (tag === 'a' && rawHref && !/^javascript:/i.test(rawHref) && !/^#/.test(rawHref)) {
      dest = e.href; how = 'href';
    }
    // 段2: document.<formName>.submit() → その form の action
    if (!dest) {
      const m = src.match(/document\.([A-Za-z_][\w$]*)\.submit\s*\(/)
             || src.match(/document\.forms\[['"]([^'"]+)['"]\]\.submit\s*\(/);
      if (m) {
        const f = document.forms[m[1]] || document.querySelector('form[name="' + m[1] + '"]');
        if (f && formDest(f)) {
          dest = f.action;
          how = 'form.action(' + m[1] + (f.method ? ',' + f.method.toLowerCase() : '') + ')';
        } else { how = f ? 'form-no-action(' + m[1] + ')' : 'form-not-found(' + m[1] + ')'; }
      }
    }
    // 段2c: jQuery 形式 $('#formX').submit() （i-web のナビ・メッセージ一覧はこれ）
    if (!dest) {
      const m = src.match(/\$\(\s*['"]#([\w:.-]+)['"]\s*\)\s*\.submit\s*\(/);
      if (m) {
        const f = document.getElementById(m[1]);
        if (f && f.tagName === 'FORM' && formDest(f)) {
          dest = f.action;
          how = 'form.action#' + m[1] + (f.method ? ',' + f.method.toLowerCase() : '');
        } else { how = (f && f.tagName === 'FORM') ? 'form-no-action#' + m[1]
                                                   : 'form-not-found#' + m[1]; }
      }
    }
    // 段2d: fooSubmit(引数) 形式。関数名の前半と一致する form を探す
    //       （i-web のメッセージ本文は formDetailSubmit(301) で開く）
    if (!dest) {
      const m = src.match(/([A-Za-z_][\w$]*?)Submit\s*\(/);
      if (m) {
        const want = m[1].toLowerCase().replace(/^javascript:/, '');
        const cands = Array.from(document.forms).filter(f => {
          const n = ((f.getAttribute('name') || '') + ' ' + (f.id || '')).toLowerCase();
          return n.includes(want) || (n.trim() && want.includes(n.trim()));
        });
        if (cands.length === 1 && formDest(cands[0])) {
          dest = cands[0].action;
          how = 'form.action~' + m[1] + 'Submit';
        } else if (cands.length === 1) {
          how = 'form-no-action~' + m[1] + 'Submit';
        } else if (cands.length > 1) {
          how = 'form-ambiguous~' + m[1] + '(' + cands.length + ')';
        }
      }
    }
    // 段2b: フォーム内の要素で、関数呼び出しが同一フォームを送る形
    if (!dest) {
      const m = src.match(/([A-Za-z_][\w$]*)\s*\(/);
      const f = e.closest('form');
      if (m && f && formDest(f) && !/^(void|__doPostBack)$/.test(m[1])) {
        dest = f.action;
        how = 'enclosing-form(' + m[1] + '->' + (f.getAttribute('name') || '?') + ')';
      }
    }
    // 段3: onclick 内に直接書かれたURL/パス
    if (!dest) {
      const m = src.match(/['"](https?:\/\/[^'"]+|\/[A-Za-z0-9_\-\/.]+)['"]/);
      if (m) { try { dest = new URL(m[1], location.href).href; how = 'literal'; } catch (_) {} }
    }
    // 段4: 解決不能
    if (!dest) {
      // 途中の段が付けた診断（form-no-action 等）は残す。url_policies を書くときに
      // 「なぜ解決できなかったか」が分からないと手が打てない。
      how = how || (/__doPostBack/.test(src) ? 'postback'
                 : (/^#/.test(rawHref) ? 'fragment'
                 : ((rawHref || onclick) ? 'opaque' : 'no-href')));
    }
    const r = e.getBoundingClientRect();
    out.push({ i, tag, type: e.getAttribute('type') || '', text, truncated, ctx,
               raw_href: rawHref.slice(0, 100), onclick: onclick.slice(0, 100),
               dest, how, visible: !!(r.width || r.height) });
  });
  return { targets: out, forms: Array.from(document.forms).map(f => ({
    name: f.getAttribute('name') || '', id: f.id || '',
    action: f.action || '', method: (f.method || '').toLowerCase() })) };
}"""


def collect(page) -> list[dict]:
    """走査してクリック候補を返す（遷移先URLの解決結果 dest / how を含む）。"""
    return [e for e in page.evaluate(COLLECT_JS)["targets"] if e["visible"] and e["text"]]


def resolve_targets(page) -> tuple[list[dict], list[dict]]:
    """クリックせずに、各要素の遷移先URLと、ページ上の form 一覧を返す。"""
    got = page.evaluate(COLLECT_JS)
    return ([e for e in got["targets"] if e["visible"] and e["text"]], got["forms"])


def slug(text: str, n: int) -> str:
    s = re.sub(r"[^0-9A-Za-z぀-ヿ一-鿿]+", "_", text)[:40].strip("_")
    return f"{n:02d}_{s or 'step'}"


def positional(values: list, n: int, default):
    """`--click` と位置で対応するオプション（--ctx / --allow-nav / --nth）の n 番目を返す。

    省略した位置は default になる。3つのオプションで規則をそろえるために関数化した
    （単一値にすると `--click A --click B --nth 2` が A にも nth=2 を効かせてしまう）。
    """
    return values[n] if n < len(values) else default


def observe_reason(u_level: str, u_reason: str, on_clickable, here: str) -> str:
    """observe で「strict なら拒否していた」と出すときの理由文を組み立てる。

    would_block は「遷移先が deny」または「現在ページが clickable でない」の
    どちらでも真になる。理由を u_reason だけにすると、readable に一致した遷移が
    「readable に一致」という理由で拒否されたように見えて読み手が誤る。
    strict 側のエラー文と同じ組み立てにそろえる。
    """
    why = u_reason if u_level == "deny" else ""
    if on_clickable is False:
        why = (f"{why} / " if why else "") + f"現在ページ {here} は clickable でない"
    return why


def guarded_click(page, text: str, nth: int, timeout: int, audit: list,
                  ctx: str = "", allow_nav: tuple[str, ...] = (),
                  policy: dict | None = None, url_gate: str = "off") -> None:
    """文言（と必要なら周囲の文脈）でクリック対象を決め、二重ゲートを通ったものだけ押す。"""
    cands = [e for e in collect(page) if text in e["text"]]
    if ctx:
        cands = [e for e in cands if ctx in (e.get("ctx") or "")]
    if not cands:
        raise RuntimeError(f"クリック候補が見つからない: text={text!r} ctx={ctx!r}")
    if nth >= len(cands):
        raise RuntimeError(f"候補は{len(cands)}件しかない（--nth {nth} は範囲外）: {text!r}")
    el = cands[nth]

    # --- 第一の軸: URL ---------------------------------------------------
    # observe では記録だけ。strict では拒否する。両方を通ったものだけ押す（AND）。
    here = urllib.parse.urlparse(page.url).path or "/"
    # ここで startswith を使うと企業プレフィックスで常に False になり、
    # observe の「strict なら拒否していた」が正当な遷移も含め常に True になって
    # 誤検知の実数が測れなくなる。判定は path_matches に一本化する。
    on_clickable = (policy_hit(here, policy, "clickable") is not None) if policy else None
    u_level, u_reason = url_verdict(el.get("dest", ""), policy, "readable")
    url_note = {"url_level": u_level, "url_reason": u_reason,
                "dest": el.get("dest", ""), "how": el.get("how", ""),
                "here": here, "here_clickable": on_clickable}
    would_block = (u_level == "deny") or (on_clickable is False)
    if url_gate == "strict" and would_block:
        audit.append({"action": "url_gate_block", "query": text, **url_note})
        raise RuntimeError(
            f"URLゲートで拒否: {el['text'][:40]!r} -> {el.get('dest') or '(不明)'} — {u_reason}"
            + ("" if on_clickable is not False else f" / 現在ページ {here} は clickable でない"))

    # --- 第二の軸: ラベル -------------------------------------------------
    ok, reason = classify(el, allow_nav)
    audit.append({"action": "click", "query": text, "ctx_filter": ctx, "nth": nth,
                  "target": el["text"], "target_ctx": el.get("ctx", ""),
                  "tag": el["tag"], "allowed": ok, "reason": reason,
                  "url_gate": url_gate, "would_block_if_strict": would_block, **url_note})
    if url_gate == "observe" and would_block:
        why = observe_reason(u_level, u_reason, on_clickable, here)
        print(f"    [observe] strict なら拒否していた: {el['text'][:34]!r}"
              f" -> {el.get('dest') or '(不明)'} — {why}")
    if not ok:
        raise RuntimeError(f"ゲートで拒否: {el['text']!r} — {reason}")

    handle = page.locator(f'[{MARK_ATTR}="{el["i"]}"]')
    found = handle.count()
    if found != 1:
        raise RuntimeError(f"クリック対象を一意に特定できない（該当{found}件）: {el['text']!r}")

    # 押す直前にその要素自身をもう一度読み、判定をやり直す。
    # collect() の evaluate とクリックの間に DOM が差し替わっていたらここで止まる。
    fresh = handle.evaluate(READ_EL_JS)
    ok2, reason2 = classify(fresh, allow_nav)
    if fresh["text"] != el["text"] or fresh["tag"] != el["tag"] or not ok2:
        audit.append({"action": "abort", "why": "クリック直前の再判定で不一致",
                      "before": el["text"], "after": fresh["text"],
                      "before_tag": el["tag"], "after_tag": fresh["tag"],
                      "recheck_allowed": ok2, "recheck_reason": reason2})
        raise RuntimeError(
            f"クリック直前の再判定で拒否: 判定時={el['text']!r}({el['tag']}) "
            f"→ 直前={fresh['text']!r}({fresh['tag']}) — {reason2}")

    before_body = page.evaluate(BODY_TEXT_JS)
    before_url = page.url
    handle.click(timeout=timeout)
    page.wait_for_timeout(timeout)

    # --- 第三の軸: 着地の検証 ---------------------------------------------
    check_landing(page.url, policy, audit, url_gate)

    # --- 補助的な検知: 本文の差分（URLが変わらない実装への備え） -------------
    # **ページが遷移した場合、before と after は比較にならない。** 遷移先には過去の
    # 完了通知が普通に載っているので、差分を取れば必ず「新規」に見える
    #。
    # そこで**URLが変わらなかったときだけ**停止に使う。これは snar の postback が該当し、
    # 遷移した場合は着地検証（URL軸）が守るので警告に留める。
    evidence = completion_evidence(before_body, page.evaluate(BODY_TEXT_JS))
    if evidence:
        same_url = page.url == before_url
        audit.append({"action": "completion_evidence", "phrases": evidence,
                      "url": page.url, "url_gate": url_gate, "same_url": same_url})
        print(f"    ⚠ クリック後の本文に「処理が済んだ」文言が増えた: {evidence}"
              f"{'（URL不変）' if same_url else '（遷移あり・参考）'}")
        if same_url and url_gate == "strict":
            raise RuntimeError(
                f"URLが変わらないまま「処理が済んだ」文言が増えた（{evidence}）。"
                f"読み取りのつもりが状態を変えていないか確認すること")


def main() -> int:
    # portal_check の資産（ログイン方式・PORTALS・scrub・save）をそのまま使う。
    from playwright.sync_api import sync_playwright
    from tools.portal_check import (PORTALS, _accounts, _judge_logged_in, portal_secret,
                                    require_secret, save, scrub)

    ap = argparse.ArgumentParser(description="応募者ページを読み取り専用で読み進める")
    ap.add_argument("key", help=f"PORTALS のキー（例: {', '.join(list(PORTALS)[:3])} ...）")
    ap.add_argument("--out", required=True, help="保存先ディレクトリ")
    ap.add_argument("--list", action="store_true", help="押せる候補を判定つきで一覧して終わる")
    ap.add_argument("--discover", action="store_true",
                    help="**クリックせずに**各要素の遷移先URLを解決して一覧・保存する"
                         "（未記載サイトの url_policies を実測で埋めるため）")
    ap.add_argument("--click", action="append", default=[], metavar="TEXT")
    ap.add_argument("--goto", action="append", default=[], metavar="URL")
    ap.add_argument("--allow-nav", action="append", default=[], metavar="TEXT",
                    help="CAUTION（予約・申込等）に当たるリンク、および CAUTION の "
                         "input[type=button] を、遷移して読む目的で個別に許可する。"
                         "--click と位置で対応。4文字以上。"
                         "<button>/input[type=submit|image] と IRREVERSIBLE には効かない")
    ap.add_argument("--ctx", action="append", default=[], metavar="TEXT",
                    help="--click と同数を並べ、同じ文言のボタンを周囲の見出しで特定する（空文字で無指定）")
    ap.add_argument("--nth", action="append", type=int, default=[], metavar="N",
                    help="同じ文言が複数あるとき何番目か（0始まり・既定0）。"
                         "**--ctx / --allow-nav と同じく --click と位置で対応する**。"
                         "省略した位置は0。")
    ap.add_argument("--timeout", type=int, default=6000)
    ap.add_argument("--url-gate", choices=("off", "observe", "strict"), default="observe",
                    help="第一の軸（URLパス）の効かせ方。observe=判定するが強制せず記録だけ"
                         "（既定・Phase 1）、strict=拒否する、off=無効。"
                         "**--goto にはこの指定は効かず、常に strict**"
                         "（--goto はURL軸が唯一の防波堤のため）。"
                         "**snar 型では strict にしてもURL軸は実効的に無意味**"
                         "（遷移先が事前に読めず、POST後もURLが変わらないため）。"
                         "snar で strict が効くのは本文差分チェックだけ")
    ap.add_argument("--headed", action="store_true", help="画面を出して実行する（人が横で見る用）")
    ap.add_argument("--hold", type=int, nargs="?", const=900, metavar="SEC",
                    help="全ステップ後もブラウザを開いたままにして人が操作できるようにする"
                         "（既定900秒）。画面が変わるたびに保存する。"
                         "<out>/STOP を作ると即終了。この道具は入力も送信もしない（人が操作する）")
    ap.add_argument("--profile", metavar="DIR",
                    help="Cookieを残す永続プロファイルのディレクトリ。指定すると2回目以降は"
                         "ログインを省略する（短時間の再ログインを企業側に見せないため）。"
                         "gitignore済みの場所を指定すること")
    args = ap.parse_args()

    if args.key not in PORTALS:
        raise SystemExit(f"PORTALS に {args.key} がない。定義済み: {', '.join(PORTALS) or '(なし。tools/portal_check.py の PORTALS に足す)'}")
    require_secret()
    label, login, _groups = PORTALS[args.key]
    policy, platform = load_url_policy(args.key, login)
    account = _accounts().get(args.key, {})
    url, uid = account.get("login_url"), account.get("user_id")
    if not (url and uid):
        raise SystemExit(f"{args.key}: .private/portal-accounts.yaml に login_url / user_id がない")

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    audit: list[dict] = []

    with sync_playwright() as pw:
        # --profile を指定すると Cookie を残す永続プロファイルで起動する。
        # なぜ必要か: このツールは1回の実行ごとに新しい
        # ブラウザでログインし直す。読み進めるたびにコマンドを分けると短時間に
        # 何度もログインすることになり、**企業側から不審なアクセスに見える**。
        # プロファイルを残せば2回目以降はセッションが生きており、ログインを
        # 省略できる（下の _already_logged_in 判定）。
        # 置き場所は .private/ か scratchpad のような gitignore 済みの場所にする。
        ua = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
        ctx_kwargs = dict(
            locale="ja-JP",
            viewport={"width": 1440, "height": 1300},
            user_agent=ua,
        )
        if args.profile:
            profile_dir = pathlib.Path(args.profile).expanduser()
            profile_dir.mkdir(parents=True, exist_ok=True)
            browser = None
            context = pw.chromium.launch_persistent_context(
                str(profile_dir), headless=not args.headed, **ctx_kwargs)
            page = context.pages[0] if context.pages else context.new_page()
        else:
            browser = pw.chromium.launch(headless=not args.headed)
            context = browser.new_context(**ctx_kwargs)
            page = context.new_page()
        # ゲート3: 確認ダイアログは必ず却下する（accept しない）
        page.on("dialog", make_dialog_handler(audit, scrub))
        # ゲート4: ファイル選択は必ず取り消す（アップロードを成立させない）
        page.on("filechooser", make_filechooser_handler(audit))

        try:
            # 永続プロファイルでセッションが生きていればログインを省略する
            #
            reused = False
            if args.profile:
                try:
                    page.goto(url, timeout=45000, wait_until="domcontentloaded")
                    page.wait_for_timeout(2000)
                    probe: dict = {}
                    if _judge_logged_in(page, probe) and not page.query_selector(
                            "input[type=password]"):
                        reused = True
                        print(f"[{label}] 既存セッションを再利用（ログインを省略）")
                        audit.append({"action": "session_reused", "key": args.key,
                                      "url": scrub(page.url)})
                except Exception as e:  # 失敗したら普通にログインする
                    # scrub してから切り詰める（逆だと秘密が切れ目をまたいで断片が残る）
                    audit.append({"action": "session_probe_failed", "error": scrub(str(e))[:200]})
            if not reused:
                # Playwright の例外本文（Call log）には fill した値が載りうる。素通しすると
                # トレースバックでパスワードが端末・ログに平文で出るので、safe_login で
                # scrub 済みの文字列にしてから表示する（portal_login_shared と同じ形）。
                # return しても外側の finally（audit 保存・context/browser の close）は走る。
                with portal_secret(args.key):  # 会社専用のPWが .env にあればそれで入る（無ければ共通PW）
                    err = safe_login(login, page, url, uid, scrub)
                if err:
                    print(f"error: [{label}] ログインの操作で失敗: {err}", file=sys.stderr)
                    return 1
            host = urllib.parse.urlparse(page.url).netloc
            # portal_check の判定を使う。「PW欄が無ければ成功」だけだと、PW欄の無い
            # エラーページを成功と誤判定する。
            login_record: dict = {}
            logged_in = _judge_logged_in(page, login_record)
            audit.append({"action": "login", "key": args.key, "logged_in": logged_in,
                          "url": scrub(page.url), "title": page.title(), **login_record})
            print(f"[{label}] logged_in={logged_in} title={page.title()!r}")
            print(f"[{label}] URLゲート={args.url_gate}（--goto は常に strict）"
                  f" platform={platform or '(不明)'}"
                  f" 方針={'あり' if policy else 'なし（未記載サイト）'}")
            stale = policy_freshness_warning(policy)
            if stale:
                print(f"[{label}] ⚠ 方針の鮮度: {stale}")
                audit.append({"action": "policy_stale", "warning": stale})
            audit.append({"action": "url_policy", "platform": platform,
                          "has_policy": bool(policy), "mode": args.url_gate})
            if not logged_in:
                marker = login_record.get("login_error_marker")
                raise SystemExit(
                    "ログインできていない"
                    + (f"（エラー文言「{marker}」を検出）" if marker else "（パスワード欄が残っている）"))

            step = 0
            save(page, out, slug("top", step))

            if args.discover:
                targets, forms = resolve_targets(page)
                rows = [{k: t[k] for k in ("tag", "type", "text", "how", "dest",
                                           "raw_href", "onclick")} for t in targets]
                (out / "_discover.json").write_text(
                    json.dumps(scrub_deep({"url": page.url, "host": host,
                                           "targets": rows, "forms": forms},
                                          scrub), ensure_ascii=False, indent=2),
                    encoding="utf-8")
                print(f"\n遷移先の解決結果（{page.url}）— クリックはしていない:")
                by_how: dict[str, int] = {}
                for t in targets:
                    by_how[t["how"].split("(")[0]] = by_how.get(t["how"].split("(")[0], 0) + 1
                    print(f"  [{t['how']:<28}] {t['text'][:34]!r:<38} -> {scrub(t['dest']) or '(不明)'}")
                print("\n解決方法の内訳:", ", ".join(f"{k}={v}" for k, v in sorted(by_how.items())))
                resolved = sum(1 for t in targets if t["dest"])
                print(f"解決できた: {resolved}/{len(targets)}")
                return 0

            for n, target in enumerate(args.click):
                step += 1
                # --ctx / --allow-nav / --nth はいずれも --click と位置で対応させる
                # （実行全体に効かせない）。規則は positional() に一本化した。
                ctx = positional(args.ctx, n, "")
                nav_text = positional(args.allow_nav, n, None)
                nav = (nav_text,) if nav_text is not None else ()
                nth = positional(args.nth, n, 0)
                guarded_click(page, target, nth, args.timeout, audit, ctx, nav,
                              policy, args.url_gate)
                save(page, out, slug(target, step))
                print(f"  step{step}: click {target!r} -> {page.url}")

            for dest in args.goto:
                step += 1
                # --goto は URL軸が唯一の防波堤なので、--url-gate の値に関わらず常に strict。
                do_goto(page, dest, policy, host, audit, args.url_gate, args.timeout)
                save(page, out, slug("goto", step))
                print(f"  step{step}: goto -> {page.url}")

            # --list は **最後に到達したページ** で一覧する。
            # 以前は --click より先に評価して return していたため、
            # 「1段進んだ先で押せるものを見る」ができず、遷移先のリンク文言を
            # 保存済みテキストから推測するしかなかった。--list 単独の従来の使い方
            # （ログイン直後のページで一覧）は、--click も --goto も無いので変わらない。
            if args.list:
                print(f"\n押せる候補（{page.url}）:")
                for e in collect(page):
                    ok, reason = classify(e, tuple(args.allow_nav))
                    mark = "allowed" if ok else "DENIED "
                    print(f"  [{mark}] <{e['tag']}> {e['text'][:60]!r}  # {reason}")
                    if e.get("ctx"):
                        print(f"            ctx: {e['ctx'][:88]}")

            # --hold: 全ステップ後もブラウザを開いたままにして、人が操作できるようにする。
            # なぜ必要か: 読み進めるたびにコマンドを分けると
            # そのつどブラウザを起動してログインし直すことになり、**短時間に何度も
            # ログインするのは企業側から不審に見える**。開いたままにすれば
            # 1回のログインで、人の操作とAIの読み取りを同じセッションで行える。
            # 画面が変わるたびに保存するので、プルダウン選択で条件付き項目が
            # 現れるような**URLが変わらない変化**も拾える。
            # 入力・送信はしない（このツールは読み取り専用のまま）。人が操作する。
            if args.hold:
                stop = out / "STOP"
                print(f"\n[hold] ブラウザを開いたまま最大 {args.hold} 秒待ちます。"
                      f"\n[hold] 画面が変わるたびに保存します。"
                      f"\n[hold] 早く終わらせるには次のファイルを作ってください: {stop}")
                deadline = datetime.datetime.now() + datetime.timedelta(seconds=args.hold)
                last_sig = None
                held = 0
                while datetime.datetime.now() < deadline and not stop.exists():
                    try:
                        page.wait_for_timeout(4000)
                        body = page.evaluate(
                            "() => document.body ? document.body.innerText : ''")
                        sig = (page.url, len(body), body[:400])
                    except Exception as e:  # タブが閉じられた等
                        # 例外本文に入力値が載りうる。scrub してから切り詰める（逆だと断片が残る）
                        print(f"[hold] ページを読めなくなったので終了します: {scrub(str(e))[:120]}")
                        break
                    if sig != last_sig:
                        last_sig = sig
                        held += 1
                        step += 1
                        save(page, out, slug(f"hold{held}", step))
                        print(f"  [hold] 変化を保存 -> {page.url}")
                        audit.append({"action": "hold_snapshot", "url": scrub(page.url),
                                      "n": held})
                print("[hold] 終了します。")
        finally:
            # 監査ログも保存物なので scrub を通す。**直列化の前に値へ掛ける**
            # （後から一括で掛けると、PWに " や \\ が入っていた場合に JSON エスケープで
            # 一致しなくなる）。最後にもう一度掛けるのは保険。
            lines = audit_lines(audit, scrub)
            (out / "_audit.jsonl").write_text(
                scrub("\n".join(lines)) + "\n", encoding="utf-8",
            )
            context.close()
            if browser is not None:
                browser.close()

    print(f"\n保存先: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
