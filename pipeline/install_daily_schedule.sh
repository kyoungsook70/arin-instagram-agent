#!/usr/bin/env bash
set -euo pipefail

# 매일 오전 08:13 KST에 김작가 × 아린이 데일리 준비 파이프라인(검토 대기 모드)을
# macOS launchd로 자동 실행 등록/해제하는 스크립트입니다.
# 정각(00분) 대신 08:13으로 설정해 자연스러운 패턴을 유지합니다.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PLIST_ID="com.nexgen.arin.daily"
PLIST_PATH="$HOME/Library/LaunchAgents/${PLIST_ID}.plist"
LOG_DIR="$PROJECT_ROOT/daily_runs/logs"

ACTION="${1:-status}"

case "$ACTION" in
  install)
    mkdir -p "$HOME/Library/LaunchAgents" "$LOG_DIR"
    cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${PLIST_ID}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>${PROJECT_ROOT}/pipeline/run_daily.py</string>
  </array>
  <key>WorkingDirectory</key>
  <string>${PROJECT_ROOT}</string>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>8</integer>
    <key>Minute</key>
    <integer>13</integer>
  </dict>
  <key>StandardOutPath</key>
  <string>${LOG_DIR}/daily_stdout.log</string>
  <key>StandardErrorPath</key>
  <string>${LOG_DIR}/daily_stderr.log</string>
</dict>
</plist>
EOF
    launchctl unload "$PLIST_PATH" 2>/dev/null || true
    launchctl load "$PLIST_PATH"
    echo "✅ 매일 오전 08:13 자동 실행 등록 완료: $PLIST_PATH"
    ;;
  uninstall)
    launchctl unload "$PLIST_PATH" 2>/dev/null || true
    rm -f "$PLIST_PATH"
    echo "🗑️ 자동 실행 해제 완료: $PLIST_ID"
    ;;
  status)
    if [ -f "$PLIST_PATH" ]; then
      echo "등록됨: $PLIST_PATH"
      launchctl list | grep "$PLIST_ID" || echo "(대기 중)"
    else
      echo "미등록 상태입니다. 등록하려면: bash pipeline/install_daily_schedule.sh install"
    fi
    ;;
  *)
    echo "사용법: bash pipeline/install_daily_schedule.sh [install|uninstall|status]"
    exit 1
    ;;
esac
