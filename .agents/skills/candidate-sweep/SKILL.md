---
name: candidate-sweep
description: Use when auditing the candidate company lists for gaps and bias, finding companies that should be applied to but are missing or under-researched, running staged sub-agent research (light model first, escalate on quality-gate failure), fixing deadlines/schedules, and reflecting everything into data/ via the jh CLI (views regenerate automatically) with owner-task vs AI-task separation. Supports full / quick(差分) / cluster / company modes. Trigger on "リスト精査", "抜け漏れ確認", "候補スイープ", "受けるべき会社を洗い出して", "リサーチ不足を埋めて", "締切スイープ", "/candidate-sweep".
---

# candidate-sweep — 候補ポートフォリオの監査・補完・反映を一気通貫で行う

一言でいうと: **「受けるべきなのに動けていない会社」をゼロにする**ためのスキル。リストの穴（見逃し・バイアス・条件違反・リサーチ不足・反映漏れ）を機械的に検出し、埋め、締切をスケジュールに変換し、`bin/jh` で正本 `data/` に一括反映する（ビューは自動再生成）。

## 設計思想

各フェーズの防御機構は末尾の「失敗モード表」に対応する。手順の丸暗記より、**不変条件（Invariants）と決定権限（Decision Rights）を守ること**を優先せよ。

前提: 正本は `data/companies/`。書き込みは `bin/jh` 経由のみ。`tracker.md`・`today.html`・`priorities.html`・`digest.md`・`jobhunt.ics` は `jh build` の自動生成ビューで、**誰も直接編集しない**。

## 不変条件（Invariants）— どのモードでも絶対に守る

1. **パイプライン先行則**: 新候補を探す前に、進行中選考と今後3週間の確定締切を列挙し（`jh sql`＋`jh audit`）、タスク・action-planへの反映漏れを先に潰す。新規探索で足元の締切を落とすのが最悪の失敗。
2. **条件フィルタ通過なしに候補を追加しない**: 東京・近郊が現実的／可処分時間（土日＋残業・リモート）が確保される業態／自分の除外方針に非該当／本気対策で勝率5%以上／受かれば市場価値・ラベル・長期年収が上がる。落ちたものは `jh set <id> tier=✕`（または lane=waiting）＋`concerns="<理由>"` で「検討済み除外/監視」として記録（黙って捨てない＝見逃しと区別する）。
3. **直接ファイル編集禁止・jh経由は可**: `data/` と生成ビュー（tracker.md / today.html / priorities.html / digest.md / jobhunt.ics）を直接ファイル編集してはならない。書き込みはすべて `bin/jh` コマンド経由（flock排他により**サブエージェントが並列に実行しても安全**）。散文（research.md等）は従来どおり担当ファイルを直接書いてよい。
4. **散文ファイルはEditの直前に該当箇所を読み直す**: research.md・action-plan.md 等は複数エージェント・本人が並行編集しうる。Edit失敗（not found）は形式が変わったサイン＝再読して合わせる。既存散文の全体書き換え（Write）は禁止。
5. **すべての日付は絶対日付**。締切不明は「未公表＋例年時期の推定＋確認先URL＋定期確認の次アクション」に落とす（`jh set <id> concerns=... next_action=...`）。
6. **一括作業の重複防止**: 全社移行・一括再分類・レコード分割のような一括作業は、同種の作業が並行して走っていないことを確認してから始める。◎の変更・レコード分割など本人の判断が要る操作は、判断の記録なしに実行しない。

## モード

| モード | 使いどき | 範囲 |
|---|---|---|
| `full` | 月1回目安、または戦略・評価軸が変わった直後 | 母集団すべて＋外部総当たり |
| `quick`（デフォルト） | 週次。日常の抜け漏れ確認 | 前回の未解決事項＋前回以降の新情報＋今後3週間の締切健全性 |
| `cluster <番号/名前>` | 特定領域を掘る（例: 金融IT だけ） | 該当クラスタのみ full 相当 |
| `company <社名…>` | ピンポイント | 指定企業のみ Phase 2以降 |

前回実行の記録は `notes/作業アーカイブ/` の作業ログにある。実行冒頭で読み、終了時に今回の結果を書く。

## 母集団の定義（fullで精査する4つ。1つでも省いたら精査と呼ばない）

