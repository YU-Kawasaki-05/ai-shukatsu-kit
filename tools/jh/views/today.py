"""today.html view — 「決裁して、安心する画面」（実装の契約 93_ §3〜§6・§13）。

主語は AI で、人は決裁する人。上から: 心拍・題と札・良い知らせ・朝の3行・あなたの番・
今日は触らなくてよい・この先14日・気にしておくこと・会社ごとの今・今週の AI。

決定性（SPEC §0）: 基準時刻 ``now`` は ``BuildContext.today_now``（``JH_TODAY_NOW`` か、
データ由来の ``reference_now``）だけ。画面の中で壁時計を使わない。``<script>`` も外部の
読み込みも出さない。AI が書いた文字列（朝の報告・カードの facts など）は全部エスケープする。
"""

import re
from datetime import datetime, timedelta

from ..util import JST, local_date, parse_dt
from . import _shared as S
from ._today_css import CSS

OUTPUT_PATH = "notes/todos/today.html"

HOURS_72 = timedelta(hours=72)
STALE = timedelta(hours=24)
DOT_LIMIT = 400
FAR = datetime(9999, 12, 31, tzinfo=JST)
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩"
MOTION_EVENTS = {"stage_change", "result", "es_submitted", "deadline_set", "contact"}
HUMAN_BY = {"human", "本人", "user", "me", "you"}
SCHEDULE_KINDS = {"event", "interview", "test"}
OVERDUE_LIST_LIMIT = 5
YOUR_TURN_SHOWN = 3

_RANK = {"ok": 1, "decide": 2, "answer": 2, "do": 2, "practice": 3, "login": 4, "fix": 5}


