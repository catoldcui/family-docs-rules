#!/bin/bash
# 跑全部测试；日志写到仓库 .tmp/，末行是 exit=<退出码>。
set -u
cd "$(dirname "$0")/.."
mkdir -p .tmp
LOG=".tmp/test-$(date +%Y%m%d-%H%M%S).log"
python3 scripts/test_rulepack.py -v >"$LOG" 2>&1
RC=$?
echo "exit=$RC" >>"$LOG"
tail -n 8 "$LOG"
echo "日志：$PWD/$LOG"
exit $RC
