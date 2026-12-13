"""画面の要素を一覧する処理（portal_read の COLLECT_JS・READ_EL_JS）が、入力欄の値を返さないことのテスト。

ブラウザの自動入力が、別のサイトの ID・パスワードを入力欄に入れてしまうことがある。
一覧の結果に入力欄の値が載ると、その値がツールの出力・会話・保存ファイルに漏れる。
そこで次の2つを守る（どちらか1つが崩れても、もう1つで止まるようにしてある）。

1. 集める対象は a・button・input[type=button|submit|image] だけ。テキスト・メール・パスワード・電話・数値・検索の
   入力欄、textarea、select は集めない。
2. `value` を文言として読むのは、input の type が button・submit・image・reset のときだけ。

本物のブラウザは起動しない。node（無ければこのテストはスキップ）で、JS を最小限の偽の DOM に対して実行する。
偽の DOM のセレクタ判定は `tag` と `tag[type=x]` の形だけを扱う。
"""

import json
import shutil
import subprocess
import unittest

from tools.portal_read import COLLECT_JS, READ_EL_JS

NODE = shutil.which("node")

HARNESS = r"""
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
globalThis.location = { href: 'https://example.test/top' };
const body = { tagName: 'BODY' };
function mk(spec) {
  const attrs = Object.assign({}, spec.attrs || {});
  const e = {
    tagName: spec.tag.toUpperCase(),
    innerText: spec.innerText || '',
    value: spec.value === undefined ? '' : spec.value,
    parentElement: body,
    href: attrs.href ? new URL(attrs.href, 'https://example.test/').href : '',
    id: attrs.id || '',
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return k in attrs ? attrs[k] : null; },
    getBoundingClientRect() { return { width: 10, height: 10 }; },
    closest() { return null; },
  };
  return e;
}
const els = input.elements.map(mk);
function matches(e, piece) {
  const m = piece.trim().match(/^([a-z]+)(?:\[type=([a-z]+)\])?$/);
  if (!m) throw new Error('fake DOM は ' + piece + ' を扱えない');
  if (e.tagName.toLowerCase() !== m[1]) return false;
  if (m[2]) return (e.getAttribute('type') || '').toLowerCase() === m[2];
  return true;
}
globalThis.document = {
  body,
  forms: [],
  querySelectorAll(sel) { const parts = sel.split(','); return els.filter(e => parts.some(p => matches(e, p))); },
  getElementById() { return null; },
  querySelector() { return null; },
};
const fn = eval('(' + input.js + ')');
let result;
if (input.mode === 'each') { result = els.map(e => fn(e)); }
else { result = fn(); }
console.log(JSON.stringify(result));
"""

PW, TXT, MAIL, AREA, SEL = ("pw-secret-VALUE", "text-secret-VALUE", "mail-secret@VALUE.test",
                            "area-secret-VALUE", "select-secret-VALUE")

ELEMENTS = [
    {"tag": "input", "attrs": {"type": "password", "name": "pw"}, "value": PW},
    {"tag": "input", "attrs": {"type": "text", "name": "uid"}, "value": TXT},
    {"tag": "input", "attrs": {"type": "email", "name": "mail"}, "value": MAIL},
    {"tag": "input", "attrs": {"type": "tel", "name": "tel"}, "value": TXT},
    {"tag": "input", "attrs": {"type": "number", "name": "n"}, "value": TXT},
    {"tag": "input", "attrs": {"type": "search", "name": "q"}, "value": TXT},
    {"tag": "input", "attrs": {"name": "no-type"}, "value": TXT},
    {"tag": "textarea", "attrs": {"name": "memo"}, "value": AREA},
    {"tag": "select", "attrs": {"name": "kubun"}, "value": SEL},
    {"tag": "a", "attrs": {"href": "/message/index"}, "innerText": "メッセージ一覧"},
    {"tag": "button", "innerText": "戻る"},
    {"tag": "input", "attrs": {"type": "button"}, "value": "選考状況を見る"},
    {"tag": "input", "attrs": {"type": "submit"}, "value": "送信"},
    {"tag": "input", "attrs": {"type": "image", "alt": "画像ボタン"}, "value": ""},
]
SECRETS = (PW, TXT, MAIL, AREA, SEL)


