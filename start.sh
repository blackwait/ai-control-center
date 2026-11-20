#!/bin/bash
# author: duanwei
# 一键启动本地 AI 配置管理台
cd "$(dirname "$0")" || exit 1
exec python3 server.py --port "${1:-8420}" --open
