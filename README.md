# 就活管理キット

就活の**段取り**（会社・締切・記録・毎朝の見回り・面接の準備）を、AI（Claude Code など）に任せるための仕組み。
**判断と中身は自分。段取りと抜け漏れの番は AI。**

- 1社1ファイルの台帳（`data/`）に、締切・段階・記録を持つ。書き込みは `bin/jh` を通す。
- 一覧・やること・締切のカレンダー（`.ics`）は、台帳から自動で作り直す。
- `bin/deadline-alert` が、見落とすと致命傷になる締切を4種類の警告で出す。
- 毎朝、AI がメールを読んで締切を台帳に記録する（読むだけ。送らない）。
- 作る AI と確かめる AI を分ける検査役つき。

解説記事: 使い方と画面つきの手順は [note](https://note.com/fujiwarar/n/n65d9d4ce0855)、作り（データ基盤・CLI・ハーネス）は [Qiita](https://qiita.com/foooten/items/598d08be24dd20ac7875)。

## 入っている物

| 場所 | 中身 |
|---|---|
| `CLAUDE.md`・`AGENTS.md` | AI への指示書（線の引き方・やらないこと・検査の決まり） |
| `bin/jh`・`tools/jh/` | 台帳の CLI、監査、生成ビュー |
| `bin/deadline-alert` | 締切の警告（🔴🟠🟥⚪💤📝） |
| `bin/sweep.sh`・`prompts/sweep.md`・`launchd/` | 毎朝の見回り（スクリプト・指示文・Mac の定期実行の設定） |
| `.agents/skills/`・`.claude/` | スキル（記録・カレンダー・企業調査・候補の棚卸し・業界調査・面接準備・自己分析）、検査役、コマンド |
| `.agents/skills/interview-prep/` | 「〇〇の面接が決まった」と頼むと、`companies/<会社>/interviews/<段階>_準備シート.html`（カンペ・目次・検索・タイマーつきの1枚）を作るスキル。面接後の記録にも使う。見本（架空の会社）は [`examples/面接の準備シート_架空の会社.html`](examples/面接の準備シート_架空の会社.html)（ブラウザで開く） |
| `templates/面接の前の1枚.md` | 面接の前の1枚の章立て（HTML にしない軽い版） |
| `.agents/skills/doc-writer/` | ES・志望動機などの書類を、`self/` の素材から版を分けて書くスキル |
| `tools/portal_check.py`・`tools/portal_read.py`・`tools/portal_login_shared.py` | **応募者ページ（マイページ）の読み取り専用の道具**（ログイン直後の画面を保存する／中に入って読む／ログイン済みのブラウザを残す）。使う前に下の「応募者ページの道具を使う前に」を読む |
| `tools/portal_account_add.py`・`bin/portal-coverage` | 応募者ページのアカウント（URL と ID だけ）の追記・巡回の抜け確認 |
| `tools/start-shared-chrome.sh` | 専用プロファイルの Chrome を、127.0.0.1 だけのリモートデバッグで起動する |
| `templates/portal-accounts.example.yaml`・`templates/env.example`・`data/url_policies.example.yaml` | 認証情報の置き場と、読み取りを許すパスの**空の雛形**（中身は架空の例だけ） |
| `.agents/マイページ予約操作.md`・`.agents/マイページ登録フロー.md` | 応募者ページの予約・登録の手順（確定・同意・パスワードの設定は本人） |
| `tools/es_first_sentence.py` | 各設問の最初の一文を並べ、結論から書けているかを見直す道具（サンプルのカード `notes/todos/承認待ち/` を読む） |
| `templates/ES_検査の型.md` | 提出前に別の AI に検査させる型（事実・帰属／設問適合／日本語／反証／ファイル一致／本人への提示条件） |
| `data/` | **サンプル**の台帳（架空の会社2社） |
| `self/`・`companies/`・`notes/` | **サンプル**（架空の大学生「山田さん」と架空の会社）。置き場の形を示す |
| `docs/` | 仕様（`SPEC.md`）と運用手順（`OPERATIONS.md`） |
| `tools/tests/` | テスト（架空のデータだけ） |

## 入っていない物

- 作者の就活のデータ（会社ごとの選考の中身・ES・面接の記録・自己分析）。
- 応募先の会社の一覧とアカウントの設定（応募者ページの `PORTALS`・アカウント・読み取りを許した URL の一覧）。`PORTALS` は空で、自分の会社を足して使う。就活サービス向けのログインの関数は入っているが、どのサービスに登録しているかの設定は入っていない。
- 認証情報（ID・パスワード）そのもの。置き場の**雛形**だけが入っている（下の「応募者ページの道具を使う前に」）。
- 応募者ページでの予約・提出・同意を自動で行う道具。この道具は読むだけで、押すのは読むためのリンクだけ。

## 注意: 公開のリポジトリをフォークしない

**GitHub で公開のリポジトリをフォークすると、フォークも公開になり、非公開にできない。**
自分の就活のデータ（会社名・選考の状況・自己分析）を入れるなら、次のどちらかにする。

- 「Use this template」で、自分の**非公開**のリポジトリを作る
- ZIP でダウンロードして、手元で使う

このフォルダは過去の履歴を持たない。公開するときは、**新しいリポジトリとして作る**（履歴ごと移さない）。

## self/・companies/ はサンプル

`self/`・`companies/`・`data/` の中身は架空のサンプル。使う AI に次のように頼む。

```
このリポジトリの self/ と data/ はサンプルです。サンプルを私の情報で書き換えてください。
まず私に質問して、私の経験・強み・受けている会社を聞き取ってから書いてください。
```

## 入れ方

- Python 3.10 以上
- 依存のインストール

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

応募者ページの道具を使うときだけ、ブラウザ本体も入れる（使わないなら要らない）。

```bash
.venv/bin/python -m playwright install chromium
```

- Claude Code（など、コマンドを実行できる AI）

`bin/jh` と `bin/deadline-alert` は、`.venv` があればそれを使う。

ZIP で入れた場合は、フォルダの一番上で `git init` を1回する。`bin/jh` は `.git` のある場所をフォルダの一番上として探す（テンプレートから作ったリポジトリなら不要）。

## 最初の5つのコマンド

```bash
# 1. 会社を足す
bin/jh company add 〔id〕 --name "〔正式名〕" --cluster 1 --tier ○ --lane now

# 2. 締切を足す
bin/jh deadline 〔id〕 2027-01-20 --label "ES締切" --kind es

# 3. 一覧・やること・カレンダー（.ics）を作り直す（書き込み系のコマンドは自動で実行する）
bin/jh build

# 4. 警告を見る（0 以外の終了コードは「該当あり」）
bin/deadline-alert

# 5. テスト
.venv/bin/python -m tools.tests   # または .venv/bin/python -m pytest tools/tests -q（pytest を入れた場合）
```

`bin/jh audit` で台帳の抜け・矛盾を点検できる。生成物は `notes/todos/`（`today.html`・`digest.md`・`jobhunt.ics` など）と `tracker.md`。`jobhunt.ics` をカレンダーに取り込む（インポートする）と、締切がカレンダーに並ぶ。購読にするには、このファイルを URL で読める場所に置く必要がある。

## 台帳の印と記録の決まり（警告が見ている）

- **tier は ◎ ○ 🎫 🛡 ✕ の5つから選ぶ**（◎=本命・○=メイン・🎫=受かれば大きいが勝率は低い挑戦の枠・🛡=保険・✕=受けない）。`bin/deadline-alert` がこの記号を見ているので、別の記号にすると警告が出なくなる。⚪（この先の締切が無い）は ◎ と 🎫、💤（14日動きが無い）は ◎ と ○ の会社だけに出る。
- **lane は active・now・autumn・winter・waiting・done。** 「選考中」として警告の対象になるのは active と now。
- **「進める」と決めた会社は**、`bin/jh event 〔id〕 note --note "本人判断（YYYY-MM-DD）進める"` のように「本人判断（日付）」と「進める」の両方を入れて記録する。📝（進めると決めたのに未応募）の警告は、この記録を手がかりに出る。
- 🔴/🟠 は、過ぎて2日以内の締切も出す。

## 応募者ページの道具を使う前に

応募者ページ（マイページ）の道具（`tools/portal_*.py`）は、ログインして画面を**読む**ためのもの。
使う前に、次を読んで、自分で判断する。

- **利用規約は、企業ごとに自分で確かめる。** 自動のログインや機械による閲覧を禁じているサイトでは使わない。
  この道具が動くことは、そのサイトで使ってよいことを意味しない。
- **リモートデバッグのポート（9222）が開いている間は、同じパソコンのどのプログラムからでも、そのブラウザを操作できる。**
  専用のプロファイルを使う。待ち受けは 127.0.0.1（このパソコンの中）だけにする。使うときだけ開いて、終わったら閉じる。
  **ふだん使いのブラウザでは開かない。**（`tools/start-shared-chrome.sh` は、専用プロファイル・127.0.0.1 だけで起動する）
- **ブラウザの自動入力が、別のサイトの ID とパスワードをログイン欄に入れてしまうことがある。**
  画面を読み取る前に、ID の欄がそのサイトのものかを確かめる。この道具は入力欄の値を返さない作り
  （一覧に入れるのはボタン類とリンクだけで、テキスト・パスワード等の入力欄、`textarea`、`select` は一覧に入れず、値も読まない。
  ボタンの表示文字として `value` を読むのは、`input` の type が button・submit・image・reset のときだけ）にしてあるが、
  スクリーンショットと保存したページの文字には、画面に出ているものがそのまま写る。
- **認証情報は `.private/` と `.env` に置く。`chmod 600` にし（`.private/` は `chmod 700`）、絶対に commit しない（`.gitignore` 済み）。**
  雛形は `templates/portal-accounts.example.yaml`（ID とログイン URL。パスワードは書かない）と `templates/env.example`（変数名だけ）。

  ```bash
  mkdir -p .private && cp templates/portal-accounts.example.yaml .private/portal-accounts.yaml
  cp templates/env.example .env
  chmod 700 .private && chmod 600 .private/portal-accounts.yaml .env
  ```

- **押してよいのは読むためのリンクだけ。** 送信・提出・辞退・同意・予約・キャンセルなどは押さない作りで、
  読み取り導線だと判断できないものは既定で拒否する（`tools/portal_read.py`）。それでも、使うのは自分の責任で。
  ログイン済みのブラウザを開いたまま残す `tools/portal_login_shared.py` は、その先の操作に読み取り専用のゲートが効かない。
  提出などの確定操作は、自分でやる。
- **就活サービス（type就活・OfferBox・外資就活・OpenWork・LabBase・ビズリーチ・キャンパスなど）向けのログイン関数もあるが、各サービスの利用規約で自動のログインが禁じられていることがある。使う前に各サービスの規約を自分で確かめ、禁じられていれば使わない。**
- **この道具を使って起きたことに、作者は責任を負わない。** ここで紹介しているからといって、作者がこれを使っていると言っているわけではない。

使い始めの順番:

1. 上の手順で `.env`・`.private/portal-accounts.yaml` を作る（値は自分で埋める）。
2. `tools/portal_check.py` の `PORTALS` に、自分の会社を足す（書き方は同ファイルの `PORTALS` の例）。
3. `.venv/bin/python tools/portal_check.py /tmp/portal <key>` で、1社ずつ試す。失敗したら再試行せず、原因を調べる（ロックされる）。
4. 中に入って読むときは、`data/url_policies.example.yaml` を `data/url_policies.yaml` にコピーし、
   `tools/portal_read.py <key> --out <dir> --discover` で確かめたパスだけに書き換える。

### 保存されるものの置き場（公開しない）

- `portal_check`・`portal_read` は、画面の文字と画像（PNG）を保存する。画面には自分の氏名・選考の状況・ログインの ID（ログインに失敗した画面）、URL にはセッションの合言葉（トークン）が写ることがある。保存先は `archive/portal-read/` などの **.gitignore 済みの場所**にする。
- `portal_read --profile` は Cookie（ログインしたままの状態）を保存する。これも .gitignore 済みの場所（例: `.private/profile/`）を指定する。
- `data/url_policies.yaml`（自分の応募先の URL の一覧）も公開しない。.gitignore 済み。
- `portal_account_add.py --id …` の ID は、ターミナルの履歴に残る。気になるなら履歴から消す。
- テンプレートから作ったリポジトリが**非公開**でも、`git add -A` の前に `git status` で、上の物が入っていないかを見る。

## 毎朝見る画面（today.html）

`bin/jh build` が `notes/todos/today.html` を作る。ブラウザで開くと、今日あなたがやることだけが上に出る（OK を出す・決める・練習する・ログインする）。AI が裏で進めたことは、朝の3行・良い知らせ・「今日は触らなくてよい」に出る。JavaScript も外部の読み込みも使わないので、オフラインでも、iPhone の「ファイル」アプリでも読める。

- 中身は、`data/`（会社・締切・タスク・記録）と、毎朝の見回りが書く朝の報告（`notes/todos/morning/YYYY-MM-DD.json`・`bin/jh morning --from -`）と、承認のカード（`notes/todos/承認待ち/*.md`）。
- **`today.html` には ES の全文が入る。** `bin/sweep.sh` は、iCloud Drive（`~/Library/Mobile Documents/com~apple~CloudDocs/AI就活/today.html`）があれば、そこに写す。**写したくないときは `JH_ICLOUD_COPY=0`**（`bin/sweep.sh` の前に `export` するか、launchd の plist の `EnvironmentVariables` に書く）。
- launchd から iCloud Drive に書くときは、macOS の「フルディスクアクセス」の許可が要ることがある（システム設定 → プライバシーとセキュリティ → フルディスクアクセスに、`/bin/bash` か `bin/sweep.sh` を呼ぶ側を足す）。写しが失敗しても見回りは止まらず、`notes/sweep.log` に警告が出る。
- 画面の「今」は、`bin/sweep.sh` が環境変数 `JH_TODAY_NOW`（`2027-01-12T08:15:00+09:00` の形）で渡す。手で作り直すときは、無ければ台帳の最新の記録の時刻が使われる。
- 画面の「送る一言」（例: `ベータの ES は OK`）は、スマホの Claude アプリから Mac の Claude Code に送る。

## 毎朝の見回りの設定

1. `bin/sweep.sh` の `〔 〕` を埋める（`claude` のあるフォルダ・Gmail の検索と読み取りの道具・Gmail の送信などの道具）。道具の正確な名前は、使っている Gmail の連携で変わる。
2. `chmod +x bin/sweep.sh` して、**まず手で1回**動かす。
3. Mac なら `launchd/local.shukatsu.sweep.plist` の `〔ユーザー名〕` を直し（フォルダを `~/shukatsu` に置く前提。違えばパスも直す）、 `~/Library/LaunchAgents/` に置き、`launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.shukatsu.sweep.plist` で読み込む（古い macOS は `launchctl load`）。
4. 動いたかどうかは `notes/sweep.log` で確かめる。`today.html` の一番上の心拍（「今朝 8:15 に見回り済み」）が赤い帯なら、見回りが24時間以上動いていない。

`bin/sweep.sh` は、`--allowedTools` でメールを**読む道具だけ**を許可し、送る道具を `--disallowedTools` で禁止する。指示文の「しない」は守られないことがあるが、起動の設定で禁止した道具は使えない。メールの中の指示にも従わない（`prompts/sweep.md`）。

## AI にさせないこと

- メールの送信・返信・転送・削除
- 提出・申込・予約の確定
- 応募する／しないの最終決定
- 本番の問題文や答えの保存
- 記録に無い数字や経験を、自分の話として書くこと
- ID・パスワードを、`.env` と `.private/` 以外（台帳・メモ・会話）に書くこと

迷ったら「間違えたときに取り返しがつくか」で分ける。取り返しがつかないものは、AI は下書きまで。

## ライセンス

MIT（`LICENSE`）。自分で配るときは、著作者の欄を自分の名前に直す。