1. `data/companies/*.yaml` の全件（`jh sql` で機械精査。旧 priorities/tracker はこれに統合済み）
2. `notes/career-strategy/` にある業界・職種の整理（あれば）
3. `companies/` 配下の全ディレクトリ（research.md の有無・充実度）
4. 外部市場: クラスタごとに主要プレイヤーをWeb検索で総当たり

---

## アルゴリズム

### Phase 0: コンテキストロードと足元の健全性

読む: 自分の評価軸と除外方針（`notes/decisions/` にあれば）／`self/profile.md`／`notes/decisions/DECISION_LOG.md`（辞退・除外の再追加防止）／`notes/todos/action-plan.md`（あれば）。

やる（パイプライン先行則）:

```bash
bin/jh audit                       # R3=期限切れ締切に未完タスク/stage未更新、R7=now/activeでnext_action空 などを検出
bin/jh sql "SELECT company,date,label,kind FROM deadlines WHERE date >= '<今日>' AND date <= '<今日+21日>' ORDER BY date"
bin/jh sql "SELECT id,stage,next_action FROM companies WHERE lane IN ('active','now')"
```

漏れ・期限切れ・状態不明（例:「提出したか不明」）があればこの場で `jh set`／`jh task add` で修正し、本人確認が要るものは👤タスク化。**軸ドリフト検知**: 本人の新しい価値観・制約（勤務地・時間・報酬観）が会話に出ていたら、候補作業の前に評価軸/profileへ日付つきで書き込み、全候補へ再適用する。

### Phase 1: 精査（機械的に。目視に頼らない）

**1-A. 内部突合** — `jh sql` とディレクトリを突き合わせる:

```bash
# research.md 未リンクの登録社（リサーチ痕跡なし）
bin/jh sql "SELECT id,tier FROM companies WHERE links_research IS NULL OR links_research=''"
# companies/ にディレクトリはあるが data/ に未登録の会社（表記ゆれは目視確認）
for d in companies/*/; do n=${d%/}; n=${n#companies/}; c=$(bin/jh sql "SELECT count(*) FROM companies WHERE id LIKE '%$n%' OR name LIKE '%$n%'" | tail -1); [ "$c" = 0 ] && echo "data未登録: $n"; done
# 完了(done)でも再挑戦価値がありうる高評価社が意思決定から消えていないか
bin/jh sql "SELECT id,tier,concerns FROM companies WHERE lane='done' AND tier IN ('◎','○')"
```

職種・業界の整理（母集団2）や評価軸に名指しされた会社が `data/companies/` に無ければ列挙する。

**1-B. バイアス検査** — tierの歪みをSQLで機械的に疑う:

```bash
# 市場価値最高(m=5)なのに下位区分 → 全件に「除外/宝くじ/降格の明文理由」があるか。なければ昇格候補として報告
bin/jh sql "SELECT id,tier,m,flags,concerns FROM companies WHERE m=5 AND tier NOT IN ('◎','○')"
# ◎の勝ち筋が「受かりやすさ」だけになっていないか（win_pathに価値と勝ち筋の両方があるか目視）
bin/jh sql "SELECT id,win_path FROM companies WHERE tier='◎'"
# 評価軸で名指しした企業のtier整合
bin/jh sql "SELECT id,tier,lane FROM companies WHERE id IN ('アルファ','ベータ')"
# 逆方向: 実現性最低(r=1)が◎/○に居座っていないか
bin/jh sql "SELECT id,tier,r FROM companies WHERE r<=1 AND tier IN ('◎','○')"
```

**1-C. 外部網羅**（full/clusterのみ）: クラスタごとに主要プレイヤーをWeb検索で列挙し、内部リストに無い会社を候補化 → **条件フィルタ**（不変条件2）を通過したものだけ先へ。

**1-D. 悪魔の代弁者パス**: 追加候補リストを確定する前に立場を反転し、各候補に「除外すべき理由」を1行ずつ書けるか試す。書けたら条件フィルタで再判定。

**1-E. リサーチ不足の特定**:

```bash
# ○以上なのに締切が1件も登録されていない会社
bin/jh sql "SELECT c.id,c.tier FROM companies c LEFT JOIN deadlines d ON d.company=c.id WHERE c.tier IN ('◎','○') AND d.company IS NULL"
```

