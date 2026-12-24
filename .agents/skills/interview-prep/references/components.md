# 部品（これだけで組む）

中身のファイルは `<section class="ch" …>` の並び。枠（`assets/shell.html`）が目次・検索・タイマー・キー操作を足す。

## 章
```html
<section class="ch" id="c3" data-short="目次に出る短い名前">
<h2 class="cht"><span class="no">03</span>見出し<span class="lead">一行の要点</span></h2>
<div class="grid"> …カード… </div>   <!-- 2列にしたいときは class="grid g2" -->
</section>
```

## カード（目次の小見出しに出すなら id を付ける）
- `<div class="card" id="x">` ふつう ／ `card key` 太枠（大事）／ `card hot` 赤（言わない・落ちる所）／ `card good` 緑（強み・効いたこと）／ `card wide` 横いっぱい
- 見出しは `<h3>`、小見出しは `<h4>`
- 言う文の箱: `<div class="say">「<b>結論から申し上げます</b>…」</div>`
- 大きい一文: `<p class="big">…</p>` ／ 補足: `<p class="note">…</p>` ／ 出典: `<span class="src">…</span>`
- タグ: `<span class="tag v">一次</span>`（確かめた）／ `tag u`（要確認・体験記）／ `tag a`（AI が組んだ言い方）
- 表: `<table><tr><td class="k">見出し列</td><td>…</td></tr></table>`。広い表は `<div class="tw">` で包む
- 手順: `<div class="steps"><div class="step"><span class="n">1</span><b class="t">名前</b><p>説明</p></div>…</div>`
- 木: `<div class="tree">売上\n├ 客数\n└ 単価</div>`
- 開閉: `<details class="card" id="q01"><summary>Q01 …</summary>…</details>`（検索で当たると自動で開く）
- チェック: `<ul class="check"><li>…</li></ul>`

## 答えの書き方
**答えは文章で書かない。話す骨（キーワード3つ）にする。** 暗記するためではなく、見て思い出すため。
```html
<details class="card" id="q01"><summary>Q01 志望動機を教えてください</summary>
<p><span class="pill">骨</span>結論 ／ 理由1つ ／ 具体の数字</p>
<p><span class="pill">深掘り</span>「なぜ他社ではなく？」→ 2段目の骨</p>
</details>
```

## 練習
- `<details class="card" id="p1"><summary>練習1. …</summary>…</details>` → 「やった」のチェックが自動でつく（ブラウザの localStorage・接頭辞は `--prefix`）。id は `p` で始める
- 数: `<div class="card" id="p-count"><h3>やった数</h3><p class="big" id="donecount">0 / N 問</p></div>`

## お題ガチャ（お題を引く面接）
```html
<div class="card key wide" id="p-gacha">
  <h3>お題を引いて90秒</h3>
  <div class="gacha">
    <label>数字を選ぶ（1〜100）：<input id="gnum" type="number" min="1" max="100"></label>
    <button class="tbtn acc" id="gdraw">お題を引く</button>
    <button class="tbtn" id="grand">おまかせ</button>
    <span class="gword" id="gword">—</span>
  </div>
  <div class="glog" id="glog"></div>
</div>
```
単語は `--words <空白区切りのファイル>`。押すと右下のタイマーが90秒で始まる。キー `g` でも引ける。

## キー操作（枠に入っている）
0〜9 章へ ／ `[` `]` 前後の章 ／ `/` 検索 ／ Esc 検索を消す ／ `t` タイマー ／ `g` お題を引く

## タイマー
右下の ⏱ で開く。15分・30分・60分・90秒。面接の長さに合わせて押す。
