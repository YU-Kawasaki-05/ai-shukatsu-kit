#!/usr/bin/env bash
# 専用の Chrome を、リモートデバッグ（CDP）つきで起動する。
# tools/portal_login_shared.py や、ブラウザ操作の MCP が、この1つの Chrome に相乗りして使う。
#
# 守ること:
#   - ふだん使いのプロファイルとは分離した、専用のプロファイルで起動する
#     （ログイン情報を共有しない・ふだんのタブに影響しない）。
#   - デバッグポートが開いている間は、同じパソコンのどのプログラムからでもこのブラウザを操作できる。
#     待ち受けは 127.0.0.1（このパソコンの中）だけにする。使うときだけ開いて、終わったら閉じる。
#   - ふだん使いのブラウザでは開かない。
set -euo pipefail

PROFILE_DIR="${JOB_HUNT_CHROME_PROFILE:-$HOME/.job-hunt-chrome}"   # 〔専用プロファイルの置き場。自分の環境に合わせてよい〕
PORT="${JOB_HUNT_CHROME_PORT:-9222}"
CHROME_BIN="${JOB_HUNT_CHROME_BIN:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"   # 〔Mac 以外はここを直す〕

if [[ ! -x "$CHROME_BIN" ]]; then
  echo "error: Chrome not found at $CHROME_BIN" >&2
  exit 1
fi

if lsof -i ":${PORT}" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "既に127.0.0.1:${PORT}で何かがLISTENしています。"
  echo "既存のChromeプロセスをそのまま使うか、用途が違うなら先に止めてください。"
  exit 1
fi

mkdir -p "$PROFILE_DIR"
chmod 700 "$PROFILE_DIR"
echo "起動: $PROFILE_DIR を使う専用Chromeを 127.0.0.1:${PORT} でCDP待受"
echo "終わったら、このChromeを閉じてください（ポートを開いたままにしない）。"
echo "接続設定の例:"
echo "  chrome-devtools-mcp: --browserUrl http://127.0.0.1:${PORT}"
echo "  playwright-mcp:      --cdp-endpoint http://127.0.0.1:${PORT}"
exec "$CHROME_BIN" \
  --remote-debugging-port="${PORT}" \
  --remote-debugging-address=127.0.0.1 \
  --user-data-dir="$PROFILE_DIR" \
  --no-first-run \
  --no-default-browser-check
