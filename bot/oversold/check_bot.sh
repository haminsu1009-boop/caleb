#!/usr/bin/env bash
# 봇 점검 (읽기 전용): 서버 코드 버전 · 실행 중 프로세스 · 거래소와 봇 기록 비교 · 초과 매수
#   bash bot/oversold/check_bot.sh
cd "$(dirname "$0")/../.." || exit 1
BR=claude/quant-trading-bot-tkjtd
F=bot/oversold/executor.py
S=oversold-bot

echo "== 1. 코드 =="
git fetch -q origin "$BR" 2>/dev/null
L=$(git rev-parse --short HEAD); R=$(git rev-parse --short FETCH_HEAD 2>/dev/null)
if [ "$L" = "$R" ]; then echo "서버 $L = GitHub $R → 최신"; else echo "서버 $L / GitHub $R → 뒤처짐: git pull 필요"; fi
echo "executor.py 수정: $(stat -c %y $F | cut -c1-19) (서버 시간)"
echo "수정 확인(1 이상이면 서버 파일에 있음): ①거래소보유차단 $(grep -c _exchange_has $F) ②반대방향정리 $(grep -c wrong_side $F) ③2차매수보호 $(grep -c '계획 물량' $F) ④계획기준정리 $(grep -c target_notional $F) ⑤점검 $(grep -c check_report $F)"

echo; echo "== 2. 봇 프로세스 =="
ST=$(systemctl is-active $S)
STARTED=$(systemctl show $S -p ActiveEnterTimestamp --value)
echo "상태: $ST · 시작: $STARTED"
if [ "$ST" = "active" ]; then
  T0=$(date -d "$STARTED" +%s 2>/dev/null); TF=$(stat -c %Y $F)
  if [ -n "$T0" ] && [ "$T0" -ge "$TF" ]; then echo "→ 프로세스가 지금 파일 이후에 시작됨 = 이 코드로 돌고 있음"; else echo "→ 파일이 더 새로움 = 옛 코드로 돌고 있음: sudo systemctl restart $S"; fi
else
  echo "→ 봇이 멈춰 있음 (거래소의 손절·익절만 작동 중)"
fi

echo; echo "== 3. 거래소 vs 봇 기록 =="
.venv/bin/python -m bot.oversold.executor --check 2>&1 | grep -v "^$" | tail -30

echo; echo "== 4. 시작 뒤 봇이 한 일(경고·정리·건너뜀) =="
journalctl -u $S --since "$STARTED" --no-pager 2>/dev/null | grep -E "기록 수량|목록 불일치|기록 정리|건너뜀|주문 실패|제거|중복|진입 " | tail -12
echo "(끝)"
