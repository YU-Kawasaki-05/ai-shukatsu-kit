---
name: doc-writer
description: Use when the user wants to write any job application document: entry sheets (ES), motivation letters, self-introductions, cover letters, or answers to company-specific questions. Always reads self/ materials before writing. Saves output with version numbers under entries/. Trigger on "ESを書いて", "設問に答えて", "志望動機を作って", "書類を書きたい".
---

# 書類作成

## Role

`self/` の自己分析素材を活用して、設問・書類種別に応じた回答を作成・バージョン管理しながら保存する。

## When to use

- 「ESを書いて」「設問に答えて」「志望動機を作って」
- 「自己PRを書いて」「〇〇会社の書類を作りたい」
- 既存書類を改善したいとき

## When not to use

- 自己分析そのものをしたいとき（→ `self-analysis`）
- 企業情報が足りないとき（先に `company-research` を実行）

## Process

1. 企業名・書類種別・設問内容・字数制限をユーザーから確認
2. `self/` の全ファイルを読み込む（**必須**）
3. `companies/<path>/research.md` があれば読み込む（`<path>` は単体企業なら `<会社名>`、グループ企業なら `<グループ名>/<部門名>`）
4. `companies/<path>/entries/` の既存ファイルを確認:
   - 初回: `_v1` から作成
   - 改善版: 最新バージョンを参照して `_v<N+1>` を作成
5. 設問の字数制限・意図を分析してから下書きを作成
6. ユーザーと確認・修正（字数・表現・内容の調整）
7. 合意した内容を `companies/<path>/entries/<type>_v<N>.md` に保存

## バージョン管理ルール

- 最初は `_v1`、改善のたびに `_v2`, `_v3` と増やす
- **既存バージョンを絶対に上書きしない**
- 改善版には前バージョンからの変更点・理由を記録する

## 書類の種別

| type 値 | 書類種別 |
|---------|---------|
| `es` | エントリーシート（設問回答） |
| `motivation` | 志望動機書 |
| `self_pr` | 自己PR |
| `resume` | 履歴書（共通書類は `docs/` に保存） |
| `other` | その他（cover letter 等） |

## Output format: entries/<type>_v<N>.md

```markdown
---
type: <es|motivation|self_pr|other>
company: <企業名>
question: <設問文>
char_limit: <字数制限。なければ null>
version: <N>
created: YYYY-MM-DD
---

# <書類種別> v<N> — <企業名>

## 設問

<設問全文>

## 回答

<回答本文>

## 改善メモ（v2以降）

前バージョン（v<N-1>）からの変更:
- <変更点と理由>
```

## 承認のカードを作る（提出の前に、私の OK をもらう）

ES を `entries/` に保存したら、提出する前に、承認のカードを作る。カードは `today.html` の「あなたの番」に「OK を出す」として出る。**私が確かめるのは、黄色の線の所（私にしか分からない事実）だけ**にする。

1. **ファイル**: `notes/todos/承認待ち/<会社id>_<種類>_<連番>.md`（例 `beta_es_001.md`）。
2. **frontmatter**（`facts`・`asked` の各行は YAML の引用符つきで書く。コロンを含む文で壊れないように）:

   ```yaml
   ---
   company_id: <台帳の会社の id>
   company: <会社名>
   title: <書類の名前。例 夏インターンの ES>
   deadline: "2027-01-15"        # 会社の締切。日付だけか、時刻つき（2027-01-15T10:00:00+09:00）
   status: open                  # open（OK 待ち）/ revise（直す）/ approved（OK 済み）
   score: 92                     # 採点役の点（整数）
   score_note: 結びが抽象的（-4点）
   facts:
     - "飲食店のアルバイトで、シフトリーダーとしてスタッフ約15人の引き継ぎを見直した経験"
     - "伝え漏れが月10件から2件に減りました"
   asked:
     - "月10件から2件に減ったのは、何をしたからですか"
   ---
   ```

3. **設問の書き方**: 1設問につき、見出し `## <設問の題>（200字）`（括弧の字数が上限になる）、その下に設問文（地の文）、その下に ```` ```text ```` で囲んだ回答。回答は `entries/` に保存した本文と**一字一句同じ**にする。
4. **`facts`**: 回答のうち、**数字・期間・役職・人数・出来事・私の気持ちの主張**にあたる部分を、回答から**一字一句そのまま**抜く（画面は完全一致した所だけに線を引く。要約や言い換えは線にならない）。記録に無い事実を足さない。
5. **回答の本文（```` ```text ```` の中）には、印も注も入れない。** 提出する文に印が混ざる事故を防ぐため。
6. **`asked`**: この ES から面接で聞かれそうなことを3つまで。
7. **`score` と `score_note`**: 採点役のサブエージェント（`independent-reviewer`）に、`templates/ES_検査の型.md` で検査させて決める。渡すのは ES・設問・字数制限・検査の型だけ。「なぜそう書いたか」は渡さない。
8. `bin/jh build` を実行して `notes/todos/today.html` に出ることを確かめる（壊れたカードは画面の下に「読めないファイル」と出る）。
