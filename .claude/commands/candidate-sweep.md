`.agents/skills/candidate-sweep/SKILL.md` を読み込み、その定義（不変条件・モード・アルゴリズム・決定権限）に完全に従って「候補スイープ」を実行してください。

- 引数でモード指定可: `full` / `quick`（デフォルト） / `cluster <名前>` / `company <社名…>`。引数なしなら quick。
- 母集団の正本は `data/companies/`。精査（突合・バイアス検査・締切健全性）は `bin/jh sql` と `bin/jh audit` で機械的に行う（SQL例文はSKILL.md参照）。
- サブエージェントは `Agent` ツール `subagent_type: "company-research"` で起動し、プロンプトは `.agents/skills/candidate-sweep/references/subagent-prompt.md` のテンプレを使う。標準は軽いモデル、◎・締切14日以内・重要な企業は最初から上位モデル。品質ゲート不合格なら上位モデルへエスカレーション。
- 書き込みはすべて `bin/jh` コマンド経由。**`data/` と生成ビュー（tracker.md / today.html / priorities.html / digest.md / jobhunt.ics）の直接ファイル編集は禁止**。散文（research.md・action-plan.md）は手書きでよい。
- 不変条件と決定権限（◎の認定・剥奪、評価軸の変更、辞退確定は本人確認）を必ず守る。
- 完了報告は SKILL.md の Completion Report 契約に従う（実行したjhコマンド要約と `jh audit` 結果を含む）。git commit はしない。
- **`git stash` / `git checkout -- .` / `git reset` を実行しない**（並行作業の未コミット変更を巻き込む）。切り分けは `git diff -- <パス>` で行う。並列サブエージェント稼働中は `tools/jh/` 配下のCLI本体を編集しない。