def run_js(js, mode, elements=ELEMENTS):
    payload = json.dumps({"js": js, "mode": mode, "elements": elements})
    done = subprocess.run([NODE, "-e", HARNESS], input=payload, capture_output=True, text=True, timeout=30)
    if done.returncode != 0:
        raise AssertionError("node の実行に失敗: " + done.stderr[-500:])
    return json.loads(done.stdout)


@unittest.skipUnless(NODE, "node が無いのでスキップ")
class TestNoInputValuesReturned(unittest.TestCase):
    def test_collect_returns_no_input_values(self):
        got = run_js(COLLECT_JS, "once")
        blob = json.dumps(got, ensure_ascii=False)
        for secret in SECRETS:
            self.assertNotIn(secret, blob, "一覧の結果に入力欄の値が載っている")

    def test_collect_lists_only_button_like_elements(self):
        got = run_js(COLLECT_JS, "once")
        kinds = {(t["tag"], t["type"]) for t in got["targets"]}
        self.assertEqual({("a", ""), ("button", ""), ("input", "button"), ("input", "submit"),
                          ("input", "image")}, kinds)

    def test_button_labels_are_still_read_from_value(self):
        got = run_js(COLLECT_JS, "once")
        texts = {t["text"] for t in got["targets"]}
        self.assertIn("選考状況を見る", texts, "input[type=button] の value は表示文字として読む")
        self.assertIn("送信", texts)
        self.assertIn("画像ボタン", texts)

    def test_even_if_the_selector_were_broadened_the_value_guard_stops_leaks(self):
        """集める対象に入力欄が混ざっても（セレクタを広げる変更が入っても）、value は返さない。"""
        broad = COLLECT_JS.replace("'a, button, input[type=button], input[type=submit], input[type=image]'",
                                   "'a, button, input, textarea, select'")
        self.assertNotEqual(broad, COLLECT_JS, "セレクタの置換が効いていない（COLLECT_JS の書き方が変わった）")
        got = run_js(broad, "once")
        blob = json.dumps(got, ensure_ascii=False)
        for secret in SECRETS:
            self.assertNotIn(secret, blob)
        self.assertGreater(len(got["targets"]), 5, "広げたセレクタが効いていない")

    def test_read_el_returns_no_values_for_input_fields(self):
        got = run_js(READ_EL_JS, "each")
        blob = json.dumps(got, ensure_ascii=False)
        for secret in SECRETS:
            self.assertNotIn(secret, blob)

    def test_read_el_still_reads_button_value(self):
        got = run_js(READ_EL_JS, "each")
        self.assertIn("選考状況を見る", [g["text"] for g in got])

    def test_read_el_reads_value_only_for_button_types(self):
        for typ, want in (("button", "ラベル"), ("submit", "ラベル"), ("image", "ラベル"), ("reset", "ラベル"),
                          ("text", ""), ("password", ""), ("email", ""), ("tel", ""), ("number", ""),
                          ("search", ""), ("hidden", ""), ("", "")):
            with self.subTest(type=typ):
                attrs = {"type": typ} if typ else {}
                got = run_js(READ_EL_JS, "each", [{"tag": "input", "attrs": attrs, "value": "ラベル"}])
                self.assertEqual(want, got[0]["text"])


class TestStaticGuards(unittest.TestCase):
    """node が無い環境でも効く、ソース上の確認。"""

    def test_selector_has_no_text_inputs(self):
        for bad in ("type=text", "type=password", "type=email", "textarea", "select", "type=tel", "type=number",
                    "type=search"):
            self.assertNotIn(bad, COLLECT_JS.split("const sel =")[1].split(";")[0])

    def test_value_is_only_read_under_the_button_type_guard(self):
        for js in (COLLECT_JS, READ_EL_JS):
            self.assertIn("'reset'", js)
            self.assertNotIn("e.value ||", js, "value を無条件に文言へ使っている")


if __name__ == "__main__":
    unittest.main()