加えて、research.md が無い/スタブ（60行未満目安）/締切「要確認」のまま/今動ける導線があるのに応募判断タスク（applyDecision）が無い会社を列挙:

```bash
bin/jh sql "SELECT c.id FROM companies c LEFT JOIN tasks t ON t.company=c.id AND t.applyDecision=1 WHERE c.tier IN ('◎','○') AND c.lane IN ('now','autumn') AND t.id IS NULL"
```

### Phase 2: 段階リサーチ（モデル階層とEV配分）

投資は期待値順。区分ごとに深さとモデルを変える:

| 対象 | 深さ | 初回モデル | エスカレーション |
|---|---|---|---|
| ◎・層1.5・締切14日以内・本人の軸で特に重要 | フル項目＋締切は裏取り必須 | **opus**（effort high相当） | メインループが直接補完 |
| ○（標準） | 標準6項目 | **sonnet**（effort xhigh相当） | → opus |
| 🎫 | 導線＋関門のみ（対策投資は別判断） | sonnet | 原則1回 |
| 🛡（量的バッチ） | 締切・導線・職種のみ | sonnet（大量バッチ時はhaiku可） | 原則1回で打ち切り |

- Claude Code: `Agent` ツール `subagent_type: "company-research"` に `model` を指定。1社=1エージェント、独立なら並列。Codex: 軽量モデルのサブエージェント。サブエージェント不可の環境では自分で同手順を実行。
- プロンプトは `references/subagent-prompt.md` のテンプレを使う（本人背景・必須項目・**jh登録コマンド**・直接ファイル編集禁止・報告形式を含む）。
- サブエージェントは research.md（散文）を書き、構造化事実は自ら `bin/jh` で登録してよい（flock排他で並列安全）。jh実行に失敗した場合はコマンド行を報告させ、呼び出し元が実行する。
- **成果物保全則**: サブエージェントが失敗/ストール報告でも成果（research.md・jh登録）が残っていることがある。再実行前に対象パスの存在と `jh sql` での登録有無を確認し、あれば上書きせず品質ゲートにかける。

### Phase 3: 検証（品質ゲートと裏取り）

**品質ゲート6点**（research.mdごとに判定）: ①締切=絶対日付 or 未公表＋推定＋確認先 ②導線URL/応募者ページ名 ③職種の正式名称と職務内容 ④勝ち筋が本人の経験（`self/experiences/`）と接続 ⑤区分見立て＋理由 ⑥公式/外部/未確認の区別つきソース。

- ①〜③のいずれか欠落＆Webに情報がありそう → モデル1段上げ再実行（前回の不足点を明記して再指示）。2回で埋まらなければ「未公表・定期確認」に確定。
- **締切裏取り則**: 今日から14日以内の締切は、緊急タスク化する前に公式ページ（WebFetch）か複数ソースで裏取りする。裏取り不能なら「要即確認」として断定しない。

### Phase 4: 反映（jhコマンド一覧。ビューはbuildが自動生成）

締切→判断期限（締切の3〜7日前、既存の重い予定と重ねない）を決め、候補ごとに以下を実行する:

| 反映内容 | コマンド／ファイル |
|---|---|
| 散文リサーチ | `companies/<path>/research.md`・`questions.md`（手書き・品質ゲート通過版） |
| 新候補の登録 | `bin/jh company add <id> --name "<正式名>" --cluster <N> --tier <○/🎫/🛡> --lane <now/autumn/winter/waiting> --win-path "<勝ち筋>" --concerns "<懸念>"` |
| 既存候補の昇降格・更新 | `bin/jh set <id> tier=○ lane=now next_action="..." concerns="..."`（◎への昇格は本人確認後） |
| 締切 | `bin/jh deadline <id> 2026-12-23 --label "ES締切" --kind es` |
| 応募判断タスク | `bin/jh task add --id <ascii短縮名>-apply --title "<社名> 応募判断（ES締切12/23）" --company <id> --kind question --apply-decision --due <判断期限> --link "../../companies/<path>/research.md"` |
| 除外・監視送り | `bin/jh set <id> tier=✕ concerns="<除外理由>"` または `lane=waiting`＋`bin/jh event <id> note --note "監視: <理由>"` |
| ビュー（tracker/today/priorities/digest/ics） | **何もしない**（書き込み系jhコマンドが自動で `jh build`。手編集禁止） |
| 実行計画 | `notes/todos/action-plan.md`（任意）へ締切の一覧・「今日やること」を手書き反映 |
| Google Calendar（MCP有効時） | 確定した面接・試験のみ個別登録（締切はics購読でカバー）。個人ID・個別URLは保存しない |
| 作業ログ | `notes/作業アーカイブ/YYYY-MM-DD_作業ログ.md`（実施内容・判断・次回） |

