"""portal_check.py の引数解釈事故の回帰テスト。

## 事故の再現条件
`tools/portal_check.py` が `sys.argv[1]` を無検証で出力先ディレクトリとして使っていると、
使い方を確認するつもりで打った

    .venv/bin/python tools/portal_check.py --help

が、`--help` という名前のディレクトリを作成したうえで（`out.mkdir(parents=True,
exist_ok=True)`）、`sys.argv[2:]` が空のため `keys` が PORTALS 全件にフォール
バックし、**ヘルプを見せるどころか全社ログインを実行してしまう**。

## このテストが守るもの
argparse化した `parse_args()` により、
1. `-h`/`--help` はヘルプを表示して即終了する（ディレクトリ作成・ログイン試行なし）
2. `-`始まりの未知の引数は「unrecognized arguments」として弾かれる
   （positional の出力先ディレクトリとして解釈されない）
3. 通常の呼び出し（出力先ディレクトリ [キー...]）は従来どおり動く
ことを、ユニット（`parse_args`直接呼び出し）とプロセス起動（実際の
`--help` 引数での起動→カレントディレクトリにゴミが残らないこと）の両方で確認する。
"""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.portal_check import parse_args

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "portal_check.py"


class TestParseArgsUnit(unittest.TestCase):
    """parse_args() 単体（サブプロセスなし・高速）。"""

    def test_help_exits_cleanly_without_touching_positionals(self):
        with self.assertRaises(SystemExit) as ctx:
            parse_args(["--help"])
        self.assertEqual(ctx.exception.code, 0)

    def test_h_shorthand_also_exits_cleanly(self):
        with self.assertRaises(SystemExit) as ctx:
            parse_args(["-h"])
        self.assertEqual(ctx.exception.code, 0)

    def test_unknown_flag_is_rejected_not_treated_as_out_dir(self):
        with self.assertRaises(SystemExit) as ctx:
            parse_args(["--evil"])
        # argparseの使い方誤りは終了コード2（0や1と紛れず「引数エラー」と判別できる）
        self.assertEqual(ctx.exception.code, 2)

    def test_dash_prefixed_out_dir_is_rejected_even_if_argparse_let_it_through(self):
        # build_arg_parser側の防御に加えて、parse_args内の明示チェックも
        # 単体で確認する（"出力先が'-'で始まるなら異常として弾く"の直接テスト）。
        with self.assertRaises(SystemExit) as ctx:
            parse_args(["-", "alpha"])
        self.assertEqual(ctx.exception.code, 2)

    def test_normal_invocation_still_works(self):
        args = parse_args(["/tmp/portal_example", "alpha", "beta"])
        self.assertEqual(args.out_dir, "/tmp/portal_example")
        self.assertEqual(args.keys, ["alpha", "beta"])

    def test_omitted_out_dir_defaults_and_keys_defaults_to_empty(self):
        # main() 側で `args.keys or list(PORTALS)` に展開される前の生の値を確認する。
        args = parse_args([])
        self.assertEqual(args.out_dir, "/tmp/portal")
        self.assertEqual(args.keys, [])


class TestHelpDoesNotCreateGarbageDir(unittest.TestCase):
    """実プロセス起動での再現テスト。

    事故がそのまま再発するなら、この一時ディレクトリの中に
    ``--help`` という名前のディレクトリが生成される。
    """

    def _run(self, args):
        env = dict(os.environ)
        # スクリプトは `from tools.scrub_util import ...` のように
        # リポジトリをパッケージルートとして import するため、サブプロセスにも
        # 相対import解決用のPYTHONPATHを渡す（元の事故もこの形の実行で起きた）。
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + existing if existing else "")
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, str(SCRIPT), *args],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            leftover = sorted(p.name for p in Path(tmp).iterdir())
            return result, leftover

    def test_help_flag_creates_no_directory_and_exits_zero(self):
        result, leftover = self._run(["--help"])
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertNotIn("--help", leftover)
        self.assertEqual(leftover, [], f"想定外の残留物: {leftover}")
        self.assertIn("usage:", result.stdout)

    def test_h_shorthand_creates_no_directory_and_exits_zero(self):
        result, leftover = self._run(["-h"])
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertEqual(leftover, [], f"想定外の残留物: {leftover}")

    def test_unknown_flag_creates_no_directory_and_exits_nonzero(self):
        result, leftover = self._run(["--not-a-real-flag"])
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("--not-a-real-flag", leftover)
        self.assertEqual(leftover, [], f"想定外の残留物: {leftover}")


if __name__ == "__main__":
    unittest.main()
