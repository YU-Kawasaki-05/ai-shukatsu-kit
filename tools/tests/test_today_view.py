"""today.html（契約 93_ §11・§13）のテスト。基準時刻は JH_TODAY_NOW を os.environ に入れて渡し、必ず戻す。"""

import contextlib
import json
import os
import re
import subprocess
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from tools.jh.audit import run_audit
from tools.jh.repo import Repo
from tools.jh.views.today import _wrap_facts, ok_deadline

from .helpers import REPO_ROOT, cleanup, make_temp_root, read_bytes, run

NOW = "2026-07-13T09:00:00+09:00"
TODAY = "notes/todos/today.html"


@contextlib.contextmanager
def today_now(value):
    old = os.environ.get("JH_TODAY_NOW")
    if value is None:
        os.environ.pop("JH_TODAY_NOW", None)
    else:
        os.environ["JH_TODAY_NOW"] = value
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("JH_TODAY_NOW", None)
        else:
            os.environ["JH_TODAY_NOW"] = old


def build(root, now=NOW):
    with today_now(now):
        code, out, err = run(root, "build")
    assert code == 0, (out, err)
    return read_bytes(root, TODAY).decode("utf-8")


def empty_root():
    root = make_temp_root(with_fixtures=False)
    (root / "data").mkdir()
    return root