複数候補の日程は既存日程と衝突照合し（`jh sql` で該当期間のdeadlinesを取得）、推奨順位を出す。最後に `bin/jh audit` を実行し、warn/errorが増えていないか確認する。

### Phase 5: クロージング

1. **タスク切り分け** — 👤本人必須（アカウント登録・提出・受験・意思決定・個人情報入力・社員連絡）→ `jh task add`＋action-plan「本人が今日やること」に順番・完了条件・目安時間つきで記載。🤖AIで完結（ESドラフト・prep・論点集・リサーチ・古タスク整理・矛盾修正）→ **「後でやる」と書かずにこの場で実行**。
2. **指示外の改善** — 気づいた改善は可逆なら実行、不可逆・方針級なら提案として報告。
3. **作業ログ** — 当日の `notes/作業アーカイブ/` に記録（日付・モード・追加/昇降格/除外・未解決事項・次回への引き継ぎ）。書き忘れやすいので必須にする。

---

## 決定権限（Decision Rights）

| 単独で決めてよい | 本人に確認してから |
|---|---|
| ○・🛡の追加／リサーチ実行／ESドラフト等の準備物作成 | **◎（本気枠）の新規認定・剥奪** |
| 明確な条件違反（除外方針該当）の降格・監視送り | **評価軸そのものの変更** |
| 期限切れタスクの完了化・data/内矛盾の修正（jh経由） | 辞退の確定（本人の一言を得てから `jh result <id> 辞退`） |
| 判断期限（due）の設定・変更 | 宝くじ🎫への大きな対策投資（時間コストが高いもの） |

## 失敗モード表（このスキルが構造的に防ぐ失敗）

| 起きがちな失敗 | 防御機構 |
|---|---|
| ◎が「受かりやすさ」主導になり高価値企業が下位に沈む | Phase 1-B バイアス検査（m5×下位tierの全件正当化SQL） |
| 評価軸に書いた企業が意思決定から消える | Phase 1-A 機械的突合（SQL＋ディレクトリ照合） |
| 並列サブエージェントの共有ファイル編集が衝突 | 不変条件3（直接編集禁止・jhはflock排他で並列安全） |
| 外部更新でEdit失敗・stale編集 | 不変条件4 散文は直前再読（ビューはそもそも編集対象外） |
| エージェント失敗報告→実は成果物が書けており上書き危険 | Phase 2 成果物保全則 |
| 作業ログの書き忘れ | Phase 5 必須化 |

## 禁止事項

git commit（明示依頼なし）／個人ID・パスワード・個別参加URLの保存（`data/`含む）／`data/`・生成ビューの直接ファイル編集／既存散文ファイルの全体書き換え・削除／条件フィルタを通さない候補追加（数を増やすこと自体は目的ではない）。

**作業ツリー全体を動かす git 操作の禁止**: `git stash` / `git stash pop` / `git checkout -- .` / `git reset` を、サブエージェントも実行しない。複数のセッション・サブエージェントが未コミット変更を持つことがあり、作業ツリー全体の退避は**他者の成果を巻き込む**。変更の切り分けは `git diff -- <path>` で行うか、諦めて報告する。

**並列サブエージェント稼働中は `tools/jh/` 配下のCLI本体を編集しない**（編集途中のコードを別エージェントの `jh` 実行が読んでクラッシュする）。CLI修正は全エージェントの完了後に行う。

## Completion Report（契約）

1. 新規追加（区分・理由・締切）／2. 昇格・降格・除外（理由）／3. 確定締切一覧（日付順）／4. 👤本人タスク（期限・タスクid）／5. 🤖実行済み／6. 未解決事項（定期確認する項目）／7. 実行したjhコマンド要約＋`jh audit` 結果。