# --------------------------------------------------------------------------
# 小さな道具
# --------------------------------------------------------------------------
def esc(text):
    """HTML エスケープ（``'`` も逃がす）。"""
    return (
        str("" if text is None else text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _jst(dt):
    return dt.astimezone(JST)


def _hm(dt):
    d = _jst(dt)
    return f"{d.hour}:{d.minute:02d}"


def _md_wd(d):
    return f"{d.month}/{d.day}（{S.weekday_jp(d)}）"


def _md_wd_long(d):
    return f"{d.month}月{d.day}日（{S.weekday_jp(d)}）"


def _effective(dt, date_only):
    """日付だけの締切は、その日の 23:59:59 JST。"""
    if date_only:
        return _jst(dt).replace(hour=23, minute=59, second=59)
    return dt


def _closed(c):
    return c.get("lane") == "done" or c.get("tier") == "✕"


def _parse(value):
    try:
        return parse_dt(value)
    except (ValueError, TypeError):
        return None


def _day_chip(dt, now, text):
    """Todoist 流: 今日（過ぎたものも）＝赤、明日＝橙、それ以降＝紫。"""
    if now is None:
        cls = "later"
    else:
        today = local_date(now)
        day = local_date(dt)
        if dt < now or day <= today:
            cls = "today"
        elif day == today + timedelta(days=1):
            cls = "tmr"
        else:
            cls = "later"
    return f'<span class="chip {cls}">{esc(text)}</span>'


# --------------------------------------------------------------------------
# 集める
# --------------------------------------------------------------------------
class Dl:
    """会社の締切（読めて、済でないもの）。"""

    __slots__ = ("c", "cid", "label", "kind", "dt", "date_only")

    def __init__(self, c, d, dt, date_only):
        self.c = c
        self.cid = c.get("id", "")
        self.label = str(d.get("label") or "")
        self.kind = d.get("kind") or "other"
        self.dt = _effective(dt, date_only)
        self.date_only = date_only


def collect_deadlines(ctx):
    live, unreadable = [], []
    for c in ctx.companies:
        if _closed(c):
            continue
        for d in c.get("deadlines") or []:
            if not isinstance(d, dict) or d.get("done"):
                continue
            parsed = _parse(d.get("date"))
            if parsed is None:
                unreadable.append((c, d))
                continue
            live.append(Dl(c, d, parsed[0], parsed[1]))
    live.sort(key=lambda x: (x.dt, x.cid, x.label))
    return live, unreadable


def match_company(card, by_id, companies):
    cid = card.get("company_id")
    if cid and cid in by_id:
        return by_id[cid]
    key = S.norm_company_name(card.get("company"))
    if key:
        for c in companies:
            if S.norm_company_name(c.get("name")) == key:
                return c
    return None


def ok_deadline(raw):
    """OK の締切。日付だけなら前日の 21:00、時刻つきなら24時間前。読めなければ None。"""
    parsed = _parse(raw)
    if parsed is None:
        return None
    dt, date_only = parsed
    if date_only:
        return (_jst(dt) - timedelta(days=1)).replace(hour=21, minute=0, second=0)
    return dt - timedelta(hours=24)


def latest_morning(ctx):
    """(日付文字列, 辞書) か None。最新＝ファイル名の最大。"""
    if not ctx.morning:
        return None
    return max(ctx.morning, key=lambda r: r[0])


def _task_due(t):
    if not t.get("due"):
        return None
    parsed = _parse(t["due"])
    if parsed is None:
        return None
    return _effective(parsed[0], parsed[1])


def _by_company(items, key):
    out = {}
    for it in items:
        out.setdefault(it.get(key, ""), it)
    return out


# --------------------------------------------------------------------------
# 部品のHTML: あなたの番
# --------------------------------------------------------------------------
def _say(label, lines, alt=""):
    codes = "".join(f"<code>{esc(x)}</code>" for x in lines if x)
    if not codes:
        return ""
    alt_html = f'<div class="alt">{alt}</div>' if alt else ""
    return f'<div class="say"><div class="l">{esc(label)}</div>{codes}{alt_html}</div>'


def _wrap_facts(answer, facts):
    """回答（生の文字列）の中で、facts と完全一致した所だけ黄色の線で包む。

    長い順に・左から重ならないように・同じ文字列が複数回あれば全部。返り値は
    エスケープ済みの HTML と、線を引いた数。
    """
    spans = []  # (start, end)
    for fact in sorted({f for f in facts if f}, key=lambda f: (-len(f), f)):
        start = 0
        while True:
            i = answer.find(fact, start)
            if i < 0:
                break
            j = i + len(fact)
            if not any(i < e and s < j for s, e in spans):
                spans.append((i, j))
            start = j
    spans.sort()
    out, pos = [], 0
    for s, e in spans:
        out.append(esc(answer[pos:s]))
        out.append(f'<span class="fact">{esc(answer[s:e])}</span><sup>本当？</sup>')
        pos = e
    out.append(esc(answer[pos:]))
    return "".join(out), len(spans)


def _question_html(q, index, facts):
    heading = q["heading"]
    mark = CIRCLED[index] if index < len(CIRCLED) else f"({index + 1})"
    answer = q["answer"].replace("\r\n", "\n").replace("\r", "\n")
    body, nfacts = _wrap_facts(answer, facts)
    n = len(answer.replace("\n", ""))
    limit = q["limit"]
    parts = [f'<details{" open" if index == 0 else ""}><summary>{mark} {esc(heading)}</summary>']
    if q["prompt"]:
        parts.append(f'<div class="q">設問: {esc(q["prompt"])}</div>')
    parts.append(f'<div class="answer">{body}</div>')
    if limit:
        over = n > limit
        pct = min(100, round(n * 100 / limit))
        parts.append(f'<div class="bar{" over" if over else ""}"><i style="width:{pct}%"></i></div>')
        left = f'<span class="over">{n} / {limit}字（超過）</span>' if over else f"<span>{n} / {limit}字</span>"
    else:
        left = f"<span>{n}字</span>"
    parts.append(f'<div class="count">{left}</div></details>')
    return "".join(parts), nfacts


def render_ok_card(it, now):
    card, c = it["card"], it["c"]
    name = S.display_name(c) if c else card["company"]
    title = card["title"] or "ES"
    h3 = f"{name}　{title}" if name else title
    if it["due"] is None:
        chip = '<span class="chip later">OK の締切 不明</span>'
    elif it["overdue"]:
        chip = '<span class="chip over">OK の締切を過ぎています</span>'
    else:
        d = _jst(it["due"])
        today = local_date(now) if now else None
        if today and d.date() == today:
            when = f"今夜 {_hm(d)}" if d.hour >= 18 else f"今日 {_hm(d)}"
        elif today and d.date() == today + timedelta(days=1):
            when = f"明日 {_hm(d)}"
        else:
            when = f"{_md_wd(d.date())} {_hm(d)}"
        chip = _day_chip(it["due"], now, f"OK の締切 {when}")
    meta = []
    cd = _parse(card["deadline"]) if card["deadline"] else None
    if cd:
        meta.append(f"<span>会社の締切 {_md_wd(local_date(cd[0]))}</span>")
    elif card["deadline"]:
        meta.append(f"<span>会社の締切 {esc(card['deadline'])}</span>")
    qs = card["questions"]
    if qs:
        meta.append(f"<span>{len(qs)}問</span>")
    if card["score"] is not None:
        meta.append(f'<span>採点 <span class="score">{card["score"]}</span> 点</span>')
    if card["score_note"]:
        meta.append(f"<span>指摘: {esc(card['score_note'])}</span>")

    qhtml, total_facts = [], 0
    for i, q in enumerate(qs):
        h, n = _question_html(q, i, card["facts"])
        qhtml.append(h)
        total_facts += n
    if total_facts:
        score_tail = "文章の良し悪しは、採点役の AI が見ています。" if card["score"] is not None else ""
        note = ('<div class="note">あなたが確かめるのは、<b>黄色の線の所だけ</b>です。'
                "数字や経験など、あなたにしか分からない事実に AI が線を引きました。"
                f"{score_tail}</div>")
    else:
        note = ('<div class="note">AI が引いた黄色の線がありません。'
                "<b>数字や経験が本当か</b>を、全文を読んで確かめてください。</div>")
    asked = ""
    if card["asked"]:
        lis = "".join(f"<li>{esc(a)}</li>" for a in card["asked"])
        asked = (f"<details><summary>この ES から面接で聞かれそうなこと {len(card['asked'])}つ</summary>"
                 f'<ul class="ask">{lis}</ul></details>')
    # data に無い会社のカードは、AI が書いた company ではなく、ファイル名の幹を使う
    short = S.say_text(S.short_name(c)) if c else S.say_text(card["id"]) or "この"
    say = _say("スマホの Claude アプリから、Mac の Claude Code にこう送れば終わり（長押しでコピー）",
               [f"{short}の ES は OK"],
               alt=esc(f"直すなら: 直したい所を、そのまま文で送る（例: 「{S.say_text(short, 20)}の ES の〇〇を△△に直して」）"))
    return (f'<div class="card"><div class="head"><span class="verb">OK を出す</span>{chip}'
            f'<h3>{esc(h3)}</h3><div class="meta">{"".join(meta)}</div></div>'
            f'{note}{"".join(qhtml)}{asked}{say}</div>')


def render_decide_card(it, now):
    t, c, dec = it["task"], it["c"], it["dec"]
    chip = ""
    if it["due"] is not None:
        d = _jst(it["due"])
        today = local_date(now) if now else None
        if today and d.date() == today:
            when = "今日まで"
        elif today and d.date() == today + timedelta(days=1):
            when = "明日まで"
        else:
            when = f"{_md_wd(d.date())}まで"
        chip = _day_chip(it["due"], now, when)
    verb = "答える" if it["kind"] == "answer" else "決める"
    meta = f"<span>{esc(t['summary'])}</span>" if t.get("summary") else ""
    extra = ""
    if dec:
        extra += ('<div class="choice">'
                  f'<div><b>受けたら、あなたの手間</b>{esc(dec["effort_you"])}</div>'
                  f'<div><b>受けたら、AI の手間</b>{esc(dec["effort_ai"])}</div></div>')
        if dec["recommend"]:
            why = f"。{esc(dec['why'])}" if dec["why"] else ""
            extra += f'<div class="rec">AI の推し: <b>{esc(dec["recommend"])}</b>{why}</div>'
    if it["kind"] == "decide":
        base = S.say_text(S.short_name(c)) if c else S.say_text(t.get("title"), 40)
        say = _say("決めたら、どちらかを言う", [f"{base}は受ける", f"{base}は受けない"])
    else:
        say = _say("答えたら、こう送る", [f"{S.say_text(t.get('title'), 40)}に答える"])
    return (f'<div class="card"><div class="head"><span class="verb">{verb}</span>{chip}'
            f'<h3>{esc(t.get("title"))}</h3><div class="meta">{meta}</div></div>{extra}{say}</div>')


def render_do_card(it, now):
    t = it["task"]
    chip = ""
    if it["due"] is not None:
        chip = _day_chip(it["due"], now, f"{_md_wd(local_date(it['due']))}まで")
    meta = []
    if t.get("summary"):
        meta.append(f"<span>{esc(t['summary'])}</span>")
    if t.get("effort"):
        meta.append(f"<span>手間 {esc(t['effort'])}</span>")
    say = _say("済んだら、こう送る", [f"{S.say_text(t.get('title'), 40)}は済んだ"])
    return (f'<div class="card"><div class="head"><span class="verb">やる</span>{chip}'
            f'<h3>{esc(t.get("title"))}</h3><div class="meta">{"".join(meta)}</div></div>{say}</div>')


def render_practice_card(it, now):
    dl, c, pr = it["dl"], it["c"], it["pr"]
    d = _jst(dl.dt)
    today = local_date(now) if now else None
    when = f"今日 {_hm(d)}" if today and d.date() == today else f"{_md_wd(d.date())} {_hm(d)}"
    meta = []
    n_es = sum(1 for x in (c.get("documents") or []) if isinstance(x, dict) and x.get("submitted"))
    if n_es:
        meta.append(f"<span>出した ES {n_es}本</span>")
    body = ""
    if pr:
        if pr["question"]:
            body += ('<details open><summary>今日の1問（声に出して答えるだけ）</summary>'
                     f'<div class="answer" style="font-size:15.5px">{esc(pr["question"])}</div></details>')
        if pr["es_points"]:
            lis = "".join(f"<li>{esc(x)}</li>" for x in pr["es_points"])
            body += (f"<details><summary>あなたが{esc(S.short_name(c))}に出した ES の要点</summary>"
                     f'<ul class="ask plain">{lis}</ul></details>')
    say = _say("本番の練習をするなら",
               [f"{S.say_text(S.short_name(c))}の{S.say_text(dl.label, 20)}の模擬面接をして"])
    return (f'<div class="card"><div class="head"><span class="verb">練習する</span>'
            f'{_day_chip(dl.dt, now, when)}<h3>{esc(S.display_name(c))}　{esc(dl.label)}</h3>'
            f'<div class="meta">{"".join(meta)}</div></div>{body}{say}</div>')


def render_login_card(it, now):
    c, reason = it["c"], it["reason"]
    meta = ["<span>次の見回りから読めます</span>"]
    if reason:
        meta.append(f"<span>{esc(reason)}</span>")
    return ('<div class="card"><div class="head"><span class="verb">ログインする</span>'
            '<span class="chip today">今日</span>'
            f'<h3>{esc(S.display_name(c))}のマイページにログインしてください</h3>'
            f'<div class="meta">{"".join(meta)}</div></div></div>')


def render_fix_card(it, now):
    c = it["c"]
    labels = "・".join(esc(x) for x in it["labels"])
    say = _say("直すなら、こう送る", [f"{S.say_text(S.short_name(c))}の締切を直して"])
    return ('<div class="card"><div class="head"><span class="verb">直す</span>'
            '<span class="chip today">今日</span>'
            f'<h3>{esc(S.display_name(c))}の締切の日付が読めません</h3>'
            f'<div class="meta"><span>対象: {labels}</span></div></div>{say}</div>')


_RENDER = {
    "ok": render_ok_card, "decide": render_decide_card, "answer": render_decide_card,
    "do": render_do_card, "practice": render_practice_card, "login": render_login_card,
    "fix": render_fix_card,
}


def build_your_turn(ctx, now, live, unreadable, morning, by_id):
    """§4 の規則で「あなたの番」を集めて並べる。"""
    items = []
    m = morning[1] if morning else {}
    decides = {x["task_id"]: x for x in m.get("decide", []) if x.get("task_id")}
    practices = m.get("practice", [])

    for card in ctx.cards:
        if card["status"] not in ("open", "revise"):
            continue
        c = match_company(card, by_id, ctx.companies)
        due = ok_deadline(card["deadline"])
        overdue = bool(due is not None and now is not None and due < now)
        items.append({"kind": "ok", "due": due, "cid": (c or {}).get("id", ""), "id": card["id"],
                      "card": card, "c": c, "overdue": overdue,
                      "day": local_date(due) if due else None,
                      "label": "ES の OK 待ち"})

    for t in ctx.tasks:
        if not isinstance(t, dict) or t.get("kind") == "done":
            continue
        c = by_id.get(t.get("company") or "")
        if c is not None and _closed(c):
            continue
        due = _task_due(t)
        tid = t.get("id", "")
        if t.get("kind") == "question" and t.get("applyDecision"):
            kind, label = "decide", "受けるかを決める"
        elif t.get("kind") == "question":
            kind, label = "answer", "答えることがある"
        elif t.get("kind") == "active" and t.get("owner") == "you":
            kind, label = "do", S.truncate(t.get("title"), 24)
        else:
            continue
        items.append({"kind": kind, "due": due, "cid": t.get("company") or "", "id": tid,
                      "task": t, "c": c, "dec": decides.get(tid), "overdue": False,
                      "day": local_date(due) if due else None, "label": label})

    if now is not None:
        horizon = now + timedelta(days=7)
        for dl in live:
            if dl.kind != "interview" or dl.date_only or not (now <= dl.dt <= horizon):
                continue
            pr = None
            for p in practices:
                if p["company"] == dl.cid:
                    w = _parse(p["when"]) if p["when"] else None
                    if pr is None or (w and w[0] == dl.dt):
                        pr = p
            items.append({"kind": "practice", "due": dl.dt, "cid": dl.cid,
                          "id": f"{dl.cid}-{dl.dt.isoformat()}", "dl": dl, "c": dl.c, "pr": pr,
                          "overdue": False, "day": local_date(dl.dt),
                          "label": f"{dl.label} {local_date(dl.dt).month}/{local_date(dl.dt).day}".strip()})

    for f in m.get("portal_failures", []):
        c = by_id.get(f["company"])
        if c is None:
            continue
        items.append({"kind": "login", "due": now, "cid": c["id"], "id": c["id"], "c": c,
                      "reason": f["reason"], "overdue": False, "day": None,
                      "label": "マイページにログインが必要"})

    fixes = {}
    for c, d in unreadable:
        fixes.setdefault(c["id"], (c, []))[1].append(str(d.get("label") or d.get("date") or "?"))
    for cid in sorted(fixes):
        c, labels = fixes[cid]
        items.append({"kind": "fix", "due": now, "cid": cid, "id": cid, "c": c, "labels": labels,
                      "overdue": False, "day": None, "label": "締切の日付を直す"})

    items.sort(key=lambda it: (0 if it["overdue"] else 1, it["due"] or FAR, _RANK[it["kind"]],
                               it["cid"], it["id"]))
    return items


# --------------------------------------------------------------------------
# 部品のHTML: そのほか
# --------------------------------------------------------------------------
def render_pulse(now, morning, by_id):
    ran = _parse(morning[1]["ran_at"])[0] if morning else None
    if ran is None or now is None or now - ran >= STALE:
        if ran is None or now is None:
            when = "不明です"
        else:
            r = _jst(ran)
            when = f"{r.month}/{r.day} {_hm(r)} です"
        return f'<div class="pulse bad"><span>最後の見回りは{when}。今朝の見回りが動いていません</span></div>'
    m = morning[1]
    r = _jst(ran)
    same = r.date() == local_date(now)
    head = f"今朝 {_hm(r)} に見回り済み" if same else f"{r.month}/{r.day} {_hm(r)} に見回り済み"
    parts = [f'<span><span class="dot"></span>{head}</span>']
    if "mails_read" in m:
        parts.append(f"<span>メール {m['mails_read']}通を読んだ</span>")
    if "portals_total" in m:
        checked = m.get("portals_checked")
        if checked is not None:
            parts.append(f"<span>マイページ {checked}/{m['portals_total']}社</span>")
    for f in m.get("portal_failures", []):
        c = by_id.get(f["company"])
        reason = f["reason"] or "ログインできません"
        if c is not None:
            parts.append(f'<span class="warn">{esc(S.display_name(c))}は{esc(reason)} → 下の「あなたの番」に</span>')
        else:
            parts.append(f'<span class="warn">{esc(f["company"])}は{esc(reason)}</span>')
    return f'<div class="pulse">{"".join(parts)}</div>'


def render_good(morning, by_id):
    if not morning or not morning[1].get("good_news"):
        return ""
    g = morning[1]["good_news"][0]
    c = by_id.get(g["company"])
    text = f"{S.display_name(c)}から、{g['text']}" if c is not None else g["text"]
    sub = f"<span>{esc(g['sub'])}</span>" if g["sub"] else ""
    return f'<div class="good"><span class="em">🎉</span><div><b>{esc(text)}</b>{sub}</div></div>'


def render_brief(now, morning, live):
    lines = morning[1].get("brief", []) if morning else []
    if lines:
        same = bool(now and _jst(_parse(morning[1]["ran_at"])[0]).date() == local_date(now))
        who = "🤖 AI から、今朝のまとめ" if same else "🤖 AI から、前回のまとめ"
        body = "".join(f"<p>{esc(x)}</p>" for x in lines)
    else:
        who, body = "🤖 AI から", "<p>今朝のまとめはまだありません</p>"
    events = ""
    if now is not None:
        today = local_date(now)
        todays = [d for d in live if not d.date_only and local_date(d.dt) == today
                  and d.kind in SCHEDULE_KINDS]
        for d in todays:
            events += (f'<div class="event"><span class="t">{_hm(d.dt)}</span>'
                       f'<span>{esc(S.display_name(d.c))} {esc(d.label)}</span></div>')
    return f'<div class="brief"><div class="who">{who}</div>{body}{events}</div>'


def render_rows(ai_tasks, waiting, last_motion, today):
    if not ai_tasks and not waiting:
        return ""
    rows = []
    for t in ai_tasks:
        due = _task_due(t)
        tm = f"{due.month}/{due.day}" if due else ""
        sub = f"<span>{esc(t['summary'])}</span>" if t.get("summary") else ""
        rows.append(f'<div class="row"><span class="av ai">AI</span><div class="t"><b>{esc(t.get("title"))}</b>'
                    f'{sub}</div><span class="tm">{tm}</span></div>')
    for c in waiting:
        lm = last_motion.get(c["id"])
        if lm is not None and today is not None:
            days = (today - lm).days
            sub = f"最後の動きから{days}日。AI が毎朝メールとマイページを見ています"
            tm = f"{days}日目"
        else:
            sub = "最後の動きの記録がありません。AI が毎朝メールとマイページを見ています"
            tm = ""
        rows.append(f'<div class="row"><span class="av co">社</span><div class="t">'
                    f'<b>{esc(S.display_name(c))}：結果待ち</b><span>{esc(sub)}</span></div>'
                    f'<span class="tm">{tm}</span></div>')
    return (f'<details class="rows" style="border-top:1px solid var(--line)"><summary>'
            f"今日は触らなくてよい　AI の番 {len(ai_tasks)}・会社の返事待ち {len(waiting)}</summary>"
            f'{"".join(rows)}</details>')


def render_strip(now, live, items):
    if now is None:
        return ""
    today = local_date(now)
    counts, yellow = {}, set()
    for d in live:
        counts[local_date(d.dt)] = counts.get(local_date(d.dt), 0) + 1
    for it in items:
        if it.get("day"):
            yellow.add(it["day"])
    cells = []
    for i in range(14):
        d = today + timedelta(days=i)
        n = counts.get(d, 0)
        level = "" if n == 0 else " h1" if n == 1 else " h2" if n <= 3 else " h3"
        we = " we" if d.weekday() >= 5 else ""
        dot = '<span class="y"></span>' if d in yellow else ""
        tip = f"{_md_wd_long(d)}　締切 {n}件" + ("・あなたの手が要る日" if d in yellow else "")
        cells.append(f'<div class="day{level}{we}" title="{esc(tip)}"><b>{d.day}</b>{S.weekday_jp(d)}{dot}</div>')
    return ('<div class="sec">この先14日</div>'
            f'<div class="strip">{"".join(cells)}</div>'
            '<div class="legend"><span><i style="background:var(--ai)"></i>締切や面接が多い日ほど濃い</span>'
            '<span><i style="background:var(--you);border-radius:50%"></i>あなたの手が要る日</span></div>')


def build_worries(ctx, now, live, unreadable, items, drafted, last_motion, by_id):
    rows = []  # (見出し, 処方)
    today = local_date(now) if now else None
    if now is not None:
        soon = [d for d in live if now <= d.dt <= now + HOURS_72]
        if soon:
            yours_cids = {it["cid"] for it in items if it["kind"] in ("decide", "answer", "do", "login", "fix")}
            a = b = c_ = 0
            for d in soon:
                if d.cid in drafted:
                    a += 1
                elif d.cid in yours_cids or (d.kind == "interview" and not d.date_only):
                    b += 1
                else:
                    c_ += 1
            bits = []
            if a:
                bits.append(f"{a}件は AI が下書き済み（あなたの OK 待ち）")
            if b:
                bits.append(f"{b}件はあなたの番")
            if c_:
                bits.append(f"{c_}件は AI が見張り中")
            rows.append((f"72時間以内の締切が{len(soon)}件", "。".join(bits) + "。"))
    for c, _labels in _group_unreadable(unreadable):
        rows.append((f"{S.display_name(c)}の締切の日付が読めません",
                     f"Claude Code に『{S.say_text(S.short_name(c), 20)}の締切を直して』と送ってください。"))
    if now is not None:
        over = [d for d in live if d.dt < now]
        for d in over[:OVERDUE_LIST_LIMIT]:
            rows.append((f"{S.display_name(d.c)}の「{d.label}」の期限を過ぎています",
                         f"済んでいたら、Claude Code に『{S.say_text(S.short_name(d.c), 20)}の"
                         f"{S.say_text(d.label, 20)}は済んだ』と送ってください。AI が台帳を直します。"))
        if len(over) > OVERDUE_LIST_LIMIT:
            rows.append((f"期限を過ぎた締切が、ほかに{len(over) - OVERDUE_LIST_LIMIT}件あります",
                         "Claude Code に『期限を過ぎた締切を整理して』と送ってください。"))
        quiet_days = _quiet_days(ctx.config)
        future = {d.cid for d in live if d.dt >= now}
        for c in ctx.companies:
            if _closed(c) or c.get("lane") != "active":
                continue
            lm = last_motion.get(c["id"])
            if lm is None:
                upd = _parse(c.get("updated")) if c.get("updated") else None
                lm = local_date(upd[0]) if upd else None
            days = (today - lm).days if lm else None
            quiet = days is not None and days >= quiet_days
            if quiet:
                title = f"{S.display_name(c)}の動きが{days}日止まっています"
            elif c["id"] not in future:
                title = f"{S.display_name(c)}に、これから先の締切がありません"
            else:
                continue
            rows.append((title, "AI が毎朝メールとマイページを見ています。動きがあれば、ここに出します。"))
    return rows


def _group_unreadable(unreadable):
    seen = {}
    for c, d in unreadable:
        seen.setdefault(c["id"], (c, []))[1].append(d)
    return [(seen[k][0], seen[k][1]) for k in sorted(seen)]


def _quiet_days(config):
    t = config.get("today") if isinstance(config, dict) else None
    v = t.get("quiet_days") if isinstance(t, dict) else None
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 14


def render_worries(rows):
    if not rows:
        body = '<div class="nothing">気にしておくことはありません</div>'
    else:
        body = "".join(f'<div class="rx"><b>{esc(t)}</b><span class="arrow">→ {esc(x)}</span></div>'
                       for t, x in rows)
    return f'<div class="sec">気にしておくこと <span class="n">{len(rows)}</span></div>{body}'


def build_columns(ctx, now, live, items, ai_cids):
    labels = {}
    for it in items:
        if it["cid"] and it["cid"] not in labels:
            labels[it["cid"]] = it["label"]
    interview_cids = {d.cid for d in live if d.kind == "interview" and not d.date_only
                      and (now is None or d.dt >= now)}
    cols = {"情報収集": [], "応募済み": [], "面接": [], "内定": []}
    closed = []
    for c in ctx.companies:
        docs = [x for x in (c.get("documents") or []) if isinstance(x, dict)]
        if _closed(c):
            closed.append(c)
            continue
        offered = any("内定" in str(x.get("result") or "") for x in docs) or \
            any("内定" in str((ev.get("payload") or {}).get("result", ""))
                for ev in _last_result_event(ctx.events, c["id"]))
        stage = str(c.get("stage") or "")
        if offered:
            col = "内定"
        elif c["id"] in interview_cids or "面接" in stage:
            col = "面接"
        elif any(x.get("submitted") for x in docs):
            col = "応募済み"
        elif c.get("lane") in ("autumn", "winter"):
            continue
        else:
            col = "情報収集"
        cols[col].append(c)
    out = []
    for name, cs in cols.items():
        cards = []
        for c in cs:
            cid = c["id"]
            if cid in labels:
                cls, sub = "you", labels[cid]
            else:
                cls = "ai" if cid in ai_cids else ""
                sub = S.truncate((c.get("next_action") or c.get("stage") or ""), 28)
            cls_attr = f"co {cls}" if cls else "co"
            cards.append(f'<div class="{cls_attr}"><b>{esc(S.display_name(c))}</b>{esc(sub)}</div>')
        out.append(f'<div class="col"><h4>{name}</h4><div class="c">{len(cs)}社</div>{"".join(cards)}</div>')
    door = ""
    if closed:
        rows = []
        for c in closed:
            docs = [x for x in (c.get("documents") or []) if isinstance(x, dict)]
            titles = [str(x.get("question") or x.get("type") or "") for x in docs]
            titles = [x for x in titles if x]
            sub = "出した ES: " + "・".join(titles) if titles else "出した ES はありません"
            rows.append(f'<div class="row" style="border:none"><div class="t"><b>{esc(S.display_name(c))}</b>'
                        f"<span>{esc(sub)}</span></div></div>")
        door = (f'<details style="border:none"><summary class="closed">閉じた扉 {len(closed)}社</summary>'
                f'{"".join(rows)}</details>')
    return ('<div class="sec">会社ごとの今 <small>横にスクロール</small></div>'
            f'<div class="cols">{"".join(out)}</div>{door}')


def _last_result_event(events, cid):
    last = None
    for ev in events:
        if ev.get("company") == cid and ev.get("type") == "result" and isinstance(ev.get("payload"), dict):
            last = ev
    return [last] if last else []


def render_week(ctx, now):
    if now is None:
        return ""
    lo = now - timedelta(days=7)
    n = m = 0
    for ev in ctx.events:
        if ev.get("type") == "legacy":
            continue
        parsed = _parse(ev.get("ts"))
        if parsed is None or not (lo <= parsed[0] <= now):
            continue
        n += 1
        if str(ev.get("by", "")).strip().lower() in HUMAN_BY:
            m += 1
    if n == 0:
        return ""
    k = -(-n // DOT_LIMIT)
    total = -(-n // k)
    hd = 0 if m == 0 else max(1, -(-m // k))
    human_pos = {int((j + 0.5) * total // hd) for j in range(hd)} if hd else set()
    dots = "".join('<i class="m"></i>' if i in human_pos else "<i></i>" for i in range(total))
    mails = 0
    for _d, mm in ctx.morning:
        ran = _parse(mm["ran_at"])
        if ran and lo <= ran[0] <= now:
            mails += mm.get("mails_read", 0)
    return ('<div class="sec">今週の AI <small>スクショして共有できます（会社名は入りません）</small></div>'
            '<div class="share"><div class="k">今週の就活の記録</div>'
            f'<div class="big">{n}件のうち、私が書いたのは <em>{m}件</em></div>'
            f'<div class="dots">{dots}</div>'
            + (f'<div class="k">1点＝{k}件</div>' if k > 1 else "")
            + '<div class="stats">'
            f"<div><b>{mails}通</b>AI が読んだメール</div>"
            f"<div><b>{n - m}件</b>AI の記録</div>"
            f"<div><b>{m}件</b>私の記録</div></div>"
            '<div class="foot">AI 就活の一式 — 記事「就活の9割を AI に任せたら…」より</div></div>')


# --------------------------------------------------------------------------
# 組み立て
# --------------------------------------------------------------------------
def generate(ctx):
    now = ctx.today_now
    today = local_date(now) if now else None
    by_id = {c.get("id"): c for c in ctx.companies}
    live, unreadable = collect_deadlines(ctx)
    morning = latest_morning(ctx)

    items = build_your_turn(ctx, now, live, unreadable, morning, by_id)
    drafted = {it["cid"] for it in items if it["kind"] == "ok" and it["c"] is not None}

    last_motion = {}
    for ev in ctx.events:
        if ev.get("type") in MOTION_EVENTS and ev.get("company"):
            p = _parse(ev.get("ts"))
            if p:
                d = local_date(p[0])
                if last_motion.get(ev["company"], d) <= d:
                    last_motion[ev["company"]] = d

    ai_tasks = []
    for t in ctx.tasks:
        if not isinstance(t, dict) or t.get("kind") != "active" or t.get("owner") == "you":
            continue
        c = by_id.get(t.get("company") or "")
        if c is not None and _closed(c):
            continue
        ai_tasks.append(t)
    ai_tasks.sort(key=lambda t: (_task_due(t) or FAR, t.get("id", "")))
    waiting = [c for c in ctx.companies
               if not _closed(c) and c.get("lane") in ("active", "now")
               and (any(isinstance(x, dict) and x.get("result") == "待ち" for x in (c.get("documents") or []))
                    or "結果待ち" in str(c.get("stage") or ""))]
    ai_cids = {t.get("company") for t in ai_tasks if t.get("company")}

    # --- main
    title_date = f'<span class="date">{_md_wd_long(today)}</span>' if today else ""
    main = [
        f'<div class="title"><span class="star">⭐</span><h1>今日</h1>{title_date}</div>',
        '<div class="pills">'
        f'<span class="pill you">あなたの番<b>{len(items)}</b></span>'
        f'<span class="pill ai">AI の番<b>{len(ai_tasks)}</b></span>'
        f'<span class="pill">会社の返事待ち<b>{len(waiting)}</b></span></div>',
        render_good(morning, by_id),
        render_brief(now, morning, live),
        f'<div class="sec you">あなたの番 <span class="n">{len(items)}</span><small>上から急ぐ順</small></div>',
    ]
    if items:
        shown = items[:YOUR_TURN_SHOWN]
        main.extend(_RENDER[it["kind"]](it, now) for it in shown)
        rest = items[YOUR_TURN_SHOWN:]
        if rest:
            inner = "".join(_RENDER[it["kind"]](it, now) for it in rest)
            main.append(f'<details class="more"><summary>ほかに {len(rest)} 件</summary>{inner}</details>')
    else:
        main.append(f'<div class="nothing">今日のあなたの番は終わりです。{_next_turn(now, live)}</div>')
    main.append(render_rows(ai_tasks, waiting, last_motion, today))

    worries = build_worries(ctx, now, live, unreadable, items, drafted, last_motion, by_id)
    aside = [
        render_strip(now, live, items),
        render_worries(worries),
        build_columns(ctx, now, live, items, ai_cids),
        render_week(ctx, now),
    ]

    bad = ctx.morning_bad + ctx.cards_bad
    unread = ""
    if bad:
        unread = (f'<div class="unreadable">読めないファイル {len(bad)}件（'
                  f'{esc("、".join(bad))}）</div>')

    now_stamp = _jst(now).isoformat(timespec="seconds") if now else "none"
    html = (
        "<!doctype html>\n"
        f"{ctx.header()}\n"
        f"<!-- now: {now_stamp} -->\n"
        '<html lang="ja"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>今日 — AI 就活</title>"
        f"<style>{CSS}</style></head>\n"
        '<body><div class="wrap">\n'
        f"{render_pulse(now, morning, by_id)}\n"
        '<div class="grid">\n<main>\n' + "\n".join(x for x in main if x) + "\n</main>\n"
        "<aside>\n" + "\n".join(x for x in aside if x) + "\n</aside>\n</div>\n"
        f"{unread}\n</div></body></html>\n"
    )
    return {OUTPUT_PATH: html}


def _next_turn(now, live):
    if now is None:
        return "次の出番はまだありません"
    for d in live:
        if d.kind == "interview" and d.dt >= now:
            return f"次の出番は {_md_wd(local_date(d.dt))} {esc(S.display_name(d.c))} {esc(d.label)}"
    return "次の出番はまだありません"
