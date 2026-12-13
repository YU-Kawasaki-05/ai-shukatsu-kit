"""Frozen HTML shell for the priorities.html view (SPEC §4).

Captured once from the legacy hand-authored priorities.html at implementation
time and tokenised (JH_* markers mark the regions the generator fills
from data/). The build NEVER reads the legacy output path, so there is
no feedback loop. Do not hand-edit; regenerate via the tokenizer if the
design language changes."""

SHELL = """<!doctype html>
JH_HEADER_COMMENT
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <title>志望度マップ / Candidate Priorities</title>
  <style>
    :root {
      color-scheme: light;
      --canvas: #f3f5f7;
      --surface: #ffffff;
      --surface-soft: #f8fafb;
      --ink: #18212f;
      --muted: #687386;
      --line: #dce1e7;
      --line-strong: #c7ced8;
      --accent: #075f57;
      --accent-soft: #e8f4f1;
      --gold: #b8860b;
      --gold-soft: #fdf6e3;
      --blue: #2f5f8a;
      --blue-soft: #eaf1f8;
      --urgent: #aa2e25;
      --urgent-soft: #fff0ee;
      --autumn: #b5651d;
      --autumn-soft: #fbf0e6;
      --winter: #3a6b8a;
      --winter-soft: #ebf2f7;
      --wait: #6b7280;
      --wait-soft: #f1f2f4;
      --active: #075f57;
      --dot-on: #075f57;
      --dot-w-on: #c2410c;
      --dot-off: #e2e6ea;
      --shadow: 0 8px 24px rgba(24, 33, 47, 0.07);
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0; min-width: 320px; background: var(--canvas); color: var(--ink);
      font-family: Inter, "Noto Sans JP", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: 15px; line-height: 1.55;
    }
    button, input, select { font: inherit; }
    button { color: inherit; cursor: pointer; }
    a { color: var(--accent); text-underline-offset: 3px; }
    [hidden] { display: none !important; }
    :focus-visible { outline: 3px solid color-mix(in srgb, #0d6efd 35%, transparent); outline-offset: 2px; }

    .app-header {
      position: sticky; top: 0; z-index: 20; border-bottom: 1px solid var(--line);
      background: rgba(255,255,255,0.96); backdrop-filter: blur(12px);
    }
    .header-inner, .page { width: min(1320px, calc(100% - 32px)); margin-inline: auto; }
    .header-inner { min-height: 66px; display: flex; align-items: center; justify-content: space-between; gap: 20px; }
    .brand { display: flex; align-items: center; gap: 11px; min-width: 0; }
    .brand-mark { width: 34px; height: 34px; display: grid; place-items: center; flex: 0 0 auto; border-radius: 8px; background: var(--ink); color: #fff; font-size: 18px; }
    .brand h1 { margin: 0; font-size: 17px; line-height: 1.2; }
    .brand p { margin: 2px 0 0; color: var(--muted); font-size: 12px; }
    .header-actions { display: flex; align-items: center; gap: 8px; }
    .search { position: relative; width: min(280px, 40vw); }
    .search input { width: 100%; height: 40px; padding: 0 12px; border: 1px solid var(--line-strong); border-radius: 8px; background: var(--surface-soft); }
    .ghost-btn { height: 40px; padding: 0 14px; border: 1px solid var(--line-strong); border-radius: 8px; background: var(--surface); white-space: nowrap; }
    .ghost-btn:hover { background: var(--surface-soft); }

    .page { padding: 22px 0 64px; }

    .intro { border: 1px solid var(--line); border-radius: 10px; background: var(--surface); box-shadow: var(--shadow); padding: 18px 20px; }
    .intro .eyebrow { margin: 0 0 6px; color: var(--accent); font-size: 12px; font-weight: 800; letter-spacing: .04em; text-transform: uppercase; }
    .intro h2 { margin: 0 0 8px; font-size: clamp(19px, 2.1vw, 25px); }
    .intro p { margin: 0; color: var(--muted); max-width: 68ch; }
    .draft-flag { display: inline-block; margin-top: 10px; padding: 4px 10px; border-radius: 999px; background: var(--gold-soft); color: var(--gold); font-size: 12px; font-weight: 700; }

    .metrics { display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin-top: 14px; }
    .metric { border: 1px solid var(--line); border-radius: 10px; background: var(--surface); padding: 13px 15px; }
    .metric b { display: block; font-size: 24px; font-weight: 800; line-height: 1; }
    .metric span { display: block; margin-top: 6px; color: var(--muted); font-size: 12px; }
    .metric.gold b { color: var(--gold); }
    .metric.blue b { color: var(--blue); }
    .metric.now b { color: var(--urgent); }

    details.legend { margin-top: 14px; border: 1px solid var(--line); border-radius: 10px; background: var(--surface); overflow: hidden; }
    details.legend > summary { padding: 13px 18px; font-weight: 700; cursor: pointer; list-style: none; display: flex; align-items: center; gap: 8px; }
    details.legend > summary::-webkit-details-marker { display: none; }
    details.legend > summary::before { content: "▸"; color: var(--muted); transition: transform .15s; }
    details.legend[open] > summary::before { transform: rotate(90deg); }
    .legend-body { padding: 4px 18px 18px; display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 16px; border-top: 1px solid var(--line); }
    .legend-body h4 { margin: 12px 0 6px; font-size: 13px; }
    .legend-body ul { margin: 0; padding-left: 18px; color: var(--muted); font-size: 13px; }
    .legend-body li { margin: 3px 0; }
    .legend-body .k { color: var(--ink); font-weight: 700; }

    .controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 16px; margin: 20px 0 14px; }
    .seg { display: flex; align-items: center; gap: 3px; padding: 3px; border: 1px solid var(--line); border-radius: 9px; background: var(--surface); overflow-x: auto; }
    .seg button { min-height: 34px; padding: 0 12px; border: 0; border-radius: 6px; background: transparent; color: var(--muted); font-size: 13px; font-weight: 700; white-space: nowrap; }
    .seg button[aria-pressed="true"] { background: var(--ink); color: #fff; }
    .control-label { color: var(--muted); font-size: 12px; font-weight: 700; margin-right: 2px; }
    .sort-select { height: 38px; padding: 0 10px; border: 1px solid var(--line-strong); border-radius: 8px; background: var(--surface); }
    .result-count { margin-left: auto; color: var(--muted); font-size: 13px; white-space: nowrap; }

    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 12px; }
    .cand { position: relative; border: 1px solid var(--line); border-left: 5px solid var(--wait); border-radius: 10px; background: var(--surface); padding: 14px 16px; }
    .cand[data-tier="◎"] { border-left-color: var(--gold); }
    .cand[data-tier="○"] { border-left-color: var(--blue); }
    .cand[data-tier="△"] { border-left-color: var(--line-strong); }
    .cand-head { display: flex; align-items: flex-start; gap: 10px; }
    .tier { flex: 0 0 auto; width: 30px; height: 30px; display: grid; place-items: center; border-radius: 8px; font-size: 17px; font-weight: 800; }
    .tier-◎ { background: var(--gold-soft); color: var(--gold); }
    .tier-○ { background: var(--blue-soft); color: var(--blue); }
    .tier-△ { background: var(--wait-soft); color: var(--wait); }
    .cand-id { min-width: 0; flex: 1; }
    .cand-id h3 { margin: 0; font-size: 15px; font-weight: 800; }
    .cand-id p { margin: 2px 0 0; color: var(--muted); font-size: 12px; }
    .cand-lane { flex: 0 0 auto; text-align: right; }
    .lane-badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 800; white-space: nowrap; }
    .lane-active { background: var(--accent-soft); color: var(--active); }
    .lane-now { background: var(--urgent-soft); color: var(--urgent); }
    .lane-autumn { background: var(--autumn-soft); color: var(--autumn); }
    .lane-winter { background: var(--winter-soft); color: var(--winter); }
    .lane-waiting { background: var(--wait-soft); color: var(--wait); }
    .deadline { display: block; margin-top: 3px; color: var(--muted); font-size: 11px; }

    .axes { margin-top: 12px; display: grid; gap: 4px; }
    .axis { display: flex; align-items: center; gap: 8px; }
    .axis-label { flex: 0 0 62px; color: var(--muted); font-size: 11px; }
    .axis-label.w { color: var(--dot-w-on); font-weight: 700; }
    .dots { display: inline-flex; gap: 3px; }
    .dot { width: 11px; height: 11px; border-radius: 50%; background: var(--dot-off); }
    .dot.on { background: var(--dot-on); }
    .dots.w .dot.on { background: var(--dot-w-on); }
    .dots.editable .dot { cursor: pointer; }
    .dots.editable:hover .dot { outline: 1px solid var(--dot-w-on); outline-offset: 1px; }
    .axis-val { color: var(--muted); font-size: 11px; margin-left: 2px; }
    .w-edited { color: var(--dot-w-on); font-size: 10px; font-weight: 700; margin-left: 4px; }

    .cand-note { margin: 11px 0 0; font-size: 13px; color: #465264; }

    .empty { text-align: center; color: var(--muted); padding: 48px 0; }

    .footnote { margin-top: 26px; color: var(--muted); font-size: 12px; }
    .toast { position: fixed; bottom: 22px; left: 50%; transform: translateX(-50%); background: var(--ink); color: #fff; padding: 10px 18px; border-radius: 999px; font-size: 13px; box-shadow: var(--shadow); }

    @media (max-width: 860px) {
      .metrics { grid-template-columns: repeat(2, 1fr); }
      .grid { grid-template-columns: 1fr; }
    }
    @media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } * { transition: none !important; } }
  </style>
</head>
<body>
  <header class="app-header">
    <div class="header-inner">
      <div class="brand">
        <span class="brand-mark">🎯</span>
        <div>
          <h1>志望度マップ</h1>
          <p>候補を志望度・締切レーンで俯瞰し、選定する</p>
        </div>
      </div>
      <div class="header-actions">
        <label class="search"><input id="q" type="search" placeholder="企業・職種で検索" autocomplete="off"></label>
        <button class="ghost-btn" id="resetW" title="ワクワクの手動修正をすべて消す">修正リセット</button>
      </div>
    </div>
  </header>

  <main class="page">
    <section class="intro">
      <p class="eyebrow">JH_PRIORITIES_EYEBROW</p>
      <h2>「絞る」前に「振り分けて寝かせる」ための一枚</h2>
      <p>候補は締切レーンで自然に分かれる（今動く／秋／冬・本選考／情報待ち）。<b>レーンは選考を動かす時期、Tierは入社先としての優先度</b>であり、別の判断として扱う。進行中の選考は執行するが、内定後は東京・可処分時間・職種配属を足切り条件として再評価する。</p>
      <span class="draft-flag">⚠ Claudeの下書き — 「ワクワク」はAI推測。ドットをクリックすると自分の感覚に直せます（保存されます）</span>
    </section>

    <div class="metrics" id="metrics"></div>

    <details class="legend">
      <summary>評価軸とレーンの見方</summary>
      <div class="legend-body">
        <div>
          <h4>5つの軸（各5段階）</h4>
          <ul>
            <li><span class="k">ワクワク</span>: 価値観との合致（自分で決めた軸。例: 仕事の中身・成長・報酬・働き方）。<b>AI推測・クリックで修正可</b></li>
            <li><span class="k">フィット</span>: 自分の経験・強みが選考で活きるか</li>
            <li><span class="k">市場価値</span>: 年収・ブランド・キャリアの伸び</li>
            <li><span class="k">経験</span>: 選考/インターン自体が練習・本命への布石になるか</li>
            <li><span class="k">実現性</span>: 受かる見込み（倍率・難度。裏軸）</li>
          </ul>
        </div>
        <div>
          <h4>総合Tier（Claude暫定おすすめ）</h4>
          <ul>
            <li><span class="k">◎ 本命</span>: 力を集中する第一群</li>
            <li><span class="k">○ メイン</span>: 積極的に出す実力相応・有望群</li>
            <li><span class="k">△ 様子見/保険/挑戦</span>: 余力・練習・保険、または超難関の挑戦枠。note内の<b>🎫=宝くじ（受かれば大きいが勝率は低い）</b>・<b>🛡=低工数保険</b>で細分</li>
          </ul>
          <h4>締切レーン</h4>
          <ul>
            <li><span class="k">🔵 進行中</span>: 選考中</li>
            <li><span class="k">🔴 Now</span>: 今月中に締切/アクション</li>
            <li><span class="k">🟠 秋</span>: 9〜11月に情報公開/締切見込み</li>
            <li><span class="k">🔷 冬・本選考</span>: 12〜2月ルート</li>
            <li><span class="k">⏸ 情報待ち</span>: 締切未公表、公式を随時確認</li>
          </ul>
        </div>
      </div>
    </details>

    <div class="controls">
      <span class="control-label">レーン</span>
      <div class="seg" id="laneSeg">
        <button data-lane="all" aria-pressed="true">すべて</button>
        <button data-lane="active" aria-pressed="false">🔵進行中</button>
        <button data-lane="now" aria-pressed="false">🔴Now</button>
        <button data-lane="autumn" aria-pressed="false">🟠秋</button>
        <button data-lane="winter" aria-pressed="false">🔷冬</button>
        <button data-lane="waiting" aria-pressed="false">⏸情報待ち</button>
      </div>
      <span class="control-label">Tier</span>
      <div class="seg" id="tierSeg">
        <button data-tier="all" aria-pressed="true">全部</button>
        <button data-tier="◎" aria-pressed="false">◎</button>
        <button data-tier="○" aria-pressed="false">○</button>
        <button data-tier="△" aria-pressed="false">△</button>
      </div>
      <span class="control-label">並び</span>
      <select class="sort-select" id="sort">
        <option value="recommend">おすすめ順</option>
        <option value="wakuwaku">ワクワク順</option>
        <option value="realistic">実現性順</option>
        <option value="deadline">締切が近い順</option>
      </select>
      <span class="result-count" id="count"></span>
    </div>

    <div class="grid" id="grid"></div>
    <div class="empty" id="empty" hidden>該当する候補はありません</div>

    <p class="footnote">正本は <a href="../../tracker.md">tracker.md</a>。この表は俯瞰・選定用のビューで、志望度（特にワクワク）は本人の感覚で随時修正してください。修正は「ワクワク」のドットをクリック。Tierや軸の違和感は会話で伝えてもらえれば直します。</p>
  </main>

  <div class="toast" id="toast" hidden></div>

  <script>
    // ===== データ（Claude暫定評価。w=ワクワク f=フィット m=市場価値 e=経験 r=実現性、各1-5。tier=◎○△） =====
    // 編集方法: 各社の数値を直接書き換えてOK。ワクワク(w)はブラウザ上でドットクリックでも修正可（localStorage保存）。
    const DATA = JH_DATA_JSON;

    const ACTIVE_DATA = DATA.filter(c => !c.excluded);

    const LANE_META = {
      active:  {label:"🔵 進行中", order:5},
      now:     {label:"🔴 Now",   order:4},
      autumn:  {label:"🟠 秋",    order:3},
      winter:  {label:"🔷 冬",    order:2},
      waiting: {label:"⏸ 情報待ち", order:1}
    };
    const TIER_ORDER = {"◎":3, "○":2, "△":1};
    const WKEY = "priorities:v1:w:";

    let laneFilter = "all", tierFilter = "all", sortMode = "recommend", query = "";

    function getW(c){ const v = localStorage.getItem(WKEY + c.n); return v ? parseInt(v,10) : c.w; }
    function isWedited(c){ const v = localStorage.getItem(WKEY + c.n); return v && parseInt(v,10) !== c.w; }

    function dots(val, cls, editable, name){
      let s = '<span class="dots ' + (cls||"") + (editable ? " editable" : "") + '"' + (editable ? ' data-company="'+name+'" title="クリックで志望度を修正"' : "") + '>';
      for (let i=1;i<=5;i++) s += '<span class="dot'+(i<=val?" on":"")+'" data-val="'+i+'"></span>';
      s += '</span>';
      return s;
    }

    function card(c){
      const w = getW(c);
      const lm = LANE_META[c.lane];
      const edited = isWedited(c) ? '<span class="w-edited">✎修正</span>' : '';
      return '<article class="cand" data-tier="'+c.tier+'" data-lane="'+c.lane+'">'
        + '<div class="cand-head">'
        + '<span class="tier tier-'+c.tier+'">'+c.tier+'</span>'
        + '<div class="cand-id"><h3>'+c.n+'</h3><p>'+c.role+'</p></div>'
        + '<div class="cand-lane"><span class="lane-badge lane-'+c.lane+'">'+lm.label+'</span>'
        + (c.dl ? '<span class="deadline">'+c.dl+'</span>' : '')+'</div>'
        + '</div>'
        + '<div class="axes">'
        + '<div class="axis"><span class="axis-label w">ワクワク</span>'+dots(w,"w",true,c.n)+edited+'</div>'
        + '<div class="axis"><span class="axis-label">フィット</span>'+dots(c.f)+'</div>'
        + '<div class="axis"><span class="axis-label">市場価値</span>'+dots(c.m)+'</div>'
        + '<div class="axis"><span class="axis-label">経験</span>'+dots(c.e)+'</div>'
        + '<div class="axis"><span class="axis-label">実現性</span>'+dots(c.r)+'</div>'
        + '</div>'
        + '<p class="cand-note">'+c.note+'</p>'
        + '</article>';
    }

    function sortFns(mode){
      if (mode==="wakuwaku") return (a,b)=> getW(b)-getW(a) || TIER_ORDER[b.tier]-TIER_ORDER[a.tier] || b.m-a.m;
      if (mode==="realistic") return (a,b)=> b.r-a.r || TIER_ORDER[b.tier]-TIER_ORDER[a.tier] || getW(b)-getW(a);
      if (mode==="deadline")  return (a,b)=> LANE_META[b.lane].order-LANE_META[a.lane].order || TIER_ORDER[b.tier]-TIER_ORDER[a.tier] || getW(b)-getW(a);
      // recommend
      return (a,b)=> TIER_ORDER[b.tier]-TIER_ORDER[a.tier] || getW(b)-getW(a) || b.f-a.f || b.r-a.r;
    }

    function render(){
      const grid = document.getElementById("grid");
      let list = ACTIVE_DATA.filter(c=>{
        if (laneFilter!=="all" && c.lane!==laneFilter) return false;
        if (tierFilter!=="all" && c.tier!==tierFilter) return false;
        if (query){ const h=(c.n+" "+c.role+" "+c.note).toLowerCase(); if(!h.includes(query)) return false; }
        return true;
      });
      list.sort(sortFns(sortMode));
      grid.innerHTML = list.map(card).join("");
      document.getElementById("empty").hidden = list.length>0;
      document.getElementById("count").textContent = list.length + " / " + ACTIVE_DATA.length + " 社";
      bindDots();
    }

    function renderMetrics(){
      const total = ACTIVE_DATA.length;
      const c = t => ACTIVE_DATA.filter(x=>x.tier===t).length;
      const nowActive = ACTIVE_DATA.filter(x=>x.lane==="now"||x.lane==="active").length;
      const html = [
        ['', total, '候補（進行中＋未応募）'],
        ['gold', c("◎"), '◎ 本命'],
        ['blue', c("○"), '○ メイン'],
        ['', c("△"), '△ 様子見/保険/挑戦'],
        ['now', nowActive, '今動く（進行中＋Now）']
      ].map(([cls,v,l])=>'<div class="metric '+cls+'"><b>'+v+'</b><span>'+l+'</span></div>').join("");
      document.getElementById("metrics").innerHTML = html;
    }

    function bindDots(){
      document.querySelectorAll('.dots.editable').forEach(el=>{
        el.querySelectorAll('.dot').forEach(dot=>{
          dot.addEventListener('click', ()=>{
            const name = el.dataset.company;
            const val = parseInt(dot.dataset.val,10);
            localStorage.setItem(WKEY+name, String(val));
            toast('「'+name+'」のワクワクを '+val+' に更新');
            renderMetrics(); render();
          });
        });
      });
    }

    let toastTimer;
    function toast(msg){
      const t=document.getElementById("toast");
      t.textContent=msg; t.hidden=false;
      clearTimeout(toastTimer); toastTimer=setTimeout(()=>t.hidden=true,1800);
    }

    document.getElementById("laneSeg").addEventListener("click", e=>{
      const b=e.target.closest("button"); if(!b) return;
      laneFilter=b.dataset.lane;
      document.querySelectorAll("#laneSeg button").forEach(x=>x.setAttribute("aria-pressed", x===b));
      render();
    });
    document.getElementById("tierSeg").addEventListener("click", e=>{
      const b=e.target.closest("button"); if(!b) return;
      tierFilter=b.dataset.tier;
      document.querySelectorAll("#tierSeg button").forEach(x=>x.setAttribute("aria-pressed", x===b));
      render();
    });
    document.getElementById("sort").addEventListener("change", e=>{ sortMode=e.target.value; render(); });
    document.getElementById("q").addEventListener("input", e=>{ query=e.target.value.trim().toLowerCase(); render(); });
    document.getElementById("resetW").addEventListener("click", ()=>{
      if(!confirm("ワクワクの手動修正をすべて消して、Claude推測値に戻しますか？")) return;
      Object.keys(localStorage).filter(k=>k.startsWith(WKEY)).forEach(k=>localStorage.removeItem(k));
      renderMetrics(); render(); toast("修正をリセットしました");
    });

    renderMetrics();
    render();
  </script>
</body>
</html>
"""
