# jh チートシート

`bin/jh` は 就活管理キットのCLI。正本 `data/`（会社YAML・tasks.yaml・追記イベント）への書き込みはすべてこのCLI経由で行い、書き込み成功時に全ビュー（`tracker.md`・`notes/todos/today.html`・`priorities.html`・`digest.md`・`coverage.md`・`jobhunt.ics`）が自動再生成される。**生成ビューと `data/` 配下のファイルは直接編集禁止**。契約は `docs/SPEC.md` §3。リポジトリ内どこからでも実行可（`python3 -m tools.jh` でも同じ）。

ユーザーが引数を添えた場合はその操作を実行し、引数がなければ以下を踏まえて何をしたいか確認する。

## 主要コマンド

| コマンド | 動作 |
|---|---|
| `jh company add <id> --name <正式名> --cluster <1..10> --tier <区分> [--lane --axes w,f,m,e,r --layer --stage --next-action --win-path --concerns --note]` | 会社YAML新規作成（スキーマ検証つき） |
| `jh set <id> <key=value ...>` | ドットパス更新（複数可） |
| `jh deadline <id> <date> --label "<名>" [--kind <種別>]` | 締切追記＋`deadline_set`イベント |
| `jh deadline-done <id> <日付接頭辞\|ラベル部分一致>` | 提出/完了済みの締切に`done`を付け、直近締切・ics・digest・R3から除外（例: `jh deadline-done アルファ アンケート`） |
| `jh deadline-status <id> <state> [--source --next-check --checked --reason --decided-by]` | 締切確認状態を設定（`confirmed\|unpublished\|access_required\|closed\|not_target`。checked省略時=今日）＋`deadline_status_set`イベント。R11監査対象 |
| `jh deadline-edit <id> <match> [--label --date --kind]` | 一致締切（日付接頭辞orラベル部分一致・複数可）の属性訂正＋`deadline_edit`イベント（個別Calendar ID等のラベル訂正経路） |
| `jh deadline-remove <id> <match>` | 一致締切を削除＋`deadline_removed`イベント（内部目安をtasksへ分離する際などに使用。payload.removedに旧値温存） |
| `jh event <id> <type> [--note --payload k=v --by]` | イベント追記。会社なしは id に `-`。type: note／stage_change／research_update 等 |
| `jh submit <id> --type ES --question "<設問>" --file <path> [--story E1,E2 --chars N]` | documents追記＋`es_submitted`イベント |
| `jh result <id> <結果> [--stage <ステージ>]` | 合否記録＋`result`イベント |
| `jh task add --id <id> --title "<件名>" [--company --kind --priority --due --due-label --summary --effort --link --apply-decision --locked]` | タスク追加 |
| `jh task done <id>` ／ `jh task set <id> k=v` | タスク完了／部分更新 |
| `jh build` | SQLite索引再構築＋全ビュー生成（書き込み系コマンドが自動実行。`--no-build`で抑止） |
| `jh audit [--strict]` | 監査R1〜R14（スキーマ・参照整合・期限切れ・秘匿スキャン・締切カバレッジ等） |
| `jh sql "<SELECT...>"` | 索引への読み取り専用クエリ。テーブル: companies / deadlines / tasks / events / documents |
| `jh doctor` | 環境・ロック・スキーマ版・孤児参照の自己診断 |

値の規約: tier `◎|○|🎫|🛡|✕`／lane `active|now|autumn|winter|waiting|done`／deadline kind `es|test|interview|event|decision|other`／deadline_status state `confirmed|unpublished|access_required|closed|not_target`（decided_by `本人|AI`）／task kind `question|active|done`／日付はJST絶対日付（`2026-12-23` または `2026-07-25T10:00:00+09:00`）。id は会社短名（日本語可、`/`・`:`不可）。個人情報（住所・電話・受験ID・パスワード・個別参加URL）は書かない。

## 使用例10

```bash
# 1) 新候補を登録（○・秋レーン）
bin/jh company add アルファ --name "アルファ株式会社" --cluster 2 --tier ○ --lane autumn --axes 4,3,5,3,3 --win-path "自分の実務経験をDX文脈で語れる" --concerns "激務傾向"

# 2) ES締切を登録
bin/jh deadline アルファ 2026-12-23 --label "ES締切" --kind es

# 3) 応募判断タスクを追加（today.html の「あなたの番」に「決める」として自動表示。dueは締切の3〜7日前）
bin/jh task add --id alpha-apply --title "アルファ 応募判断（ES締切12/23）" --company アルファ --kind question --apply-decision --due 2026-12-16 --link "../../companies/アルファ株式会社/research.md"

# 4) ステージと次アクションを更新
bin/jh set アルファ stage=一次面接 lane=active next_action="7/20までに面接prep"

# 5) ES提出を記録
bin/jh submit アルファ --type ES --question "志望動機400字" --file companies/アルファ株式会社/entries/es_v2.md --chars 398

# 6) 選考通過を記録
bin/jh result アルファ 通過 --stage 一次面接

# 7) 確定した面接日時を登録（時刻つき・icsに自動反映）
bin/jh deadline アルファ 2026-07-25T10:00:00+09:00 --label "論述+人事面接（本社）" --kind interview

# 8) 面接後の要点をイベントに残す（散文は interviews/log.md へ）
bin/jh event アルファ note --note "一次面接: AI案件の配属可能性を確認。深掘りは自分の経験の要件定義"

# 9) 直近3週間の締切を確認（読み取り）
bin/jh sql "SELECT company,date,label,kind FROM deadlines WHERE date >= '2026-07-13' AND date <= '2026-08-03' ORDER BY date"

# 10) タスクを完了にする
bin/jh task done alpha-apply
```

## トラブル時

- 検証エラー（exit 2）: メッセージのフィールド名を確認し、値の規約（上記）に合わせて再実行。
- 会社が見つからない: `bin/jh sql "SELECT id,name FROM companies WHERE id LIKE '%社名%' OR name LIKE '%社名%'"` で正しい id を確認（表記ゆれ注意）。
- 環境不調: `bin/jh doctor` → それでも不明なら `docs/OPERATIONS.md`。
