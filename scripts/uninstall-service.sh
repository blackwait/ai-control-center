#!/bin/bash
# author: duanwei
PLIST="$HOME/Library/LaunchAgents/com.duanwei.ai-control-center.plist"
launchctl unload "$PLIST" 2>/dev/null || true
if [ -f "$PLIST" ]; then
  rm "$PLIST"
fi
echo "已卸载 AI 控制台服务"
