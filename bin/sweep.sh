#!/bin/bash
# 毎朝の見回り。launchd（launchd/local.shukatsu.sweep.plist）から呼ぶ。手で動かしてもよい。
set -euo pipefail

cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# claude の場所が見つからないと止まるので、PATH を足す（場所は `which claude` で確かめる）
export PATH="〔claude のあるフォルダ〕:$PATH"

mkdir -p notes
# 警告は AI に頼まず、スクリプトで先に出しておく
bin/deadline-alert > "notes/alert_$(date +%F).txt" 2>&1 || true

# today.html の「今」。画面の中では時計を使わないので、ここで1回だけ渡す（2027-01-12T06:02:00+09:00 の形）
JH_TODAY_NOW="$(date +%Y-%m-%dT%H:%M:%S%z | sed -E 's/([+-][0-9]{2})([0-9]{2})$/\1:\2/')"
export JH_TODAY_NOW

# claude が失敗しても、画面の作り直しと写しは必ず走らせる（失敗は最後の終了コードで伝える）
claude_status=0
# メールの道具は、読むものだけを許可し、送るものは禁止する
claude -p "$(cat prompts/sweep.md)" \
  --allowedTools "Read" "Write" "Edit" "Bash(bin/jh:*)" "〔Gmail の検索と読み取りの道具〕" \
  --disallowedTools "〔Gmail の送信・返信・転送・下書き・削除の道具〕" || claude_status=$?

build_status=0
bin/jh build || build_status=$?

# iPhone の「ファイル」アプリで読めるよう iCloud Drive に写す。失敗しても止めない
bin/icloud-copy || echo "警告: iCloud Drive への写しに失敗しました（見回りは続けます）" >&2

if [ "$claude_status" -ne 0 ]; then
  exit "$claude_status"
fi
exit "$build_status"
