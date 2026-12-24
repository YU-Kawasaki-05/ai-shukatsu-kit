#!/usr/bin/env python3
"""面接の準備シート（1枚の HTML）を組み立てる。標準ライブラリだけで動く。

中身（<section class="ch" id="c0" data-short="…"> の並び）を、枠 assets/shell.html に流し込む。

例:
  python3 -I .agents/skills/interview-prep/scripts/build.py \
    --content build/alpha_content.html \
    --out "companies/株式会社アルファ/interviews/一次面接_準備シート.html" \
    --title "株式会社アルファ 一次面接" --h1 "株式会社アルファ 一次面接" \
    --meta "2027-01-27 14:00〜 約30分・オンライン" --prefix alpha
"""
import argparse
import datetime
import json
import pathlib
import re
import sys

here = pathlib.Path(__file__).resolve().parent.parent

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--content', required=True, help='中身の HTML（章 section の並び）')
ap.add_argument('--out', required=True, help='出力先。親フォルダは自動で作る')
ap.add_argument('--title', required=True, help='<title>（タブの名前）')
ap.add_argument('--h1', required=True, help='上の帯の見出し')
ap.add_argument('--meta', required=True, help='上の帯の小さい字（日時・形式）')
ap.add_argument('--prefix', required=True, help='ブラウザの記憶（やったチェック・明るさ）の接頭辞。会社ごとに変える。英数字とハイフンだけ')
ap.add_argument('--acc', default='#2e1a73', help='濃い色（見出し・ボタン）')
ap.add_argument('--acc2', default='#ffe600', help='帯の差し色')
ap.add_argument('--soft', default='#eef0ff', help='acc のごく薄い色')
ap.add_argument('--words', help='お題ガチャの単語（空白区切りのファイル）。無ければガチャは動かない')
ap.add_argument('--date', default=datetime.date.today().isoformat())
a = ap.parse_args()

if not re.fullmatch(r'[A-Za-z0-9-]+', a.prefix):
    sys.exit('--prefix は英数字とハイフンだけ')
for name in ('acc', 'acc2', 'soft'):
    if not re.fullmatch(r'#[0-9A-Fa-f]{3,8}', getattr(a, name)):
        sys.exit(f'--{name} は #rrggbb の形で')

shell = (here / 'assets' / 'shell.html').read_text(encoding='utf-8')
main = pathlib.Path(a.content).read_text(encoding='utf-8')
words = pathlib.Path(a.words).read_text(encoding='utf-8').split() if a.words else []

# 一度に置き換える。中身（MAIN）に {{…}} が入っていても、再び置き換えない
vals = {'TITLE': a.title, 'H1': a.h1, 'META': a.meta, 'PREFIX': a.prefix, 'ACC': a.acc,
        'ACC2': a.acc2, 'SOFT': a.soft, 'DATE': a.date,
        'WORDS': json.dumps(words, ensure_ascii=False).replace('</', '<\\/'), 'MAIN': main}
shell = re.sub(r'\{\{(\w+)\}\}', lambda m: vals.get(m.group(1), m.group(0)), shell)

left = [t for t in ('{{TITLE}}', '{{MAIN}}', '{{ACC2}}', '{{H1}}', '{{PREFIX}}') if t in shell]
if left:
    sys.exit(f'置き換え漏れ: {left}')
n = len(re.findall(r'<section class="ch"', main))
if not n:
    sys.exit('中身に <section class="ch" id="c0" data-short="…"> が1つも無い')

out = pathlib.Path(a.out)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(shell, encoding='utf-8')
print(f'{out}  章 {n}  {len(shell) // 1024}KB  お題 {len(words)}語')
# 枠（shell）の JS にも〔 が入るので、中身（main）だけを数える
blank = main.count('〔')
if blank:
    print(f'警告: 書き込んでいない〔 〕が {blank} か所残っています。本番の前に埋めてください', file=sys.stderr)
