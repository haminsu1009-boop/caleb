#!/usr/bin/env bash
# 초과 매수 정리 (한 번에): 봇 멈춤 → 정리 목록 확인 후 TRIM → 점검 → 봇 시작
#   먼저 git pull 을 한 뒤 실행하세요:   bash bot/oversold/cleanup.sh
cd "$(dirname "$0")/../.." || exit 1
S=oversold-bot

echo "== 1. 봇 멈춤 =="
sudo systemctl stop $S
echo "상태: $(systemctl is-active $S)  (inactive 여야 합니다. 거래소의 손절·익절은 계속 작동합니다)"
if [ "$(systemctl is-active $S)" = "active" ]; then echo "봇이 안 멈췄습니다. 중단합니다."; exit 1; fi

echo; echo "== 2. 정리 =="
echo "아래에 정리 목록(코인, 현재 수량, 정상 수량, 줄일 수량)이 나오고 텔레그램으로도 갑니다."
echo "목록을 보고 맞으면 TRIM 을 입력하세요. 다른 글자를 입력하면 아무것도 팔지 않고 끝납니다."
.venv/bin/python -m bot.oversold.executor --trim-excess

echo; echo "== 3. 점검 (거래소 vs 봇 기록) =="
.venv/bin/python -m bot.oversold.executor --check

echo
read -r -p "봇을 다시 시작할까요? (y 입력 = 시작, 그 외 = 멈춘 채로 둠): " A
if [ "$A" = "y" ]; then
  sudo systemctl start $S
  sleep 3
  echo "상태: $(systemctl is-active $S) · 시작: $(systemctl show $S -p ActiveEnterTimestamp --value)"
else
  echo "봇은 멈춰 있습니다. 시작하려면: sudo systemctl start $S"
fi