def write(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


class TestTodayParts(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()

    def tearDown(self):
        cleanup(self.root)

    def test_all_parts_present_with_fixture(self):
        html = build(self.root)
        for needle in ('class="pulse"', "⭐", "今日", 'class="pills"', 'class="good"', 'class="brief"',
                       'class="sec you"', 'class="card"', 'class="rows"', "この先14日", "気にしておくこと",
                       "会社ごとの今", "今週の AI", 'class="dots"'):
            with self.subTest(part=needle):
                self.assertIn(needle, html)

    def test_header_stamps_now(self):
        html = build(self.root)
        self.assertIn(f"<!-- now: {NOW} -->", html)

    def test_no_script_no_external(self):
        html = build(self.root)
        self.assertNotIn("<script", html)
        for bad in ("href=", "src=", "url(", "http://", "https://"):
            self.assertNotIn(bad, html)

    def test_deterministic(self):
        a = build(self.root)
        b = build(self.root)
        self.assertEqual(a, b)

    def test_pass_on_provided_now_reaches_r10(self):
        build(self.root, "2026-07-13T09:30:00+09:00")
        with today_now(None):
            findings, _c, _n = run_audit(Repo(self.root))
        self.assertEqual([f for f in findings if f.rule == "R10"], [])

    def test_bad_today_now_is_error_exit_1(self):
        with today_now("not-a-date"):
            code, _o, err = run(self.root, "build")
        self.assertEqual(code, 1)
        self.assertIn("JH_TODAY_NOW", err)

    def test_empty_today_now_is_unset(self):
        with today_now(""):
            code, _o, _e = run(self.root, "build")
        self.assertEqual(code, 0)
        self.assertIn("<!-- now: 2026-07-13T09:00:00+09:00 -->", read_bytes(self.root, TODAY).decode("utf-8"))

    def test_heartbeat_stale_boundary(self):
        ran = datetime.fromisoformat("2026-07-13T06:02:00+09:00")
        stale = (ran + timedelta(hours=25)).isoformat()
        fresh = (ran + timedelta(hours=23)).isoformat()
        self.assertIn("今朝の見回りが動いていません", build(self.root, stale))
        self.assertNotIn("今朝の見回りが動いていません", build(self.root, fresh))
        self.assertIn("に見回り済み", build(self.root, fresh))

    def test_ok_card_facts_only_exact_matches(self):
        html = build(self.root)
        self.assertEqual(html.count('class="fact"'), 2)  # facts 3つのうち、回答に一致した2つだけ
        self.assertNotIn("この文字列は回答に無い", html)

    def test_entries_file_never_gets_marks(self):
        entry = write(self.root, "companies/アルファ社/entries/es_v1.md", "回答 伝え漏れが月10件から2件に減りました\n")
        before = entry.read_text(encoding="utf-8")
        html = build(self.root)
        self.assertEqual(entry.read_text(encoding="utf-8"), before)
        self.assertNotIn("fact", before)
        self.assertIn('class="fact"', html)

    def test_overdue_ok_card_first(self):
        html = build(self.root, "2026-07-20T10:00:00+09:00")  # OK の締切（7/19 21:00）の後
        self.assertIn("OK の締切を過ぎています", html)
        first_card = html.index('class="card"')
        self.assertLess(first_card, html.index("OK の締切を過ぎています") + 1)
        head = html[first_card:html.index("OK の締切を過ぎています")]
        self.assertNotIn("ログインする", head)

    def test_unreadable_files_reported(self):
        write(self.root, "notes/todos/morning/2026-07-12.json", "{broken")
        write(self.root, "notes/todos/承認待ち/bad.md", "no frontmatter")
        html = build(self.root)
        self.assertIn("読めないファイル 2件", html)
        self.assertIn("bad.md", html)
        self.assertIn("2026-07-12.json", html)
        findings, _c, _n = run_audit(Repo(self.root))
        self.assertTrue(any(f.rule == "R1" and "bad.md" in f.message for f in findings))


class TestTodayEmpty(unittest.TestCase):
    def test_zero_state_messages(self):
        root = empty_root()
        try:
            html = build(root)
            for text in ("今朝のまとめはまだありません", "今日のあなたの番は終わりです。次の出番はまだありません",
                         "気にしておくことはありません", "今朝の見回りが動いていません",
                         "あなたの番<b>0</b>", "AI の番<b>0</b>", "会社の返事待ち<b>0</b>", "0社"):
                with self.subTest(text=text):
                    self.assertIn(text, html)
            self.assertNotIn('class="good"', html)
            self.assertNotIn('class="share"', html)
        finally:
            cleanup(root)

    def test_no_now_at_all(self):
        root = empty_root()
        try:
            html = build(root, None)
            self.assertIn("最後の見回りは不明です", html)
            self.assertIn("<h1>今日</h1></div>", html)
        finally:
            cleanup(root)


class TestTodayEscaping(unittest.TestCase):
    def test_ai_strings_are_escaped(self):
        root = make_temp_root()
        try:
            evil = "<script>alert(1)</script>&'\""
            payload = {
                "ran_at": "2026-07-13T06:02:00+09:00",
                "brief": [evil + " https://x"],
                "good_news": [{"company": "アルファ社", "text": evil, "sub": evil}],
                "practice": [{"company": "アルファ社", "when": "2026-07-15T10:00:00+09:00",
                              "title": evil, "question": evil, "es_points": [evil]}],
                "decide": [{"task_id": "beta-setsumeikai", "effort_you": evil, "effort_ai": evil,
                            "recommend": evil, "why": "https://x"}],
                "portal_failures": [{"company": evil, "reason": evil}],
            }
            write(root, "notes/todos/morning/2026-07-13.json", json.dumps(payload, ensure_ascii=False))
            write(root, "notes/todos/承認待ち/evil_es.md",
                  '---\ncompany: "<script>x</script>"\ntitle: "<script>t</script>"\nstatus: open\n'
                  'deadline: "2026-07-20"\nscore_note: "<script>n</script>"\n'
                  'facts:\n  - "<script>a&b</script>"\nasked:\n  - "<script>q</script>"\n---\n\n'
                  "## 設問（100字）\n\n```text\nこれは <script>a&b</script> を含む回答です。\n```\n")
            html = build(root)
            self.assertNotIn("<script", html)
            self.assertIn("&lt;script&gt;a&amp;b&lt;/script&gt;", html)
            for bad in ("href=", "src=", "url("):
                self.assertNotIn(bad, html)
        finally:
            cleanup(root)

    def test_say_lines_are_sanitized(self):
        root = make_temp_root()
        try:
            run(root, "task", "add", "--id", "q1", "--title", "`rm -rf`\n/exit 中身" + "あ" * 80,
                "--kind", "question", "--no-build")
            html = build(root)
            codes = re.findall(r"<code>(.*?)</code>", html)
            self.assertTrue(codes)
            for c in codes:
                self.assertNotIn("`", c)
                self.assertNotIn("\n", c)
                self.assertFalse(c.startswith(("/", "!")))
            self.assertTrue(any(c.endswith("に答える") and len(c) <= 60 + 4 for c in codes))
        finally:
            cleanup(root)


class TestTodayWeek(unittest.TestCase):
    def test_dots_capped_with_scale(self):
        root = make_temp_root()
        try:
            base = datetime.fromisoformat("2026-07-08T00:00:00+09:00")
            lines = []
            for i in range(1000):
                ts = (base + timedelta(seconds=i * 300)).isoformat()
                by = "human" if i < 5 else "agent"
                lines.append(json.dumps({"ts": ts, "company": "アルファ社", "type": "note",
                                         "payload": {}, "note": "n", "by": by}, ensure_ascii=False))
            path = root / "data" / "events" / "2026-07.jsonl"
            path.write_text(path.read_text(encoding="utf-8") + "\n".join(lines) + "\n", encoding="utf-8")
            html = build(root, "2026-07-13T12:00:00+09:00")
            section = html[html.index('class="dots"'):html.index('class="stats"')]
            dots = len(re.findall(r"<i(?: class=\"m\")?></i>", section))
            self.assertLessEqual(dots, 400)
            self.assertIn("1点＝3件", html)
            self.assertIn("のうち、私が書いたのは <em>5件</em>", html)
            self.assertEqual(section.count('class="m"'), 2)  # ceil(5/3)
        finally:
            cleanup(root)


class TestOkDeadline(unittest.TestCase):
    def test_date_only_is_previous_day_2100(self):
        self.assertEqual(ok_deadline("2027-01-15").isoformat(), "2027-01-14T21:00:00+09:00")

    def test_timed_is_24h_before(self):
        self.assertEqual(ok_deadline("2027-01-15T10:00:00+09:00").isoformat(), "2027-01-14T10:00:00+09:00")

    def test_unreadable_is_none(self):
        self.assertIsNone(ok_deadline("来週"))


class TestMorningCli(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root()
        self.stdin = sys.stdin

    def tearDown(self):
        sys.stdin = self.stdin
        cleanup(self.root)

    def _file(self, text):
        return write(self.root, "in.json", text)

    def _morning_files(self):
        d = self.root / "notes" / "todos" / "morning"
        return sorted(p.name for p in d.glob("????-??-??.json")) if d.exists() else []

    def test_broken_json_exit_2_no_write(self):
        before = self._morning_files()
        code, _o, err = run(self.root, "morning", "--from", str(self._file("{nope")))
        self.assertEqual(code, 2, err)
        self.assertEqual(self._morning_files(), before)

    def test_missing_ran_at_exit_2(self):
        before = self._morning_files()
        code, _o, _e = run(self.root, "morning", "--from", str(self._file('{"brief": ["a"]}')))
        self.assertEqual(code, 2)
        self.assertEqual(self._morning_files(), before)

    def test_valid_written_to_date_file_and_overwritten(self):
        f = self._file('{"ran_at": "2026-07-20T06:00:00+09:00", "mails_read": 3, "brief": ["' + "あ" * 100 + '"]}')
        code, _o, err = run(self.root, "morning", "--from", str(f), "--no-build")
        self.assertEqual(code, 0, err)
        self.assertIn("2026-07-20.json", self._morning_files())
        data = json.loads((self.root / "notes/todos/morning/2026-07-20.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["brief"][0]), 80)
        f = self._file('{"ran_at": "2026-07-20T07:00:00+09:00"}')
        run(self.root, "morning", "--from", str(f), "--no-build")
        data = json.loads((self.root / "notes/todos/morning/2026-07-20.json").read_text(encoding="utf-8"))
        self.assertEqual(data["ran_at"], "2026-07-20T07:00:00+09:00")

    def test_stdin_tty_exit_2(self):
        class Tty:
            def isatty(self):
                return True

            def read(self):
                return ""

        sys.stdin = Tty()
        code, _o, _e = run(self.root, "morning", "--from", "-")
        self.assertEqual(code, 2)

    def test_stdin_ok_and_unknown_company_warns(self):
        import io
        sys.stdin = io.StringIO('{"ran_at": "2026-07-21T06:00:00+09:00", "good_news": [{"company": "ない会社", "text": "x"}]}')
        code, _o, err = run(self.root, "morning", "--from", "-", "--no-build")
        self.assertEqual(code, 0, err)
        self.assertIn("ない会社", err)

    def test_owner_validation(self):
        code, _o, _e = run(self.root, "task", "add", "--id", "o1", "--title", "t", "--owner", "you", "--no-build")
        self.assertEqual(code, 0)
        code, _o, _e = run(self.root, "task", "set", "o1", "owner=nobody", "--no-build")
        self.assertEqual(code, 2)

    def test_owner_you_goes_to_your_turn(self):
        run(self.root, "task", "add", "--id", "o2", "--title", "自分で電話する", "--owner", "you", "--no-build")
        html = build(self.root)
        self.assertIn("自分で電話する", html[html.index('class="sec you"'):html.index('class="rows"')])


class TestIcloudCopy(unittest.TestCase):
    def setUp(self):
        self.root = make_temp_root(with_fixtures=False)
        (self.root / "bin").mkdir()
        script = (REPO_ROOT / "bin" / "icloud-copy").read_text(encoding="utf-8")
        (self.root / "bin" / "icloud-copy").write_text(script, encoding="utf-8")
        os.chmod(self.root / "bin" / "icloud-copy", 0o755)
        write(self.root, "notes/todos/today.html", "<html>today</html>")
        self.home = self.root / "home"
        self.home.mkdir()
        self.cloud = self.home / "Library" / "Mobile Documents" / "com~apple~CloudDocs"

    def tearDown(self):
        cleanup(self.root)

    def _run(self, extra_env=None):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home)}
        env.update(extra_env or {})
        return subprocess.run(["bash", str(self.root / "bin" / "icloud-copy")], env=env,
                              capture_output=True, text=True)

    def test_copies_when_cloud_exists(self):
        self.cloud.mkdir(parents=True)
        r = self._run()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.cloud / "AI就活" / "today.html").read_text(encoding="utf-8"), "<html>today</html>")
        self.assertFalse((self.cloud / "AI就活" / ".today.html.tmp").exists())

    def test_disabled_by_env(self):
        self.cloud.mkdir(parents=True)
        r = self._run({"JH_ICLOUD_COPY": "0"})
        self.assertEqual(r.returncode, 0)
        self.assertFalse((self.cloud / "AI就活").exists())

    def test_no_cloud_is_noop(self):
        r = self._run()
        self.assertEqual(r.returncode, 0)
        self.assertFalse(self.cloud.exists())

    def test_symlink_destination_refused(self):
        self.cloud.mkdir(parents=True)
        target = self.home / "elsewhere"
        target.mkdir()
        os.symlink(target, self.cloud / "AI就活")
        r = self._run()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(list(target.iterdir()), [])



def co(cid, name=None, lane="active", tier="○", stage="情報収集", deadlines="", documents="", extra=""):
    text = (f"id: {cid}\nname: {name or cid}\ncluster: 3\ntier: '{tier}'\n"
            "axes: {w: 3, f: 3, m: 3, e: 3, r: 3}\n"
            f"lane: {lane}\nstage: {stage}\n")
    if deadlines:
        text += f"deadlines:\n{deadlines}\n"
    if documents:
        text += f"documents:\n{documents}\n"
    return text + extra


def columns(html):
    """会社ごとの今の列 → {列名: [会社名...]}"""
    out = {}
    for m in re.finditer(r'<div class="col"><h4>(.*?)</h4>(.*?)(?=<div class="col">|</div><details|</div>\n?<div class="sec">|$)', html, re.S):
        out[m.group(1)] = re.findall(r"<b>(.*?)</b>", m.group(2))
    return out


class TestTodayRules(unittest.TestCase):
    def setUp(self):
        self.root = empty_root()

    def tearDown(self):
        cleanup(self.root)

    def test_date_only_interview_goes_to_72h_not_practice(self):
        write(self.root, "data/companies/甲.yaml",
              co("甲", deadlines='- {date: "2026-07-14", label: 面接の日程返信, kind: interview}'))
        html = build(self.root, "2026-07-13T09:00:00+09:00")
        self.assertNotIn("練習する", html)
        self.assertIn("72時間以内の締切が1件", html)
        self.assertIn("1件は AI が見張り中", html)

    def test_72h_breakdown(self):
        write(self.root, "data/companies/下書き.yaml",
              co("下書き", deadlines='- {date: "2026-07-14", label: ES締切, kind: es}'))
        write(self.root, "data/companies/面接.yaml",
              co("面接", deadlines='- {date: "2026-07-14T14:00:00+09:00", label: 二次面接, kind: interview}'))
        write(self.root, "data/companies/見張り.yaml",
              co("見張り", deadlines='- {date: "2026-07-15", label: 説明会, kind: event}'))
        write(self.root, "notes/todos/承認待ち/draft_es_001.md",
              '---\ncompany_id: 下書き\ntitle: ES\nstatus: open\ndeadline: "2026-07-14"\n---\n\n'
              "## 設問（100字）\n\n```text\n回答\n```\n")
        html = build(self.root, "2026-07-13T09:00:00+09:00")
        self.assertIn("72時間以内の締切が3件", html)
        self.assertIn("1件は AI が下書き済み（あなたの OK 待ち）。1件はあなたの番。1件は AI が見張り中。", html)

    def test_company_columns(self):
        docs_sub = '- {type: ES, question: q, submitted: "2026-07-01", result: 待ち}'
        write(self.root, "data/companies/閉.yaml", co("閉", lane="done", documents=docs_sub))
        write(self.root, "data/companies/見送り.yaml", co("見送り", tier="✕"))
        write(self.root, "data/companies/内定社.yaml",
              co("内定社", documents='- {type: ES, question: q, submitted: "2026-07-01", result: 内定}'))
        write(self.root, "data/companies/面接社.yaml", co("面接社", stage="一次面接"))
        write(self.root, "data/companies/応募社.yaml", co("応募社", documents=docs_sub))
        write(self.root, "data/companies/収集社.yaml", co("収集社"))
        write(self.root, "data/companies/冬社.yaml", co("冬社", lane="winter"))
        write(self.root, "data/companies/秋社.yaml", co("秋社", lane="autumn"))
        html = build(self.root, "2026-07-13T09:00:00+09:00")
        cols = columns(html)
        self.assertEqual(cols["内定"], ["内定社"])
        self.assertEqual(cols["面接"], ["面接社"])
        self.assertEqual(cols["応募済み"], ["応募社"])
        self.assertEqual(cols["情報収集"], ["収集社"])
        self.assertNotIn("冬社", html)
        self.assertNotIn("秋社", html)
        self.assertIn("閉じた扉 2社", html)
        for name in ("閉", "見送り"):
            self.assertIn(f"<b>{name}</b>", html[html.index("閉じた扉"):])

    def test_week_human_dots_spread(self):
        write(self.root, "data/companies/甲.yaml", co("甲"))
        base = datetime.fromisoformat("2026-07-08T00:00:00+09:00")
        lines = []
        for i in range(1000):
            by = "human" if i % 125 == 0 else "agent"  # 8件
            lines.append(json.dumps({"ts": (base + timedelta(seconds=i * 300)).isoformat(), "company": "甲",
                                     "type": "note", "payload": {}, "by": by}))
        write(self.root, "data/events/2026-07.jsonl", "\n".join(lines) + "\n")
        html = build(self.root, "2026-07-13T12:00:00+09:00")
        section = html[html.index('class="dots"'):html.index('class="stats"')]
        items = re.findall(r"<i(?: class=\"m\")?></i>", section)
        self.assertLessEqual(len(items), 400)
        human = [i for i, x in enumerate(items) if "class" in x]
        self.assertEqual(len(human), 3)  # ceil(8/3)
        self.assertGreater(human[-1] - human[0], len(items) // 2)  # 散らばっている
        self.assertEqual(len(set(human)), 3)

    def test_overlapping_facts_longest_first_non_overlapping(self):
        answer = "私は伝え漏れが月10件から2件に減りました。月10件は大きいです。"
        html, n = _wrap_facts(answer, ["月10件", "伝え漏れが月10件", "2件", "月10件"])
        # 長い「伝え漏れが月10件」が先に包まれ、重なる最初の「月10件」は包まれない。
        # 2つ目の「月10件」と「2件」は別の所なので包まれる。
        self.assertEqual(n, 3)
        self.assertIn('<span class="fact">伝え漏れが月10件</span>', html)
        self.assertEqual(html.count('class="fact"'), 3)
        self.assertNotIn('<span class="fact"><span', html)
        self.assertEqual(re.sub(r"<[^>]+>|本当？", "", html), answer)


class TestSayParts(unittest.TestCase):
    def test_unmatched_card_company_never_reaches_say(self):
        root = make_temp_root()
        try:
            write(root, "notes/todos/承認待ち/evil-card_es.md",
                  '---\ncompany_id: ない会社\ncompany: "`rm -rf ~`\\n/exit !ls 悪い会社"\n'
                  'title: ES\nstatus: open\ndeadline: "2026-07-20"\n---\n\n'
                  "## 設問（100字）\n\n```text\n回答\n```\n")
            html = build(root)
            codes = re.findall(r"<code>(.*?)</code>", html)
            ok = [c for c in codes if "は OK" in c and "evil" in c]
            self.assertEqual(ok, ["evil-card_esの ES は OK"])
            for c in codes:
                for bad in ("`", "/", "!", "\n", "~"):
                    self.assertNotIn(bad, c)
                self.assertFalse(c.startswith(" "))
            self.assertNotIn("悪い会社の ES は OK", html)
        finally:
            cleanup(root)


class TestSweepSh(unittest.TestCase):
    def test_claude_failure_still_builds_and_copies_and_exits_with_claude_code(self):
        root = make_temp_root(with_fixtures=False)
        try:
            (root / "bin").mkdir()
            script = (REPO_ROOT / "bin" / "sweep.sh").read_text(encoding="utf-8")
            fake = root / "fakebin"
            fake.mkdir()
            script = script.replace("〔claude のあるフォルダ〕", str(fake))
            for name, text in (("sweep.sh", script),
                               ("icloud-copy", (REPO_ROOT / "bin" / "icloud-copy").read_text(encoding="utf-8")),
                               ("deadline-alert", "#!/bin/bash\necho alert\n"),
                               ("jh", '#!/bin/bash\necho "$JH_TODAY_NOW" > "$(dirname "$0")/../built.txt"\n'
                                      'mkdir -p "$(dirname "$0")/../notes/todos"\n'
                                      'echo built > "$(dirname "$0")/../notes/todos/today.html"\n')):
                write(root, f"bin/{name}", text)
                os.chmod(root / "bin" / name, 0o755)
            write(root, "fakebin/claude", "#!/bin/bash\nexit 3\n")
            os.chmod(fake / "claude", 0o755)
            write(root, "prompts/sweep.md", "prompt")
            home = root / "home"
            cloud = home / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
            cloud.mkdir(parents=True)
            env = {"PATH": f"{fake}:{os.environ['PATH']}", "HOME": str(home)}
            r = subprocess.run(["bash", str(root / "bin" / "sweep.sh")], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 3, r.stderr)
            self.assertTrue((root / "built.txt").exists(), "build が走っていない")
            self.assertRegex((root / "built.txt").read_text().strip(), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$")
            self.assertEqual((cloud / "AI就活" / "today.html").read_text().strip(), "built")
        finally:
            cleanup(root)

if __name__ == "__main__":
    unittest.main()
