---
name: job-tracker
description: Use when recording applications, selection stages, deadlines, results, interview dates, submissions, internship outcomes, and next actions. Thin wrapper around the bin/jh CLI — all writes go to data/ and the views (tracker.md, today.html, priorities.html, digest.md, jobhunt.ics) regenerate automatically. Trigger on "応募した", "落ちた", "通過した", "選考が進んだ", "締切", "面接日程", "結果を記録", "応募状況".
---

# 応募管理（jh の薄いラッパー）

## Role

応募状況・選考イベント・締切・結果を `bin/jh` で正本 `data/` に記録する。`tracker.md` は `jh build` の自動生成ビューであり、**このスキルを含め誰も手編集しない**。

## Core Model

- 会社の正本は `data/companies/<id>.yaml`（id=会社短名。日本語可、`/`・`:`不可）。部門・職種・応募種別の違いは `stage`・`note`・`flags`・イベントで表現する。
- 履歴は `data/events/<YYYY-MM>.jsonl`（追記専用）。`jh deadline / submit / result` は対応するイベントを自動で残す。
- 標準ステージ（`stage` の値に使う自由文字列。推奨）: 情報収集、応募準備、ES作成中、ES提出済み、Webテスト/適性検査、書類選考中、GD/グループワーク、ケース/筆記、一次面接、二次面接、最終面接、インターン参加、早期選考案内、内定、不合格、辞退。

## 操作対応表（旧: tracker.md手編集 → 新: jhコマンド）

| 出来事 | コマンド |
|---|---|
| 新候補の登録 | `bin/jh company add <id> --name "<正式名>" --cluster <1..10> --tier <区分> [--lane --axes w,f,m,e,r --win-path --concerns]` |
| ステージが進んだ | `bin/jh set <id> stage=一次面接 next_action="7/20 面接準備"`（文脈を残すなら＋`bin/jh event <id> stage_change --payload to=一次面接 --note "..."`） |
| 締切・面接日・試験日 | `bin/jh deadline <id> 2026-07-25T10:00:00+09:00 --label "論述+人事面接" --kind interview`（kind: es/test/interview/event/decision/other） |
| ES提出 | `bin/jh submit <id> --type ES --question "志望動機400字" --file companies/<path>/entries/es_v2.md --chars 398` |
| 合否 | `bin/jh result <id> 通過 --stage 二次面接` ／ `bin/jh result <id> 不合格` |
| 辞退・完了 | `bin/jh result <id> 辞退` ＋ `bin/jh set <id> lane=done` |
| メモ・面接後の要点 | `bin/jh event <id> note --note "一次面接: 逆質問でAI案件の配属を確認"` |
| タスク | `bin/jh task add --id <id> --title "<件名>" [--company --due --apply-decision --link]` ／ `bin/jh task done <id>` ／ `bin/jh task set <id> k=v` |
| 状況確認（読み取り） | `bin/jh sql "SELECT id,stage,lane,next_action FROM companies WHERE lane IN ('active','now')"` |

## Update Rules

- 日付は絶対日付（`YYYY-MM-DD`、時刻ありは `YYYY-MM-DDTHH:MM:SS+09:00`）。相対表現は現在日付を基準に変換してから記録する。
- 未確定・候補段階の日程も記録する。`jh set <id> note=...` か `jh event <id> note` で「候補」「本人共有」「推測」を区別して残す。
- 日程を受け取ったら近接締切と衝突照合する:
  ```bash
  bin/jh sql "SELECT company,date,label FROM deadlines WHERE date >= '2026-07-20' AND date <= '2026-08-05' ORDER BY date"
  ```
  衝突・近接締切・予約変更可否・代替タームを評価し、複数タームから選ぶ場合は志望度・早期選考接続・変更可否を踏まえて推奨順位を出す。
- 既存イベントは削除しない。訂正は新イベントで `bin/jh event <id> note --note "訂正: ..."`。
- 不明な情報は空欄にせず、`concerns` や `note` に「要確認」と書く。
- 散文の文脈（面接の内容・所感・聞かれた質問）は従来どおり `companies/<path>/interviews/log.md`・`questions.md` に書き、要点だけ `jh event` に残す。
- 生成ビュー（tracker.md / today.html / priorities.html / digest.md / jobhunt.ics）と `data/` 配下のファイルは直接編集しない。

## Process

1. 対象会社を確認する: `bin/jh sql "SELECT id,stage,lane FROM companies WHERE id LIKE '%<社名>%' OR name LIKE '%<社名>%'"`。無ければ `jh company add`。
2. 操作を分類し（新規登録／ステージ更新／結果記録／締切追加／タスク／確認のみ）、対応表のコマンドを実行する。書き込み成功時にビューは自動再生成される。
3. 日程が含まれる場合は衝突照合し、結果と推奨順位を報告する。
4. 大きな更新の後は `bin/jh audit` で警告（期限切れ・参照切れ等）を確認する。

