"""today.html の CSS（mock/dashboard_mock.html の CSS＋実装で足した所）。外部の読み込みは無い。"""

CSS = r'''
:root{
  --bg:#ffffff; --ink:#1d2230; --sub:#6b7280; --line:#e6e8ee; --soft:#f4f5f8;
  --ai:#2B4BFF; --ai-soft:#eaeeff; --you:#FFD93B; --you-soft:#fff7cc; --you-ink:#7a5b00;
  --good:#12a150; --good-soft:#e7f7ee; --hot:#e5484d; --hot-soft:#fdecec; --warm:#f08c00; --cool:#7c5cff;
  --navy:#141a2e; --card:#ffffff; --shadow:0 1px 2px rgba(20,26,46,.06),0 4px 14px rgba(20,26,46,.05);
}
@media (prefers-color-scheme: dark){:root{
  --bg:#111318; --ink:#eef0f5; --sub:#9aa1b2; --line:#262a35; --soft:#1a1d25; --card:#171a21;
  --ai-soft:#1c2350; --you-soft:#3a3210; --you-ink:#ffe27a; --good-soft:#123222; --hot-soft:#3a1618;
  --navy:#e9ecf5; --shadow:none;
}}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,"Hiragino Sans","Hiragino Kaku Gothic ProN",sans-serif;-webkit-font-smoothing:antialiased;font-feature-settings:"palt"}
.wrap{max-width:1180px;margin:0 auto;padding:14px 16px 48px}
.grid{display:grid;grid-template-columns:1fr;gap:18px}
.grid>*{min-width:0}
@media (min-width:900px){.grid{grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:28px}.wrap{padding:22px 28px 60px}}

/* 0 心拍 */
.pulse{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center;font-size:12.5px;color:var(--sub);padding:6px 0 10px;border-bottom:1px solid var(--line)}
.dot{width:8px;height:8px;border-radius:50%;background:var(--good);display:inline-block;margin-right:6px;box-shadow:0 0 0 3px var(--good-soft)}
.pulse .warn{color:var(--warm);font-weight:600}

/* 題（Things の Today を写す） */
.title{display:flex;align-items:baseline;gap:10px;margin:14px 0 2px}
.title h1{font-size:30px;font-weight:800;letter-spacing:-.01em}
.star{font-size:24px}
.date{color:var(--sub);font-size:14px}

/* Linear の件数の札 */
.pills{display:flex;gap:8px;margin:10px 0 4px;flex-wrap:wrap}
.pill{border:1px solid var(--line);border-radius:999px;padding:4px 12px;font-size:13px;font-weight:600;color:var(--sub);background:var(--card)}
.pill b{margin-left:6px;font-variant-numeric:tabular-nums}
.pill.you{background:var(--you);border-color:var(--you);color:#3b2d00}
.pill.ai b{color:var(--ai)}

/* 良い知らせ */
.good{background:var(--good-soft);border-radius:14px;padding:14px 16px;margin:12px 0;display:flex;gap:12px;align-items:center}
.good .em{font-size:26px}
.good b{display:block;font-size:16px}
.good span{font-size:13px;color:var(--sub)}

/* 朝の3行（Things の灰色の箱を写す） */
.brief{background:var(--soft);border-radius:12px;padding:12px 14px;margin:10px 0 4px;font-size:14px}
.brief .who{font-size:12px;color:var(--ai);font-weight:700;margin-bottom:4px;display:flex;align-items:center;gap:6px}
.brief p{margin:2px 0}
.event{display:flex;gap:10px;font-size:13.5px;margin-top:8px;padding-top:8px;border-top:1px dashed var(--line)}
.event .t{color:var(--ai);font-weight:700;font-variant-numeric:tabular-nums;min-width:46px}

/* 見出し（Things の This Evening を写す） */
.sec{display:flex;align-items:center;gap:8px;margin:22px 0 8px;font-size:15px;font-weight:800}
.sec .n{font-size:12px;font-weight:700;color:var(--sub);background:var(--soft);border-radius:999px;padding:1px 8px}
.sec.you .n{background:var(--you);color:#3b2d00}
.sec small{font-weight:500;color:var(--sub);font-size:12px;margin-left:auto}

/* あなたの番のカード */
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;box-shadow:var(--shadow);margin-bottom:12px;overflow:hidden}
.card .head{padding:12px 14px 10px;border-left:5px solid var(--you)}
.verb{display:inline-block;font-size:11.5px;font-weight:800;border-radius:6px;padding:1px 7px;background:var(--you);color:#3b2d00;margin-right:6px}
.card h3{font-size:16.5px;line-height:1.4;margin:4px 0 2px}
.card .meta{font-size:12.5px;color:var(--sub);display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center}
.chip{display:inline-block;font-size:11.5px;font-weight:700;border-radius:6px;padding:1px 7px}
.chip.today{background:var(--hot-soft);color:var(--hot)}
.chip.tmr{background:#fff1e0;color:var(--warm)}
.chip.later{background:#f0ecff;color:var(--cool)}
@media (prefers-color-scheme: dark){.chip.tmr{background:#3a2a12}.chip.later{background:#2a2350}}
.score{font-weight:800;color:var(--ai)}
.body{padding:0 14px 12px}
details{border-top:1px solid var(--line)}
summary{list-style:none;cursor:pointer;padding:10px 14px;font-size:13.5px;font-weight:700;display:flex;align-items:center;gap:8px}
summary::-webkit-details-marker{display:none}
summary::after{content:"＋";margin-left:auto;color:var(--sub);font-weight:500}
details[open]>summary::after{content:"－"}
.q{font-size:12.5px;color:var(--sub);margin:2px 0 6px}
.answer{font-size:16px;line-height:1.95;padding:2px 14px 10px}
.fact{background:linear-gradient(transparent 62%,var(--you) 62%);border-radius:2px;position:relative}
.fact sup{font-size:10px;color:var(--you-ink);font-weight:800;margin-left:2px}
.bar{height:6px;background:var(--soft);border-radius:4px;margin:0 14px 4px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--ai)}
.count{font-size:12px;color:var(--sub);padding:0 14px 10px;display:flex;justify-content:space-between}
.note{font-size:13px;padding:8px 14px;background:var(--ai-soft);color:var(--ink);border-radius:10px;margin:0 14px 10px}
.note b{color:var(--ai)}
.ask{list-style:none;padding:0 14px 10px;font-size:14px}
.ask li{padding:6px 0;border-bottom:1px dashed var(--line)}
.ask li::before{content:"Q ";color:var(--ai);font-weight:800}

/* AI に言う一言 */
.say{margin:10px 14px 12px;border:1.5px dashed var(--ai);border-radius:10px;padding:8px 10px;font-size:13px}
.say .l{font-size:11px;color:var(--ai);font-weight:800;margin-bottom:4px}
.say code{display:block;font:600 14.5px/1.5 -apple-system,"Hiragino Sans",sans-serif;background:var(--ai-soft);border-radius:6px;padding:6px 8px;margin:4px 0;user-select:all;-webkit-user-select:all}
.say .alt{color:var(--sub);font-size:12px}

.choice{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 14px 4px}
.choice div{border:1px solid var(--line);border-radius:10px;padding:8px 10px;font-size:13px}
.choice div b{display:block;font-size:12px;color:var(--sub)}
.rec{font-size:13px;margin:6px 14px 0;padding:8px 10px;background:var(--soft);border-radius:10px}
.rec b{color:var(--ai)}

/* 触らなくてよい（Linear の行を写す） */
.rows{border:1px solid var(--line);border-radius:12px;overflow:hidden;background:var(--card)}
.row{display:flex;gap:10px;align-items:flex-start;padding:10px 12px;border-bottom:1px solid var(--line);font-size:13.5px}
.row:last-child{border-bottom:none}
.av{width:26px;height:26px;border-radius:50%;flex:none;display:grid;place-items:center;font-size:13px;font-weight:800}
.av.ai{background:var(--ai);color:#fff}.av.co{background:var(--soft);color:var(--sub)}
.row .t{flex:1;min-width:0}.row .t b{font-weight:700}.row .t span{display:block;color:var(--sub);font-size:12.5px}
.row .tm{color:var(--sub);font-size:12px;white-space:nowrap}

/* 14日の天気予報 */
.strip{display:grid;grid-template-columns:repeat(14,1fr);gap:3px;margin:4px 0 6px}
.day{border-radius:6px;padding:4px 0 5px;text-align:center;font-size:11px;background:var(--soft);color:var(--sub)}
.day b{display:block;font-size:13px;color:var(--ink)}
.day.h1{background:#dfe5ff}.day.h2{background:#b9c6ff}.day.h3{background:var(--ai);color:#dfe5ff}.day.h3 b{color:#fff}
@media (prefers-color-scheme: dark){.day.h1{background:#222b5a}.day.h2{background:#2c3a85}}
.day.we{opacity:.55}
.day .y{display:block;width:6px;height:6px;border-radius:50%;background:var(--you);margin:3px auto 0}
.legend{font-size:11.5px;color:var(--sub);display:flex;gap:12px;flex-wrap:wrap}
.legend i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:4px;vertical-align:-1px}

/* 処方つき警告 */
.rx{border:1px solid var(--line);border-radius:12px;padding:10px 12px;font-size:13.5px;background:var(--card);margin-bottom:8px}
.rx b{display:block}
.rx span{color:var(--sub);font-size:12.5px}
.rx .arrow{color:var(--ai);font-weight:700}

/* 会社ごとの今（Huntr の列を写す） */
.cols{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(150px,1fr);gap:10px;overflow-x:auto;padding-bottom:6px;scroll-snap-type:x mandatory}
.col{scroll-snap-align:start;background:var(--soft);border-radius:12px;padding:10px}
.col h4{font-size:11.5px;letter-spacing:.08em;color:var(--sub);text-align:center}
.col .c{font-size:11px;color:var(--sub);text-align:center;margin-bottom:6px}
.co{background:var(--card);border-radius:8px;padding:7px 9px;margin-top:6px;font-size:12.5px;border-left:3px solid var(--line)}
.co b{display:block;font-size:13px}
.co.you{border-left-color:var(--you)}.co.ai{border-left-color:var(--ai)}

/* 今週の AI（スクショ用） */
.share{background:var(--navy);color:#fff;border-radius:16px;padding:16px}
@media (prefers-color-scheme: dark){.share{background:#0b0d12;border:1px solid var(--line)}}
.share .k{font-size:12px;opacity:.7}
.share .big{font-size:26px;font-weight:800;line-height:1.3;margin:4px 0 10px}
.share .big em{font-style:normal;background:var(--you);color:#3b2d00;border-radius:6px;padding:0 6px}
.dots{display:grid;grid-template-columns:repeat(26,1fr);gap:3px;margin:6px 0 10px}
.dots i{aspect-ratio:1;border-radius:2px;background:#3a52ff}
.dots i.m{background:var(--you)}
.share .stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;font-size:12px}
.share .stats b{display:block;font-size:18px}
.share .foot{font-size:11px;opacity:.6;margin-top:10px}
.closed{font-size:13px;color:var(--sub)}

/* 実装で足した所 */
.pulse.bad{background:var(--hot-soft);color:var(--hot);border-bottom:none;border-radius:10px;padding:8px 12px;font-weight:700}
.chip.over{background:var(--hot);color:#fff}
.answer{white-space:pre-wrap;overflow-wrap:anywhere}
.bar.over i{background:var(--hot)}
.count .over{color:var(--hot);font-weight:700}
.ask.plain{list-style:none}.ask.plain li::before{content:""}.ask.plain li{border:none}
.more{border:none}
.more>summary{color:var(--sub);font-weight:600}
.rows>summary{padding:12px}
.card .head h3,.row .t,.co,.rx,.say code,.brief p{overflow-wrap:anywhere}
.share .big{overflow-wrap:anywhere}
.unreadable{font-size:12.5px;color:var(--hot);margin-top:24px}
.nothing{color:var(--sub);font-size:14px;padding:10px 2px}
.day .lbl{display:block}
.q{padding:0 14px}
'''
