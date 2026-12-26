"""
bot/oversold/executor.py
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
자동매매 실행기 — 바이빗 USDT 무기한, 42종(실거래), 4시간봉

기본값이 모의(dry-run)다. 실거래는 --live 를 명시해야만 켜진다.
실수로 실거래가 도는 일은 없어야 한다.

분할매수(scale-in):
    신호가 뜨면 자본의 30%만 즉시 매수한다. 1차 체결가 대비 -5% 더
    빠지면 나머지 70%를 추가한다(strategy.SCALE_IN_*). 실제 주문은
    시장가라서, "저가가 트리거를 스쳤다"만으로 쏘면 안 된다 —
    확인하는 시점에 가격이 이미 되돌아와 있으면 1차보다 비싸게
    사게 되고, 그건 분할매수의 목적(평단을 낮춘다)을 정확히
    거스른다(ml/scale_in.py에서 시간분할이 전부 손해였던 것과
    같은 실패 모양). 그래서 트리거는 "지금 가격이 트리거 이하"
    일 때만 발동한다(_try_scale_in). 폴링 사이에 스쳤다가 돌아온
    저가는 놓친다 — 놓치는 쪽이 평단을 나쁘게 만드는 쪽보다 항상
    안전하다.

    노출 계산(총노출 상한)은 "실제 체결액"이 아니라 "예약액"(1차+2차
    전체 물량)으로 한다. 1차만 체결된 포지션을 실제 체결분(30%)만
    잡으면, 2차가 아직 안 걸린 포지션이 여러 개 쌓여 있다가 한꺼번에
    2차가 걸리는 순간 의도한 동시보유 한도(1/per_trade)를 몇 배
    넘길 수 있다(재생 테스트 test_replay.py에서 실제로 잡아냈다 —
    6종목 한도인데 9종목까지 열렸다). 예약액 기준이면 1차만 있어도
    이미 풀사이즈 자리를 잡으므로 이 문제가 없다. 대신 2차가 끝내
    안 걸리는 신호는 실제로는 30%만 썼는데도 자리는 100%만큼
    비워둔 것이 되어, 그만큼 다른 신호를 못 받는 손해를 본다 —
    안전 방향으로 보수적인 트레이드오프다.

API 키:
    .env 파일에서만 읽는다 (.gitignore에 이미 등록됨).
    코드·로그·깃 어디에도 키가 남지 않는다. 채팅에 붙여넣지 말 것.

        BYBIT_API_KEY=...
        BYBIT_API_SECRET=...

    바이빗에서 키를 만들 때 **출금 권한은 반드시 끄고**, 가능하면
    접속 IP를 고정해라. 이 봇은 조회·주문 권한만 있으면 된다.

안전장치 (모두 강제):
    · 격리마진 필수        진입 직전에 종목별로 전환한다. 전환에 실패하면
                          그 종목은 건너뛴다 — 교차마진으로는 안 들어간다
    · 일일 손실 한도       기본 자본의 5% — 넘으면 그날 신규 진입 중단
    · 최대 낙폭 차단기     기본 25% — 신규 진입만 30일 중단, 보유분은 그대로
                          두고 자동 재개한다. 전량 청산하지 않는다
    · 종목당 1포지션       중복 진입 금지
    · 총 노출 상한         자본의 80% × 배율
    · 상태 파일 저장       재시작해도 보유 봉수를 잃지 않는다
    · 시작 시 대조         거래소 실제 포지션과 상태 파일을 맞춘다

차단기가 총낙폭을 25%로 묶어주지는 않는다:
    발동할 때 고점을 현재 자본으로 다시 잡기 때문에 -25%가 겹쳐 쌓인다.
    백테스트에서 8.8년 동안 5번 발동했고 누적 낙폭은 68.7%(장중 78.0%)
    였다. 총노출 80% 제한이 그나마 이걸 묶는 장치다(ml/breaker_designs.py).

시간 청산이라는 점이 중요하다:
    이 규칙은 목표가에 파는 게 아니라 20봉(80시간) 뒤에 판다. 봇이 죽어
    있으면 청산이 안 된다. 그래서 상태를 파일에 남기고, 재시작하면 밀린
    청산부터 처리한다.

사용법:
    python -m bot.oversold.executor                  # 모의 (기본)
    python -m bot.oversold.executor --once           # 1회만 점검하고 종료
    python -m bot.oversold.executor --live           # 실거래 (확인 문구 입력 필요)
    python -m bot.oversold.executor --dump-candles   # 캔들 저장 (검증용)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations
import argparse
import atexit
import csv
import gzip
import inspect
import json
import logging
import math
from decimal import Decimal
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import pandas as pd
from bot.oversold import strategy as S
from bot.oversold import regime as REG
from bot.oversold import modules as MOD

STATE_PATH  = os.path.join(ROOT, "bot", "oversold", "state.json")
# 실거래는 상태 파일을 따로 쓴다. 모의가 남긴 가짜 포지션과 모의 자본
# 고점(예: 1,000 USDT)을 실거래가 이어받으면, 실제 잔고 300 USDT를
# "고점 대비 -70%"로 읽어 차단기가 켜지고 30일 동안 아무것도 안 산다.
LIVE_STATE_PATH = os.path.join(ROOT, "bot", "oversold", "state_live.json")
CANDLE_DIR  = os.path.join(ROOT, "data", "bybit")
BAR_MS      = 4 * 60 * 60 * 1000
# 열린 증거금 합이 자본의 이 비율을 넘는 새 진입은 건너뛴다 — 백테스트(ml/module_winrate.taken, mcap)와 같은 규칙.
# 이게 없으면 숏·다이버(각 40%)가 겹칠 때 거래소가 110007(잔고 부족)로 거절하고, 그 예외가 점검 전체를 끊었다(2026-11-27).
MARGIN_CAP  = float(os.getenv("OS_MARGIN_CAP", "0.95"))
NAME_KIND   = {"long": "롱", "short": "주봉 숏", "div": "다이버전스", "crash": "급락반등"}

log = logging.getLogger("oversold")


# ── 설정 ────────────────────────────────────────────────────────────────
class Config:
    def __init__(self):
        self.leverage      = float(os.getenv("OS_LEVERAGE",       "2"))
        # per_trade는 한 거래의 "전체" 의도 물량 비율이다(1차+2차 합산).
        # 1차는 이 중 SCALE_IN_FIRST_FRAC(30%)만 즉시 나간다. 0.05 =
        # 최대 20종목 동시 보유, ml/scale_in_portfolio.py --all46의
        # 검증값과 동일하다.
        self.per_trade     = float(os.getenv("OS_PER_TRADE",      "0.015"))
        # 1.0 → 0.8. ml/breaker_designs.py 참고.
        # 총노출 100%에서는 1년 창 189개 중 13%에서 장중 낙폭이
        # -90%를 넘는다. -25% 차단기가 그걸 못 막는 이유는 발동할 때
        # 고점을 현재 자본으로 리셋해서 -25%가 겹쳐 쌓이기 때문이다
        # (0.75^6 ≈ -82%). 차단기 문턱을 손대는 건 답이 아니다 —
        # 5~40%를 훑어보면 단조롭지 않고(20%→498배, 25%→148배,
        # 30%→196배) 홀드아웃에서는 15/20/25% 전부 발동 0회라
        # 교차검증 자체가 불가능하다.
        #
        # 총노출은 매끄럽고 단조롭다. 차단기 문턱과 무관하게
        # (15/20/25% 전부) 100%→80%면 장중 -90% 확률이 13% → 0%다.
        #   총노출 100%  전체 147.6배  홀드 13.68배  중앙낙폭 45%  -90% 13%
        #   총노출  80%  전체 179.2배  홀드  9.94배  중앙낙폭 37%  -90%  0%
        # 전체 수익과 1년 중앙값(1.53→1.62배)은 오히려 올라간다.
        # 대가는 홀드아웃 13.68 → 9.94배다.
        self.max_gross     = float(os.getenv("OS_MAX_GROSS",      "0.6"))
        # 자동 폭락장(BTC 60일 -15%)일 때 롱 배율. 0이면 자동 판단을 끈다.
        self.bear_leverage = float(os.getenv("OS_BEAR_LEVERAGE",  "2"))
        # 모듈별 거래당 자본 비중. 숏·다이버는 연 2.6건·7.4건뿐이라
        # 크게 싣는다 — 작게 실으면 대부분의 시간 그 자본이 논다.
        # ml/unified_pool.py 의 3,456조합 탐색에서 나온 값이다.
        self.per_trade_short = float(os.getenv("OS_PER_TRADE_SHORT", "0.40"))
        self.per_trade_div   = float(os.getenv("OS_PER_TRADE_DIV",   "0.40"))
        # 급락반등은 기본으로 꺼져 있다(bot/oversold/regime.py 참고).
        # 그 모듈의 엣지가 전부 미래참조였다 — 고치니 거래당 -0.018%로
        # 사실상 0이고, 넣으면 포트폴리오가 21.52배에서 18.83배로 나빠진다.
        # 비중을 올려도 의미가 없으므로 0으로 둔다.
        self.per_trade_crash = float(os.getenv("OS_PER_TRADE_CRASH", "0.0"))
        self.daily_loss    = float(os.getenv("OS_DAILY_LOSS",     "0.05"))
        self.max_drawdown  = float(os.getenv("OS_MAX_DRAWDOWN",   "0.25"))   # 20→25% (2026-12-26 사용자 지시, ml/breaker_compare.py)
        # 백테스트(ml/sim_correct.py, ml/path_to_100x.py)가 검증한 차단기는
        # 영구 정지가 아니라 "30일간 신규진입만 중단, 그 뒤 자동 재개"다.
        # 이걸 영구 정지로 바꾸면 낙폭은 그대로 낮아지지만 100배 도달
        # 기간이 백테스트보다 길어진다 — 재개가 없으면 한 번 걸리고
        # 영영 안 도는 봇이 된다.
        self.halt_cooldown_days = float(os.getenv("OS_HALT_COOLDOWN_DAYS", "30"))
        self.min_equity    = float(os.getenv("OS_MIN_EQUITY",     "50"))
        self.poll_seconds  = int(os.getenv("OS_POLL_SECONDS",     "300"))

    def describe(self) -> str:
        return (f"배율 롱 {self.leverage:g}x(폭락장·급락 "
                f"{f'{self.bear_leverage:g}x' if self.bear_leverage else '판단 끔'})·숏/다이버 1x · 거래당 "
                f"롱 {self.per_trade*100:.1f}% / 숏 {self.per_trade_short*100:.0f}% / "
                f"다이버 {self.per_trade_div*100:.0f}% · "
                f"총노출 상한 {self.max_gross*100:.0f}%×배율 · "
                f"일일손실 {self.daily_loss*100:.0f}% · "
                f"낙폭차단 {self.max_drawdown*100:.0f}%({self.halt_cooldown_days:.0f}일 재개)")


def load_env():
    p = os.path.join(ROOT, ".env")
    if not os.path.exists(p):
        return
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


# ── 텔레그램 알림 ────────────────────────────────────────────────────────
def notify(text: str) -> None:
    """실거래 주문을 텔레그램으로 알린다. 보내다 실패해도 매매는 계속한다.

    따로 도는 스레드에서 보낸다 — 텔레그램이 느려도 주문 루프를 막지 않는다.
    .env 에 TG_BOT_TOKEN · TG_CHAT_ID 가 없으면 아무것도 안 한다.
    """
    tok, chat = os.getenv("TG_BOT_TOKEN"), os.getenv("TG_CHAT_ID")
    if not tok or not chat:
        return
    import threading

    def _send():
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          json={"chat_id": chat, "text": text}, timeout=15)
        except Exception as e:
            log.warning("텔레그램 알림 실패: %s", e)
    t = threading.Thread(target=_send, daemon=True)
    _NOTIFY_THREADS[:] = [x for x in _NOTIFY_THREADS if x.is_alive()]
    _NOTIFY_THREADS.append(t)
    t.start()


# 한 번 실행하고 끝나는 명령(--check, --buy-history, --trim-excess …)은 알림을 보내자마자 프로세스가 끝난다.
# 알림 스레드는 daemon 이라 그때 같이 죽어서 메시지가 안 갈 수 있었다(2026-12-06). 종료 직전에 끝날 때까지 기다린다.
_NOTIFY_THREADS: list = []


def flush_notifications(timeout: float = 20.0) -> None:
    for t in list(_NOTIFY_THREADS):
        t.join(timeout)


atexit.register(flush_notifications)


def _px(x) -> str:
    return f"{x:.6g}" if x else "-"


# ── 상태 ────────────────────────────────────────────────────────────────
def load_state() -> dict:
    if os.path.exists(STATE_PATH):
        try:
            return json.load(open(STATE_PATH, encoding="utf-8"))
        except Exception:
            log.warning("상태 파일 손상 — 새로 시작한다")
    return {"positions": {}, "mod_positions": {}, "last_daily_scan": "",
            "peak_equity": 0.0, "day": "", "day_start_equity": 0.0,
            "halted_until": None, "halt_count": 0}


def save_state(st: dict):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    os.replace(tmp, STATE_PATH)          # 쓰다 죽어도 이전 상태가 남는다


# ── 거래소 ──────────────────────────────────────────────────────────────
class Exchange:
    """실거래 세션. dry-run에서는 조회만 하고 주문은 로그만 남긴다."""

    def __init__(self, live: bool):
        self.live = live
        self.session = None
        self._spec = {}
        # 통합거래계정(UTA)이면 격리는 계정 단위다. 한 번 확인하면 캐시한다.
        self._acct_isolated: bool | None = None
        from pybit.unified_trading import HTTP
        key, sec = os.getenv("BYBIT_API_KEY"), os.getenv("BYBIT_API_SECRET")
        if live:
            if not key or not sec:
                raise SystemExit("실거래인데 .env에 BYBIT_API_KEY / BYBIT_API_SECRET 이 없다")
            self.session = HTTP(testnet=False, api_key=key, api_secret=sec)
        else:
            self.session = HTTP(testnet=False)      # 공개 조회만

    # 상장폐지 예정 종목. 바이빗은 무기한 계약을 내릴 때 미리 공지하고
    # deliveryTime(정산 시각)을 박거나 status를 Trading이 아닌 값으로 바꾼다.
    # 과매도 롱은 "급락을 산다" — 죽어가는 코인의 급락이 이 전략이 가장
    # 크게 잃는 자리이고, 백테스트(지금 살아 있는 42종)에는 이 경우가 없다.
    # 그래서 공지가 뜬 종목은 신규 진입·2차 매수를 막는다. 보유분은 원래
    # 규칙(익절·시간청산·손절)대로 둔다.
    DELIST_TTL = 6 * 3600

    def delisting(self) -> set:
        now = time.time()
        if now - getattr(self, "_delist_at", 0) < self.DELIST_TTL:
            return self._delist
        bad, cursor = set(), ""
        try:
            for _ in range(5):
                kw = dict(category="linear", limit=1000)
                if cursor:
                    kw["cursor"] = cursor
                r = self.session.get_instruments_info(**kw)["result"]
                for i in r.get("list", []):
                    sym = i.get("symbol")
                    if sym not in S.SYMBOLS:
                        continue
                    if i.get("status") != "Trading" or str(i.get("deliveryTime") or "0") != "0":
                        bad.add(sym)
                cursor = r.get("nextPageCursor") or ""
                if not cursor:
                    break
        except Exception as e:
            log.warning("상장폐지 확인 실패 — 이전 목록을 쓴다: %s", e)
            return getattr(self, "_delist", set())
        new = bad - getattr(self, "_delist", set())
        if new:
            log.warning("⛔ 상장폐지·거래중단 예정: %s — 신규 진입 막음", ", ".join(sorted(new)))
            notify("⛔ 상장폐지·거래중단 예정 종목: " + ", ".join(sorted(new))
                   + "\n이 종목은 새로 사지 않습니다. 보유 중이면 확인하세요.")
        self._delist, self._delist_at = bad, now
        return bad

    # 요청 사이 최소 간격(초). 42종을 쉬지 않고 연달아 조회하다가 바이빗
    # 요청 한도(ErrCode 10006)에 걸려, 한 점검에서 DOGE·UNI 등 여러 종목을
    # 건너뛰었다. 모의에선 손해가 없지만 실거래에서 하필 그 종목에 신호가
    # 뜨면 놓친다. 42종 × 0.15초 ≈ 6초라 5분 주기에 부담이 없다.
    MIN_GAP = 0.15
    RETRIES = 4

    def _throttle(self):
        last = getattr(self, "_last_req", 0.0)
        wait = self.MIN_GAP - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
        self._last_req = time.time()

    def klines(self, symbol: str, limit: int = 200, interval: str = None) -> list:
        """한도에 걸리면 1·2·4·8초 쉬고 다시 묻는다.

        pybit는 한도 초과 때 응답 헤더 x-bapi-limit-reset-timestamp로
        기다릴 시간을 계산하는데, 바이빗이 그 헤더를 안 보내면 KeyError를
        내고 포기한다(13:15 로그의 "조회 실패: 'x-bapi-limit-reset-
        timestamp'"). 그 경우도 한도 초과로 보고 직접 기다린다.
        """
        last_err = None
        for k in range(self.RETRIES):
            self._throttle()
            try:
                r = self.session.get_kline(category="linear", symbol=symbol,
                                           interval=interval or S.INTERVAL, limit=limit)
            except Exception as e:
                msg = str(e)
                if "10006" in msg or "x-bapi-limit" in msg or "Too many" in msg:
                    last_err = e
                    time.sleep(2 ** k)
                    continue
                raise
            if r.get("retCode") == 10006:
                last_err = RuntimeError(r.get("retMsg"))
                time.sleep(2 ** k)
                continue
            if r.get("retCode") != 0:
                raise RuntimeError(f"{symbol} kline 실패: {r.get('retMsg')}")
            rows = r["result"]["list"]
            return sorted(rows, key=lambda x: int(x[0]))     # 오래된 순
        raise RuntimeError(f"{symbol} kline 실패: 요청 한도 — {last_err}")

    def daily(self, symbol: str, limit: int = 600) -> pd.DataFrame:
        """일봉. 주봉 숏(MA60주=420일)과 다이버전스가 같이 쓴다.

        거래소의 주봉 캔들을 쓰지 않는 이유는 modules.py에 적어뒀다 —
        주의 시작 요일이 백테스트와 다를 수 있어서다.
        """
        rows = self.klines(symbol, limit=limit, interval="D")
        if not rows:
            return pd.DataFrame()
        d = pd.DataFrame([{"dt": pd.to_datetime(int(r[0]), unit="ms"),
                           "open": float(r[1]), "high": float(r[2]),
                           "low": float(r[3]), "close": float(r[4])}
                          for r in rows])
        # 마지막 일봉은 진행 중일 수 있다 — 확정봉만 쓴다
        now = pd.Timestamp.utcnow().tz_localize(None)
        return d[d["dt"] + pd.Timedelta(days=1) <= now].reset_index(drop=True)

    def spec(self, symbol: str) -> dict:
        """수량 단위·최소주문량. 안 맞으면 주문이 거절된다."""
        if symbol in self._spec:
            return self._spec[symbol]
        r = self.session.get_instruments_info(category="linear", symbol=symbol)
        lot = r["result"]["list"][0]["lotSizeFilter"]
        # 바이빗 무기한은 수량 하한(minOrderQty)과 **별개로** 주문 금액
        # 하한(minNotionalValue, 보통 5 USDT)을 건다. 수량만 보고 주문을
        # 내면 소액 계좌에서 거래소가 조용히 거절한다 — 봇 입장에서는
        # "신호는 떴는데 포지션이 없는" 상태가 된다.
        self._spec[symbol] = {"step": float(lot["qtyStep"]),
                              "min": float(lot["minOrderQty"]),
                              "min_notional": float(lot.get("minNotionalValue") or 0)}
        return self._spec[symbol]

    def position_mode(self) -> str:
        """계정의 포지션 모드. 'one-way' 여야 한다.

        바이빗은 같은 종목에 롱·숏을 동시에 드는 **헤지 모드**를 지원한다.
        그 모드에서는 주문마다 positionIdx로 어느 쪽인지 지정해야 하고,
        0(단방향)을 보내면 거절된다 — ErrCode 10001,
        "position idx not match position mode".

        이 봇은 단방향을 전제로 한다. 백테스트가 종목당 포지션 하나를
        가정하고, executor도 `if sym in positions` 하나로 중복 진입을
        막는다. 헤지 모드에서는 그 가정이 깨진다.

        주문을 내다가 실패하는 대신 시작할 때 막으려고 따로 뒀다.
        """
        if not self.live:
            return "one-way"
        try:
            rows = self.position_rows()
        except Exception:
            return "unknown"
        if not rows:
            return "unknown"
        # positionIdx 0 = 단방향, 1/2 = 헤지(롱/숏)
        return "one-way" if all(int(x.get("positionIdx", 0)) == 0
                                for x in rows) else "hedge"

    def equity(self) -> float:
        if not self.live:
            return float(os.getenv("OS_PAPER_EQUITY", "1000"))
        r = self.session.get_wallet_balance(accountType="UNIFIED", coin="USDT")
        return float(r["result"]["list"][0]["totalEquity"])

    def position_rows(self) -> list:
        """열린 포지션 원본 행 전부. **끝 페이지까지** 받는다.

        바이빗 get_positions 는 limit 를 안 주면 20개까지만 준다. 급락장에서 열린 롱이 34개가 되자
        나머지 14개가 목록에서 빠졌고, 봇이 그 코인들을 "거래소가 닫았다"고 기록에서 지운 뒤 같은
        코인을 또 샀다(2026-12-05: RUNE 73→98.5→124.2개, TIA 숏은 롱 주문에 줄고 배율이 2배로 바뀜).
        """
        rows, cursor = [], None
        for _ in range(50):
            kw = dict(category="linear", settleCoin="USDT", limit=200)
            if cursor:
                kw["cursor"] = cursor
            res = self.session.get_positions(**kw)["result"]
            rows += res.get("list", []) or []
            cursor = res.get("nextPageCursor") or None
            if not cursor:
                break
        return rows

    def position_of(self, symbol: str):
        """한 종목 포지션을 따로 조회한다. 없으면 None. 조회가 실패하면 예외를 그대로 올린다(모르면 지우지 않기 위해)."""
        if not self.live:
            return None
        r = self.session.get_positions(category="linear", symbol=symbol)
        for p in r["result"]["list"]:
            if float(p.get("size") or 0) > 0:
                return p
        return None

    def executions(self, start_ms: int, end_ms: int) -> list:
        """체결 내역(거래소 기록). 바이빗 한도(조회 구간 7일 이하)에 맞춰 6일씩 끊고, 페이지는 끝까지 받는다."""
        rows, t = [], start_ms
        while t < end_ms:
            t2 = min(t + 6 * 86400_000, end_ms)
            cursor = None
            for _ in range(200):
                kw = dict(category="linear", startTime=t, endTime=t2, limit=100, execType="Trade")
                if cursor:
                    kw["cursor"] = cursor
                res = self.session.get_executions(**kw)["result"]
                rows += res.get("list", []) or []
                cursor = res.get("nextPageCursor") or None
                if not cursor:
                    break
            t = t2
        return rows

    def positions(self) -> dict:
        if not self.live:
            return {}
        out = {}
        for p in self.position_rows():
            if float(p["size"]) > 0:
                sl = p.get("stopLoss") or "0"
                tp = p.get("takeProfit") or "0"
                out[p["symbol"]] = {"size": float(p["size"]),
                                    "entry": float(p["avgPrice"]),
                                    "side": p["side"],
                                    "lev": float(p.get("leverage") or 0),
                                    "im": float(p.get("positionIM") or 0),
                                    "mark": float(p.get("markPrice") or 0),
                                    "created": int(p.get("createdTime") or 0),
                                    "stop": float(sl) if sl not in ("", "0") else 0.0,
                                    "tp": float(tp) if tp not in ("", "0") else 0.0}
        return out

    def set_leverage(self, symbol: str, lev: float):
        if not self.live:
            return
        try:
            self.session.set_leverage(category="linear", symbol=symbol,
                                      buyLeverage=str(lev), sellLeverage=str(lev))
        except Exception as e:
            if "110043" not in str(e):        # 이미 같은 배율이면 무시
                log.warning("%s 배율 설정 실패: %s", symbol, e)

    def set_isolated(self, symbol: str, lev: float) -> bool:
        """격리마진으로 전환한다.

        문서에는 "격리마진 필수"라고 적혀 있었지만 실제로 설정하는
        코드가 없었다. 교차마진이면 한 종목이 크게 틀어졌을 때 계좌
        전체 증거금을 끌어다 쓰다가 다 같이 청산된다. 동시에 20종목을
        드는 규칙에서 이건 치명적이다.

        tradeMode=1 이 격리다. 이미 격리면 110026이 돌아오는데
        그건 성공으로 친다. 실패하면 True를 돌려주지 않는다 —
        호출부가 "설정했다"고 착각하면 안 된다.
        """
        if not self.live:
            return True
        if self._acct_isolated:
            return True
        try:
            self.session.switch_margin_mode(
                category="linear", symbol=symbol, tradeMode=1,
                buyLeverage=str(lev), sellLeverage=str(lev))
            return True
        except Exception as e:
            if "110026" in str(e):            # 이미 격리마진
                return True
            if "100028" not in str(e):
                log.warning("%s 격리마진 전환 실패: %s", symbol, e)
                return False
        # ErrCode 100028 "unified account is forbidden".
        # 통합거래계정(UTA)은 종목별 격리 전환을 막는다. 격리/교차가 계정
        # 단위 설정이다(setMarginMode = ISOLATED_MARGIN / REGULAR_MARGIN).
        # 첫 실거래 점검에서 이걸로 막혔다 — 고치지 않았다면 실거래 봇은
        # 신호마다 "격리마진 전환 실패 — 진입을 건너뜁니다"를 찍고 아무
        # 것도 안 했을 것이다.
        return self.ensure_account_isolated()

    def ensure_account_isolated(self) -> bool:
        """UTA 계정의 마진 모드를 격리(ISOLATED_MARGIN)로 맞춘다.

        이미 격리면 아무것도 안 한다. 교차(REGULAR_MARGIN)면 격리로 바꾼다.
        포트폴리오 마진이면 바꾸지 않고 실패로 돌려준다 — 그건 사람이
        의도적으로 켠 설정일 테니 봇이 멋대로 끄면 안 된다.
        """
        if not self.live:
            return True
        if self._acct_isolated:
            return True
        try:
            info = self.session.get_account_info()["result"]
            mode = info.get("marginMode", "")
        except Exception as e:
            log.warning("계정 마진 모드 조회 실패: %s", e)
            return False
        if mode == "ISOLATED_MARGIN":
            self._acct_isolated = True
            return True
        if mode == "PORTFOLIO_MARGIN":
            log.error("계정이 포트폴리오 마진입니다. 앱에서 격리 마진으로 바꾸세요.")
            return False
        try:
            self.session.set_margin_mode(setMarginMode="ISOLATED_MARGIN")
            log.info("계정 마진 모드 %s → ISOLATED_MARGIN", mode or "?")
            self._acct_isolated = True
            return True
        except Exception as e:
            log.error("계정 마진 모드를 격리로 바꾸지 못했습니다: %s", e)
            return False

    def set_stop(self, symbol: str, stop: float,
                 take_profit: float | None = None) -> bool:
        """포지션에 손절가를 (다시) 건다.

        진입 주문에 stopLoss를 실어 보내지만, 그게 조용히 무시되거나
        나중에 취소되는 경우가 있다. 손절이 없는 줄 모르고 도는 것이
        이 봇에서 가장 크게 잃는 경로다 — -40%에서 끊기라고 설계한
        포지션이 배율 2배 기준 -49.5%에서 강제청산될 때까지 간다.
        그래서 매 점검마다 거래소 쪽 손절가를 읽어 확인하고,
        비어 있으면 여기로 다시 건다.
        """
        if not self.live:
            log.info("  [모의] 손절 재설정 %s → %.6g%s", symbol, stop,
                     f" · 익절 {take_profit:.6g}" if take_profit else "")
            return True
        # 손절을 **먼저, 따로** 건다. 목표와 한 호출에 묶으면 목표가 거절될
        # 때 손절도 같이 안 걸린다 — 첫 실거래 점검에서 정확히 그렇게 됐다
        # (ErrCode 10001, 아래 참고). 손절 복구 경로가 이 함수를 쓰므로,
        # 묶여 있으면 "손절이 빠졌다 → 다시 건다"가 매번 실패한다.
        ok_sl = self._trading_stop(symbol, stopLoss=f"{stop:.10g}",
                                   slTriggerBy="LastPrice", tpslMode="Full")
        if not ok_sl:
            log.error("  %s 손절 설정 실패", symbol)
        if take_profit is None:
            return ok_sl
        # 목표는 시장가 트리거로 건다. 지정가로 걸면 바이빗이 거절한다:
        #   "TP/SL order type only support Market when tpSlMode is Full"
        # 지정가 목표는 Partial 모드(수량 지정)에서만 되는데, 분할매수로
        # 수량이 바뀔 때마다 다시 맞춰야 한다. Full + 시장가는 포지션 전체에
        # 붙어 2차 매수 뒤에도 그대로 유효하다.
        # 백테스트는 상단 가격에 정확히 체결된다고 가정한다. 시장가 트리거는
        # 그 근처에서 체결된다 — 수수료 모델(왕복 0.40%)이 이미 테이커 기준
        # 이라 비용 가정은 그대로다.
        ok_tp = self._trading_stop(symbol, takeProfit=f"{take_profit:.10g}",
                                   tpTriggerBy="LastPrice", tpslMode="Full",
                                   tpOrderType="Market")
        if not ok_tp:
            log.error("  %s 목표 설정 실패 (손절은 %s)", symbol,
                      "걸려 있음" if ok_sl else "없음")
        return ok_sl and ok_tp

    def _trading_stop(self, symbol: str, **kw) -> bool:
        try:
            self.session.set_trading_stop(category="linear", symbol=symbol,
                                          positionIdx=0, **kw)
            return True
        except Exception as e:
            if "34040" in str(e):        # 바꿀 내용이 없음 = 이미 같은 값
                return True
            log.error("  %s set_trading_stop 실패: %s", symbol, e)
            return False

    def open_long(self, symbol: str, qty: float, stop: float,
                  take_profit: float | None = None, label: str = "") -> bool:
        if not self.live:
            log.info("  [모의] 진입 %s qty=%s 손절=%.6f%s", symbol, qty, stop,
                     f" 목표={take_profit:.6f}" if take_profit else "")
            return True
        kw = {}
        if take_profit is not None:
            # 시장가 트리거. 지정가(tpOrderType=Limit)는 Full 모드에서 거절돼
            # 진입 주문 전체가 실패한다 — set_stop 주석 참고.
            kw = {"takeProfit": f"{take_profit:.10g}", "tpTriggerBy": "LastPrice",
                  "tpslMode": "Full", "tpOrderType": "Market"}
        r = self.session.place_order(
            category="linear", positionIdx=0, symbol=symbol, side="Buy", orderType="Market",
            qty=str(qty), stopLoss=f"{stop:.10g}", slTriggerBy="LastPrice",
            timeInForce="IOC", reduceOnly=False, **kw)
        ok = r.get("retCode") == 0
        log.info("  진입 %s qty=%s → %s", symbol, qty, "성공" if ok else r.get("retMsg"))
        tag = f" {label}" if label else ""
        if ok:
            icon = "🔵" if label == "2차" else "🟢"
            notify(f"{icon} 롱{tag} 매수 {symbol}\n수량 {qty} · 손절 {_px(stop)} · 익절 {_px(take_profit)}")
        else:
            notify(f"❗ 롱{tag} 매수 실패 {symbol}: {r.get('retMsg')}")
        return ok

    def open_short(self, symbol: str, qty: float, stop: float) -> bool:
        if not self.live:
            log.info("  [모의] 숏 진입 %s qty=%s 손절=%.6f", symbol, qty, stop)
            return True
        r = self.session.place_order(
            category="linear", positionIdx=0, symbol=symbol, side="Sell", orderType="Market",
            qty=str(qty), stopLoss=f"{stop:.10g}", slTriggerBy="LastPrice",
            timeInForce="IOC", reduceOnly=False)
        ok = r.get("retCode") == 0
        log.info("  숏 진입 %s qty=%s → %s", symbol, qty,
                 "성공" if ok else r.get("retMsg"))
        notify(f"🔴 숏 매도(진입) {symbol}\n수량 {qty} · 손절 {_px(stop)}" if ok
               else f"❗ 숏 진입 실패 {symbol}: {r.get('retMsg')}")
        return ok

    def close_short(self, symbol: str, qty: float, reason: str) -> bool:
        if not self.live:
            log.info("  [모의] 숏 청산 %s qty=%s (%s)", symbol, qty, reason)
            return True
        try:
            r = self.session.place_order(
                category="linear", positionIdx=0, symbol=symbol, side="Buy", orderType="Market",
                qty=str(qty), reduceOnly=True, timeInForce="IOC")
        except Exception as e:
            if _already_closed(e):
                log.info("  %s 이미 거래소에서 닫혀 있음 (익절·손절 체결) — 기록만 정리", symbol)
                return True
            raise
        ok = r.get("retCode") == 0
        log.info("  숏 청산 %s qty=%s (%s) → %s", symbol, qty, reason,
                 "성공" if ok else r.get("retMsg"))
        notify(f"⚪ 숏 청산 {symbol}\n수량 {qty} · 이유 {reason}" if ok
               else f"❗ 숏 청산 실패 {symbol}: {r.get('retMsg')} — 확인 필요")
        return ok

    def open_bracket(self, symbol: str, qty: float, stop: float,
                     take_profit: float) -> bool:
        """익절·손절을 둘 다 거래소에 걸고 진입한다(급락반등).

        볼린저 청산과 달리 목표가 고정이라 걸어두면 끝이다. 봇이 죽어도
        거래소가 처리한다 — 시간청산만 봇이 살아 있어야 한다.
        """
        if not self.live:
            log.info("  [모의] 급락반등 진입 %s qty=%s 손절=%.6g 익절=%.6g",
                     symbol, qty, stop, take_profit)
            return True
        r = self.session.place_order(
            category="linear", positionIdx=0, symbol=symbol, side="Buy", orderType="Market",
            qty=str(qty), timeInForce="IOC", reduceOnly=False,
            stopLoss=f"{stop:.10g}", slTriggerBy="LastPrice",
            takeProfit=f"{take_profit:.10g}", tpTriggerBy="LastPrice",
            tpslMode="Full", tpOrderType="Market")
        ok = r.get("retCode") == 0
        log.info("  급락반등 진입 %s qty=%s → %s", symbol, qty,
                 "성공" if ok else r.get("retMsg"))
        notify(f"🟢 급락반등 매수 {symbol}\n수량 {qty} · 손절 {_px(stop)} · 익절 {_px(take_profit)}"
               if ok else f"❗ 급락반등 매수 실패 {symbol}: {r.get('retMsg')}")
        return ok

    def close_long(self, symbol: str, qty: float, reason: str) -> bool:
        if not self.live:
            log.info("  [모의] 청산 %s qty=%s (%s)", symbol, qty, reason)
            return True
        try:
            r = self.session.place_order(
                category="linear", positionIdx=0, symbol=symbol, side="Sell", orderType="Market",
                qty=str(qty), reduceOnly=True, timeInForce="IOC")
        except Exception as e:
            if _already_closed(e):
                log.info("  %s 이미 거래소에서 닫혀 있음 (익절·손절 체결) — 기록만 정리", symbol)
                return True
            raise
        ok = r.get("retCode") == 0
        log.info("  청산 %s qty=%s (%s) → %s", symbol, qty, reason,
                 "성공" if ok else r.get("retMsg"))
        notify(f"⚪ 매도(청산) {symbol}\n수량 {qty} · 이유 {reason}" if ok
               else f"❗ 매도 실패 {symbol}: {r.get('retMsg')} — 확인 필요")
        return ok


def _already_closed(e: Exception) -> bool:
    """reduce-only 청산 주문이 '포지션 0'으로 거절됐다 = 거래소가 이미 닫았다."""
    return "110017" in str(e)


def min_order_qty(spec: dict, price: float) -> float:
    """실제로 낼 수 있는 최소 수량.

    세 조건을 **동시에** 만족해야 한다.
      · 수량 단위(qtyStep)의 배수
      · 최소 수량(minOrderQty) 이상
      · 주문 금액이 최소 금액(minNotionalValue) 이상

    앞서 이 계산을 max(min*price, min_notional)로 했는데 수량 단위를
    빼먹었다. 단위가 굵은 종목(AAVE 0.1개 단위)은 5 USDT어치를 수량
    으로 표현할 수 없어, "5 USDT면 된다"고 답해놓고 주문을 만들면
    반올림에서 0이 된다. 실제 최소는 0.1 × 가격이다.
    """
    step = spec["step"]
    q = spec["min"]
    mn = spec.get("min_notional", 0) or 0
    if mn and price > 0 and q * price < mn:
        q = mn / price
    # 수량 단위의 배수로 **올림**. 내리면 하한 아래로 떨어진다.
    k = math.ceil(round(q / step, 9))
    return round(k * step, 10)


def round_qty(qty: float, spec: dict, price: float | None = None) -> float:
    """수량 단위로 내림. 하한에 못 미치면 0을 돌려준다(= 주문하지 않는다).

    price를 주면 금액 하한(min_notional)도 본다. 안 주면 수량 하한만
    본다 — 청산처럼 "있는 물량을 그대로 넘기는" 자리에서는 금액 하한을
    적용하면 안 된다. 하한 미만으로 남은 포지션도 닫을 수 있어야 한다
    (거래소는 감소 주문에는 하한을 걸지 않는다).
    """
    step = spec["step"]
    # 10진수로 나눈다. float로 98.3 / 0.1 을 하면 982.9999999999999가 나와
    # 내림하면 98.2가 된다. 첫 실거래 점검에서 IOTAUSDT 98.3개를 청산하려다
    # 98.2개만 팔고 0.1개가 남았다 — 봇은 "청산 성공"을 찍었다. 수량 단위가
    # 소수인 종목마다 청산 때 찌꺼기가 남는 버그였다.
    d_step = Decimal(str(step))
    q = float((Decimal(str(qty)) // d_step) * d_step)
    if q < spec["min"]:
        return 0.0
    mn = spec.get("min_notional", 0) or 0
    if price is not None and mn and q * price < mn:
        return 0.0
    return q


def dump_candles(symbol: str, rows: list):
    """실거래에 쓴 바로 그 데이터를 남긴다 — 백테스트 재검증용"""
    os.makedirs(CANDLE_DIR, exist_ok=True)
    path = os.path.join(CANDLE_DIR, f"{symbol}_4h.csv.gz")
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["datetime", "open", "high", "low", "close", "volume"])
        for r in rows:
            dt = datetime.fromtimestamp(int(r[0]) / 1000, tz=timezone.utc)
            w.writerow([dt.strftime("%Y-%m-%d %H:%M:%S"), r[1], r[2], r[3], r[4], r[5]])


# ── 본체 ────────────────────────────────────────────────────────────────
class Trader:
    def __init__(self, ex: Exchange, cfg: Config, dump: bool = False):
        self.ex, self.cfg, self.dump = ex, cfg, dump
        self.st = load_state()

    # 시작 시 거래소 실제 포지션과 상태 파일을 맞춘다.
    def reconcile(self, startup: bool = True):
        """봇 기록과 거래소 포지션을 맞춘다. 시작할 때와 매 점검 맨 앞에서 부른다.

        익절·손절은 거래소에 걸려 있어서 봇이 모르는 사이에 닫힌다. 예전엔
        시작할 때만 맞춰서, 그사이 거래소가 닫은 포지션을 봇이 계속 들고
        있다고 믿었다 — 60봉이 되면 이미 없는 포지션을 시장가로 팔려다
        110017(포지션 0) 오류가 매 분 났고, 그 예외가 점검 전체를 끊어
        뒤쪽 종목의 진입·분할매수가 막혔다 (2026-10-12).
        """
        if not self.ex.live:
            return
        actual = self.ex.positions()
        self._live_pos = actual               # 이번 틱의 거래소 실제 포지션 (진입 전 중복 확인에 쓴다)
        tracked = self.st["positions"]
        mods = self.st.setdefault("mod_positions", {})
        # 점검 중엔 두 번 연속 없을 때만 지운다 — 방금 낸 주문이 포지션 목록에
        # 늦게 잡히는 드문 경우에 멀쩡한 포지션을 잊지 않도록.
        miss = getattr(self, "_miss", {})
        gone = {}
        wrong_side = {}        # 기록과 반대 방향 포지션만 거래소에 있는 종목 (예: 롱 기록 + 거래소 숏)
        for sym in list(tracked) + list(mods):
            want = "Buy" if sym in tracked else mods[sym].get("side")
            a_ = actual.get(sym)
            if a_ is not None and (not want or a_["side"] == want):
                miss.pop(sym, None)
                continue
            if a_ is not None:
                wrong_side[sym] = a_["side"]
            miss[sym] = miss.get(sym, 0) + 1
            if startup or miss[sym] >= 2:
                gone[sym] = miss.pop(sym)
        # 목록에서 빠졌어도 그 종목만 따로 물어 확인한다. 목록은 페이지 한도·지연으로 빠질 수 있다.
        # 확인이 실패하면 "모른다"이므로 지우지 않는다 (2026-12-05 중복 매수 사고).
        chk = getattr(self.ex, "position_of", None)
        if chk and gone:
            kept = []
            for sym in list(gone):
                want = "Buy" if sym in tracked else mods[sym].get("side")
                try:
                    row_ = chk(sym)
                    still = row_ is not None and (not want or row_.get("side", want) == want)
                except Exception as e:
                    log.warning("  %s 개별 조회 실패 — 기록을 유지합니다: %s", sym, e)
                    still = True
                if still:
                    gone.pop(sym)
                    miss.pop(sym, None)
                    kept.append(sym)
            if kept:
                log.warning("포지션 목록에서 빠졌지만 개별 조회엔 있음 — 기록 유지: %s", ", ".join(kept))
                self._note_once("-", "mismatch",
                                f"⚠️ 포지션 목록 불일치 {len(kept)}건 — 기록을 지우지 않았습니다: {', '.join(kept[:8])}")
        self._miss = miss
        say = log.warning if startup else log.info
        for sym in gone:
            if sym in tracked:
                p = tracked.pop(sym)
                lock = self._relock_after_loss(sym, p)
                say("상태엔 있으나 거래소에 없는 포지션 제거: %s "
                    "(익절·손절 체결로 이미 닫혔다)%s", sym, " — 손실 청산, 재매수 잠금" if lock else "")
                if sym in wrong_side:
                    notify(f"🧹 롱 기록 정리 {sym}\n거래소엔 반대 방향({'숏' if wrong_side[sym] == 'Sell' else '롱'}) 포지션만 있어 "
                           "롱 기록을 지웠습니다 (롱 주문이 숏을 줄인 경우)")
                    continue
                notify(f"⚪ 롱 종료 {sym}\n거래소에서 손절 또는 익절이 체결됐습니다 "
                       "(손익은 다음 정각 결과 알림에)"
                       + (f"\n손실로 닫혀서 {lock} 까지 이 코인은 다시 사지 않습니다"
                          " (백테스트와 같은 규칙)" if lock else ""))
            elif sym in mods:
                say("상태엔 있으나 거래소에 없는 모듈 포지션 제거: %s [%s]",
                    sym, mods[sym]["kind"])
                notify(f"⚪ {mods[sym]['kind']} 종료 {sym}\n거래소에서 손절이 체결됐습니다 "
                       "(손익은 다음 정각 결과 알림에)")
                mods.pop(sym)
        # 수량이 어긋난 기록은 거래소 기준으로 고친다. 그래야 시간청산이 실제 물량 전부를 닫는다
        # (중복 매수로 합쳐진 RUNE 124.2개를 기록상 25.7개만 청산하는 일을 막는다).
        fixed = []
        for book, side in ((tracked, "Buy"), (mods, None)):
            for sym, p in book.items():
                a_ = actual.get(sym)
                if not a_ or not p.get("qty") or (side and a_["side"] != side):
                    continue
                if abs(a_["size"] / p["qty"] - 1) > 0.02 and (side or a_["side"] == p.get("side")):
                    fixed.append(f"{sym} {p['qty']:g}→{a_['size']:g}")
                    if a_["size"] > p["qty"] and p.get("tranche") == 1:
                        p["tranche"] = 2          # 기록보다 거래소 물량이 크다 = 이미 더 샀다. 2차를 또 사지 않는다
                    p["qty"] = a_["size"]
                    p["entry"] = a_["entry"]
                    # full_notional(계획 물량)은 건드리지 않는다 — 정리(--trim-excess)가 "계획 대비 얼마나 큰가"의 기준으로 쓴다
                    p["reserved"] = max(p.get("reserved", 0.0), a_["size"] * a_["entry"])
        if fixed:
            log.warning("기록 수량을 거래소 기준으로 고침: %s", ", ".join(fixed))
            self._note_once("-", "qtyfix", f"🔧 기록 수량을 거래소 기준으로 고쳤습니다: {', '.join(fixed[:6])}")
            save_state(self.st)
        if startup:
            for sym, p in actual.items():
                if sym not in tracked and sym not in mods and sym in S.SYMBOLS:
                    log.warning("거래소에만 있는 포지션 발견: %s — 이 봇이 연 것이 아니므로 "
                                "건드리지 않는다", sym)
        if startup or gone:
            save_state(self.st)

    def adopt_positions(self, yes: bool = False) -> int:
        """거래소에는 있는데 봇 기록에 없는 포지션을 기록에 올린다 (`--adopt`). 주문은 내지 않는다.

        봇이 꺼져 있는 동안 실행해야 한다(상태 파일을 같이 쓰므로).
        롱(매수)은 과매도 롱으로, 숏(매도)은 주봉 숏으로 가정한다. 시간청산은 거래소의 포지션 생성 시각 기준.
        분할매수는 이미 끝난 것으로 본다(tranche=2, 더 사지 않는다).
        """
        self.reconcile(startup=True)          # 먼저 거래소에 없거나 방향이 다른 기록을 정리한다
        actual = self.ex.positions()
        self._live_pos = actual
        tracked, mods = self.st["positions"], self.st.setdefault("mod_positions", {})
        todo = {s_: v for s_, v in actual.items()
                if s_ in S.SYMBOLS and s_ not in tracked and s_ not in mods}
        if not todo:
            print("  기록에 올릴 포지션이 없습니다 (거래소와 봇 기록이 같습니다).")
            return 0
        print(f"\n  거래소에만 있는 포지션 {len(todo)}개:")
        for s_, v in sorted(todo.items()):
            print(f"    {s_:11s} {'롱' if v['side'] == 'Buy' else '숏'} {v['size']:g}개  평단 {v['entry']:.6g}  "
                  f"{v['lev']:g}x  손절 {v['stop']:.6g}  익절 {v['tp']:.6g}")
        if not yes and input("\n  이 포지션들을 봇이 관리하도록 기록에 올릴까요? (y 입력): ").strip().lower() != "y":
            print("  중단했습니다.")
            return 0
        for s_, v in todo.items():
            created = v["created"] or int(time.time() * 1000)
            iso = datetime.fromtimestamp(created / 1000, timezone.utc).isoformat()
            if v["side"] == "Buy":
                lev = v["lev"] or self.cfg.leverage
                notional = v["size"] * v["entry"]
                tracked[s_] = {"qty": v["size"], "entry": v["entry"], "stop": S.stop_price(v["entry"]),
                               "lev": lev, "tp": v["tp"] or None,
                               "entry_bar": (created // BAR_MS) * BAR_MS, "tranche": 2,
                               "notional": notional, "reserved": notional,
                               "full_notional": notional, "trigger": 0.0,
                               "opened_at": iso, "adopted": True}
            else:
                d = datetime.fromtimestamp(created / 1000, timezone.utc)
                monday = (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
                notional = v["size"] * v["entry"]
                mods[s_] = {"kind": "short", "side": "Sell", "qty": v["size"], "entry": v["entry"],
                            "stop": MOD.stop_price(v["entry"], "Sell", MOD.SHORT_STOP),
                            "signal_bar": int(monday.timestamp() * 1000), "reserved": notional,
                            "opened_at": iso, "adopted": True}
        save_state(self.st)
        print(f"\n  ✅ {len(todo)}개를 기록에 올렸습니다. 이제 봇을 시작하면 손절·익절 갱신·시간청산·트레일을 관리합니다.")
        return len(todo)

    def _plan_from_executions(self, actual: dict) -> dict:
        """종목별 '정상 계획 물량(명목 USDT)' = 지금 포지션을 시작한 첫 매수 주문의 명목 ÷ 1차 비율(30%).

        봇 기록의 계획 물량은 중복 매수로 오염될 수 있다(APT: 실제 34 USDT 계획이 기록엔 41로 남음). 그래서 거래소
        체결 내역에서 "그 포지션의 첫 주문"을 찾아 거꾸로 계산한다. 조회가 안 되면 빈 dict(→ 기록·자본 기준으로 대체).
        """
        fn = getattr(self.ex, "executions", None)
        if not fn:
            return {}
        now_ms = int(time.time() * 1000)
        created = [v["created"] for v in actual.values() if v.get("created")]
        start = max((min(created) - 60_000) if created else 0, now_ms - 12 * 86400_000)
        try:
            rows = fn(start, now_ms)
        except Exception as e:
            log.warning("체결 내역 조회 실패 — 계획 물량을 기록·자본 기준으로 계산합니다: %s", e)
            return {}
        orders: dict = {}
        for r in rows:
            if r.get("side") != "Buy" or float(r.get("closedSize") or 0) > 0:
                continue
            ts = int(r.get("execTime") or 0)
            o = orders.setdefault(r["symbol"], {}).setdefault(r.get("orderId") or str(ts), {"ts": ts, "usd": 0.0})
            o["ts"] = min(o["ts"], ts) if o["ts"] else ts
            o["usd"] += float(r.get("execQty") or 0) * float(r.get("execPrice") or 0)
        plan = {}
        for sym, d in orders.items():
            cr = (actual.get(sym) or {}).get("created", 0)
            seq = sorted((o for o in d.values() if o["ts"] >= cr - 60_000), key=lambda o: o["ts"])
            if seq and seq[0]["usd"] > 0:
                plan[sym] = seq[0]["usd"] / S.SCALE_IN_FIRST_FRAC
        return plan

    def check_report(self) -> int:
        """거래소와 봇 기록을 나란히 비교한다 (`--check`, 읽기 전용). 이상이 있으면 그 개수를 돌려준다.

        손절 없는 포지션, 거래소에만/기록에만 있는 종목, 방향이 다른 기록, 수량 차이, 계획 물량보다 큰 롱을 찾는다.
        긴 상세 내용은 화면 대신 텔레그램으로 보내고, 화면에는 요약만 찍는다.
        """
        actual = self.ex.positions()
        hist_plan = self._plan_from_executions(actual)
        tracked, mods = self.st["positions"], self.st.get("mod_positions", {})
        nostop = sorted(s_ for s_, v in actual.items() if not v["stop"])
        only_ex = sorted(s_ for s_ in actual if s_ in S.SYMBOLS and s_ not in tracked and s_ not in mods)
        only_rec = sorted(s_ for s_ in list(tracked) + list(mods) if s_ not in actual)
        wrong, diff, over = [], [], []
        for s_, v in sorted(actual.items()):
            rec = tracked.get(s_)
            want = "Buy" if rec else (mods.get(s_) or {}).get("side")
            rec = rec or mods.get(s_)
            if not rec:
                continue
            if want and v["side"] != want:
                wrong.append(f"{s_}(기록 {'롱' if want == 'Buy' else '숏'}, 거래소 {'롱' if v['side'] == 'Buy' else '숏'})")
                continue
            if rec.get("qty") and abs(v["size"] / rec["qty"] - 1) > 0.02:
                diff.append(f"{s_} 기록 {rec['qty']:g} / 거래소 {v['size']:g}")
            plan = hist_plan.get(s_) or float(rec.get("full_notional") or 0)
            if s_ in tracked and plan > 0 and v["size"] * v["entry"] > 1.2 * plan:
                ratio = v["size"] * v["entry"] / plan
                over.append((s_, v["size"], ratio, v["size"] - v["size"] / ratio))
        issues = len(nostop) + len(only_ex) + len(only_rec) + len(wrong) + len(diff) + len(over)
        t = actual.get("TIAUSDT")
        lines = [f"🔎 봇 점검: 거래소 {len(actual)}개 · 기록 롱 {len(tracked)} + 모듈 {len(mods)}",
                 f"손절 없음: {', '.join(x[:-4] for x in nostop) or '없음'}",
                 f"거래소에만: {', '.join(x[:-4] for x in only_ex) or '없음'} / 기록에만: {', '.join(x[:-4] for x in only_rec) or '없음'}",
                 f"방향 불일치: {', '.join(wrong) or '없음'}",
                 f"수량 불일치: {', '.join(diff) or '없음'}",
                 f"계획보다 큰 롱(1.2배 초과): {len(over) or '없음'} (계획 = 첫 매수 주문 ÷ 30%)"]
        lines += [f"  {s_[:-4]} {size:g}개 = 계획의 {ratio:.1f}배 (초과 약 {ex_q:g}개)" for s_, size, ratio, ex_q in over]
        if t:
            lines.append(f"TIA {'숏' if t['side'] == 'Sell' else '롱'} {t['size']:g}개 · {t['lev']:g}x · 손절 {t['stop']:g}")
        lines.append(f"→ 이상 {issues}건" if issues else "→ 이상 없음")
        try:
            notify("\n".join(lines)[:3900])
        except Exception as e:
            log.warning("점검 결과 텔레그램 전송 실패: %s", e)
        print(f"  거래소 {len(actual)}개 · 기록 롱 {len(tracked)} + 모듈 {len(mods)} · 손절 없음 {len(nostop)} · "
              f"거래소에만 {len(only_ex)} · 기록에만 {len(only_rec)} · 방향 {len(wrong)} · 수량 {len(diff)} · 계획 초과 {len(over)}")
        print(f"  → 이상 {issues}건 (상세는 텔레그램으로 보냈습니다)" if issues else "  → 이상 없음 (텔레그램으로도 보냈습니다)")
        return issues

    @staticmethod
    def buy_history_report(ex, since: str = "2026-12-05 00:00") -> int:
        """거래소 체결 내역으로 코인별 매수 주문을 세어 텔레그램으로 보낸다 (`--buy-history`, 읽기 전용).

        로그는 오래되면 사라지지만 거래소 체결 내역은 남는다. 정상이면 한 코인에 매수 주문이 1차·2차 두 번(30%·70%)이고,
        세 번 이상이면 ⚠️ 로 표시한다. 같은 주문의 여러 체결은 한 주문으로 합친다. 시각은 한국 시간.
        숏을 줄인 매수(TIA처럼 반대 방향 주문)는 따로 보여 준다.
        """
        start = int(datetime.strptime(since, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp() * 1000)
        try:
            rows = ex.executions(start, int(time.time() * 1000))
        except Exception as e:
            log.warning("체결 내역 조회 실패 — 로그로 대신 셉니다: %s", e)
            return Trader.buy_history_from_logs(since)
        KST = timezone(timedelta(hours=9))
        orders, reduced = {}, {}
        for r in rows:
            if r.get("side") != "Buy":
                continue
            sym, qty, px = r["symbol"], float(r.get("execQty") or 0), float(r.get("execPrice") or 0)
            ts = int(r.get("execTime") or 0)
            if float(r.get("closedSize") or 0) > 0:               # 숏을 닫은 매수
                reduced.setdefault(sym, []).append(qty)
                continue
            o = orders.setdefault(sym, {}).setdefault(r.get("orderId") or f"{ts}", {"ts": ts, "qty": 0.0, "usd": 0.0})
            o["ts"] = min(o["ts"], ts) if o["ts"] else ts
            o["qty"] += qty
            o["usd"] += qty * px
        lines_by = {}
        for sym, od in orders.items():
            seq = sorted(od.values(), key=lambda o: o["ts"])
            tot_q, tot_u = sum(o["qty"] for o in seq), sum(o["usd"] for o in seq)
            parts = " · ".join(f"{datetime.fromtimestamp(o['ts'] / 1000, KST):%d일%H:%M} {o['qty']:g}" for o in seq)
            lines_by[sym] = (len(seq), f"{sym[:-4]} 매수 {len(seq)}건 [{parts}] 합 {tot_q:g}개 ≈ {tot_u:.1f} USDT")
        odd = sorted(x for x, (n, _) in lines_by.items() if n >= 3)
        ok = sorted(x for x in lines_by if x not in odd)
        head = (f"🧾 매수 체결 ({since} UTC 이후) · 롱 매수 코인 {len(lines_by)}개 · ⚠️ 3건 이상 {len(odd)}개"
                f" (정상 = 1차·2차 2건 이하)")
        lines = [head] + [f"⚠️ {lines_by[x][1]}" for x in odd] + [lines_by[x][1] for x in ok]
        if reduced:
            lines.append("숏을 줄인 매수: " + ", ".join(f"{x[:-4]} {sum(v):g}개" for x, v in sorted(reduced.items())))
        text = "\n".join(lines)
        try:
            for k0 in range(0, len(text), 3800):
                if k0:
                    time.sleep(0.7)
                notify(text[k0:k0 + 3800])
        except Exception as e:
            log.warning("매수 체결 텔레그램 전송 실패: %s", e)
        print(f"  롱 매수 코인 {len(lines_by)}개 · 3건 이상 {len(odd)}개: {', '.join(x[:-4] for x in odd) or '없음'}"
              f"{' · 숏 줄인 매수 ' + ', '.join(x[:-4] for x in reduced) if reduced else ''} (상세는 텔레그램으로 보냈습니다)")
        return len(odd)

    @staticmethod
    def buy_history_from_logs(since: str = "2026-12-05 00:00") -> int:
        """(보조) 서비스 로그에서 코인별 1차·2차 매수 횟수를 센다. 로그가 오래되면 사라질 수 있다.

        정상이면 코인마다 1차 1번, 2차 1번이다. 그보다 많으면 ⚠️ 로 표시한다. 성공한 매수 수량(순서대로)도 같이 보여 준다.
        """
        cp = subprocess.run(["journalctl", "-u", "oversold-bot", "--since", since, "--no-pager", "-a"],
                            capture_output=True, text=True, timeout=180)
        out = cp.stdout
        loglines = out.splitlines()
        first, second = {}, {}
        for sym in re.findall(r"🔔 신호 ([A-Z0-9]+)", out):
            first[sym] = first.get(sym, 0) + 1
        for sym in re.findall(r"🔔 2차 매수 ([A-Z0-9]+)", out):
            second[sym] = second.get(sym, 0) + 1
        qtys = {}
        for sym, q in re.findall(r"(?<!숏 )진입 ([A-Z0-9]+) qty=([0-9.]+) → 성공", out):
            qtys.setdefault(sym, []).append(q)
        syms = sorted(set(first) | set(second) | set(qtys))
        odd = [x for x in syms if first.get(x, 0) > 1 or second.get(x, 0) > 1 or len(qtys.get(x, [])) > 2]
        lines = [f"🧾 매수 기록 ({since} 이후) · 코인 {len(syms)}개 · 정상 외 {len(odd)}개 (정상 = 1차 1회·2차 1회)",
                 f"(로그 {len(loglines)}줄 · 첫 줄 {loglines[0][:15] if loglines else '없음'} · 마지막 {loglines[-1][:15] if loglines else '없음'}"
                 f"{' · 오류 ' + cp.stderr.strip()[:80] if cp.stderr.strip() else ''})"]
        for x in odd + [y for y in syms if y not in odd]:
            mark = "⚠️ " if x in odd else ""
            lines.append(f"{mark}{x[:-4]} 1차 {first.get(x, 0)}회 · 2차 {second.get(x, 0)}회 · 체결 {'+'.join(qtys.get(x, [])) or '-'}")
        text = "\n".join(lines)
        try:
            for k0 in range(0, len(text), 3800):          # 텔레그램 4096자 제한
                if k0:
                    time.sleep(0.7)                       # 순서가 뒤바뀌지 않도록
                notify(text[k0:k0 + 3800])
        except Exception as e:
            log.warning("매수 기록 텔레그램 전송 실패: %s", e)
        print(f"  코인 {len(syms)}개 · 정상 외 {len(odd)}개: {', '.join(x[:-4] for x in odd) or '없음'} (상세는 텔레그램으로 보냈습니다)")
        return len(odd)

    def trim_excess(self, only: set | None = None, dry: bool = False) -> int:
        """중복 매수로 정상 크기보다 커진 롱을 정상 크기로 줄인다 (`--trim-excess`). reduce-only 시장가 매도.

        정상 크기 = 거래 1건 증거금 = 자본 × per_trade(1.5%). 롱(매수, 배율 2배 이상, 봇 종목)만 본다.
        증거금이 정상의 1.2배를 넘으면 정상 수량(= 정상 증거금 × 배율 ÷ 평단)만 남기고 나머지를 판다.
        숏·1배 롱(다이버)은 건드리지 않는다. 목록을 보여 주고 `TRIM` 을 입력해야 주문한다.
        """
        actual = self.ex.positions()
        equity = self.ex.equity()
        norm_im = equity * self.cfg.per_trade
        hist_plan = self._plan_from_executions(actual)
        todo = []
        for sym, v in sorted(actual.items()):
            if sym not in S.SYMBOLS or v["side"] != "Buy" or v["lev"] < 2 or (only and sym not in only):
                continue
            # 정상 크기의 기준: ① 거래소 체결 내역의 첫 매수 주문 ÷ 30% ② 봇 기록의 계획 물량 ③ 지금 자본 × 1.5% × 배율.
            # (자본이 줄어든 뒤에는 자본 기준이 정상 포지션도 커 보이게 만든다.)
            rec = self.st["positions"].get(sym) or {}
            plan = hist_plan.get(sym) or float(rec.get("full_notional") or 0)
            target_notional = plan if plan > 0 else norm_im * v["lev"]
            cur_notional = v["size"] * v["entry"]
            if cur_notional <= 1.2 * target_notional:
                continue
            im = cur_notional / v["lev"]
            spec = self.ex.spec(sym)
            target = round_qty(target_notional / v["entry"], spec, v["entry"])
            excess = round_qty(v["size"] - target, spec)
            if target > 0 and excess > 0:
                todo.append((sym, v, cur_notional / target_notional, target, excess))
        print(f"\n  자본 {equity:,.2f} USDT · 정상 거래 1건 증거금 {norm_im:,.2f} USDT (자본의 {self.cfg.per_trade*100:.1f}%)")
        if not todo:
            print("  정상 크기를 넘는 롱이 없습니다.")
            return 0
        print(f"  정상 크기보다 큰 롱 {len(todo)}개:")
        print(f"    {'종목':11s}{'현재 수량':>10s}{'정상 수량':>10s}{'줄일 수량':>10s}{'배율':>5s}{'정상의':>7s}")
        for sym, v, ratio, target, excess in todo:
            print(f"    {sym:11s}{v['size']:>10g}{target:>10g}{excess:>10g}{v['lev']:>4g}x{ratio:>6.1f}x")
        # 긴 목록은 화면 캡처 대신 텔레그램으로도 보낸다 (한 줄에 한 종목)
        lines = [f"📋 정상보다 큰 롱 {len(todo)}개 (정상 증거금 {norm_im:,.1f} USDT)"]
        lines += [f"{sym[:-4]} {v['size']:g}→{target:g} (−{excess:g}) · {v['lev']:g}x · 정상의 {ratio:.1f}배"
                  for sym, v, ratio, target, excess in todo]
        try:
            notify("\n".join(lines)[:3900])
        except Exception:
            pass
        if dry:
            print("\n  (--dry-run: 목록만 보여 줬습니다. 주문은 내지 않았습니다. 같은 목록을 텔레그램으로도 보냈습니다.)")
            return 0
        if input("\n  위 수량만큼 시장가로 팔아 정상 크기로 줄입니다. 진행하려면 TRIM 입력: ").strip() != "TRIM":
            print("  중단했습니다.")
            return 0
        done = 0
        for sym, v, ratio, target, excess in todo:
            try:
                ok = self.ex.close_long(sym, excess, "중복 매수분 정리")
            except Exception as e:
                log.error("  %s 정리 실패: %s", sym, e)
                ok = False
            print(f"    {sym:11s} {excess:g}개 매도 → {'성공' if ok else '실패'}")
            done += bool(ok)
        print(f"\n  {done}/{len(todo)}개 정리. 봇을 시작하면 기록 수량을 거래소에 맞춥니다.")
        return done

    def _relock_after_loss(self, sym: str, p: dict) -> str:
        """거래소가 롱을 손실로 닫았으면(4배 강제청산) 재매수를 잠근다.

        백테스트(ml/per_coin_rules.sim)는 강제청산을 따로 다루지 않는다 — 손익만
        증거금 전부로 자르고, 거래 자체는 -40% 손절·익절·60봉까지 열린 것으로
        본다. 그동안 그 코인은 다시 사지 않는다. 실거래는 -24.5%에서 강제청산되면
        포지션이 사라지므로, 막지 않으면 폭락 중에 같은 코인을 또 사서 또
        청산된다 — 2017~ 36배가 23배로 깎이는 차이다 (2026-10-19 확인).

        그래서 잠금은 백테스트에서 그 거래가 끝났을 시점까지다: 진입 후 60봉,
        또는 그 전에 가격이 -40% 손절선이나 볼린저 상단(익절)에 닿을 때.
        익절로 닫힌 거래와 2배(손절이 청산보다 먼저 걸린다)는 잠그지 않는다.
        """
        if (p.get("lev") or self.cfg.leverage) < 3 or "entry_bar" not in p:
            return ""
        try:
            last = float(self.ex.klines(sym, limit=2)[-1][4])
        except Exception:
            last = 0.0                     # 모르면 잠근다 — 다시 사는 쪽이 더 위험하다
        if last and last >= p["entry"]:
            return ""                      # 이익 쪽에서 닫혔다 = 익절
        until = int(p["entry_bar"]) + S.HOLD_BARS * BAR_MS
        self.st.setdefault("relock", {})[sym] = {
            "until": until, "entry": p["entry"], "stop": p.get("stop") or S.stop_price(p["entry"])}
        return datetime.fromtimestamp(until / 1000, timezone.utc).strftime("%m-%d %H시(UTC)")

    def _relocked(self, sym: str, bar_time: int, closes: list, confirmed: list) -> bool:
        """잠금 중이면 True. 백테스트에서 그 거래가 끝났을 조건이면 풀어준다."""
        lk = self.st.get("relock", {}).get(sym)
        if not lk:
            return False
        hi, lo = float(confirmed[-1][2]), float(confirmed[-1][3])
        tp = S.take_profit_price(closes, lk["entry"])
        if bar_time >= lk["until"] or lo <= lk["stop"] or (tp and hi >= tp):
            self.st["relock"].pop(sym, None)
            save_state(self.st)
            log.info("  %s 재매수 잠금 해제", sym)
            return False
        return True

    def _guard(self, equity: float) -> bool:
        """차단기. False면 신규 진입 금지 — 보유 중인 포지션은 건드리지
        않는다(시간 청산으로 자연스럽게 정리된다). 백테스트와 같은
        모양을 유지하려면 여기서 강제청산을 하면 안 된다: 검증한 차단기
        (ml/sim_correct.py, ml/path_to_100x.py)는 트리거 시점에 열려
        있던 포지션을 그대로 두고 신규 진입만 막는다."""
        st = self.st
        now = datetime.now(timezone.utc)
        today = now.strftime("%Y-%m-%d")
        if st.get("day") != today:
            st["day"] = today
            st["day_start_equity"] = equity
        st["peak_equity"] = max(st.get("peak_equity", 0.0), equity)

        halted_until = st.get("halted_until")
        if halted_until:
            until = datetime.fromisoformat(halted_until)
            if now < until:
                remain = (until - now).total_seconds() / 86400
                log.warning("차단기 재개까지 %.1f일 남음 — 신규 진입 중단, 보유분은 정상 청산", remain)
                return False
            log.info("차단기 %d일 경과 — 신규 진입 재개", self.cfg.halt_cooldown_days)
            st["halted_until"] = None
            save_state(st)

        if equity < self.cfg.min_equity:
            log.error("자본 %.2f USDT 가 최소치 미만 — 진입 중단", equity)
            return False
        peak = st["peak_equity"]
        if peak > 0 and (1 - equity / peak) >= self.cfg.max_drawdown:
            until = now + timedelta(days=self.cfg.halt_cooldown_days)
            st["halted_until"] = until.isoformat()
            st["halt_count"] = st.get("halt_count", 0) + 1
            st["peak_equity"] = equity   # 여기서부터 새로 고점을 잡는다(백테스트와 동일)
            save_state(st)
            log.error("🛑 최대낙폭 %.1f%% 도달 — %d일간 신규 진입 중단(%d번째). "
                      "보유분은 강제청산하지 않고 시간청산으로 정리한다.",
                      (1 - equity / peak) * 100, self.cfg.halt_cooldown_days, st["halt_count"])
            return False
        d0 = st.get("day_start_equity", equity)
        if d0 > 0 and (1 - equity / d0) >= self.cfg.daily_loss:
            log.warning("오늘 손실 %.1f%% — 신규 진입만 중단 (보유분은 계획대로 청산)",
                        (1 - equity / d0) * 100)
            return False
        return True

    def close_all(self, reason: str):
        for sym, p in list(self.st["positions"].items()):
            spec = self.ex.spec(sym)
            if self.ex.close_long(sym, round_qty(p["qty"], spec), reason):
                self.st["positions"].pop(sym, None)
        for sym, p in list(self.st.get("mod_positions", {}).items()):
            self._close_mod(sym, p, reason)      # 숏은 매수로 닫는다
        save_state(self.st)

    def _try_scale_in(self, sym: str, p: dict, price: float) -> None:
        """1차만 체결된 포지션의 2차 매수 트리거를 확인하고, 걸렸으면 채운다.

        시장가 주문이라 "저가가 트리거를 스쳤다"만으로 쏘면 안 된다 —
        확인하는 시점에 이미 되돌아와 있으면 1차보다 비싸게 사게 되고,
        그건 분할매수의 목적(평단을 낮춘다)을 정확히 거스른다. 이게
        ml/scale_in.py에서 시간분할이 전부 손해였던 것과 같은 실패
        모양이다. 그래서 "지금 가격"이 트리거 이하일 때만 쏜다.
        폴링 사이에 스쳤다가 돌아온 저가는 놓친다 — 놓치는 쪽이
        평단을 더 나쁘게 만드는 쪽보다 항상 안전하다.
        """
        if sym in self.ex.delisting():
            return
        if price > p["trigger"]:
            return
        # 거래소 실제 포지션이 이미 계획한 전체 물량에 가까우면 2차를 사지 않는다 — 중복 매수로 커진 포지션에
        # (기록은 아직 1차로 남아 있어도) 또 사서 정상 크기를 넘기지 않도록 한다 (2026-12-06).
        lp = getattr(self, "_live_pos", {}).get(sym)
        if lp and p.get("full_notional") and lp["size"] * lp["entry"] >= 0.9 * p["full_notional"]:
            log.info("  %s 거래소 포지션이 이미 계획 물량(%.0f%%) 이상 — 2차 매수를 건너뛰고 2차 완료로 기록",
                     sym, lp["size"] * lp["entry"] / p["full_notional"] * 100)
            p["tranche"] = 2
            save_state(self.st)
            return
        notional2 = p["full_notional"] * (1 - S.SCALE_IN_FIRST_FRAC)
        spec = self.ex.spec(sym)
        qty2 = round_qty(notional2 / price, spec, price)
        if qty2 <= 0:
            return
        new_entry = S.blended_entry(p["entry"], p["qty"], price, qty2)
        new_stop = S.stop_price(new_entry)
        log.info("🔔 2차 매수 %s  트리거 %.6g 이하 확인(현재 %.6g)  →  +%.6g USDT (%.4g개)",
                 sym, p["trigger"], price, notional2, qty2)
        if self._safe_order(sym, "long", self._open_long_labeled, sym, qty2, new_stop, None, "2차"):
            p["qty"] = p["qty"] + qty2
            p["entry"] = new_entry
            p["stop"] = new_stop
            p["notional"] = p["notional"] + notional2
            p["tranche"] = 2
            save_state(self.st)

    def _sync_tp(self, sym: str, p: dict, closes: list) -> None:
        """볼린저 상단은 봉마다 움직인다. 매 점검마다 다시 계산해 건다.

        상단이 평단 아래면 목표로 쓸 수 없으므로(손실 확정 주문이 된다)
        그때는 걸지 않고 시간청산에 맡긴다.
        """
        tp = S.take_profit_price(closes, p["entry"])
        if tp is None:
            return
        have = p.get("tp") or 0.0
        if have > 0 and abs(tp / have - 1) <= 0.005:
            return                              # 반올림 수준의 차이는 그대로 둔다
        if self.ex.set_stop(sym, p["stop"], take_profit=tp):
            p["tp"] = tp
            save_state(self.st)

    # ── 일봉 계열 모듈 (주봉 숏 · 상승 다이버전스) ────────────────
    def _mod_gross(self) -> float:
        return sum(p["reserved"] for p in self.st.get("mod_positions", {}).values())

    def _open_long_labeled(self, sym: str, qty: float, stop: float, take_profit, label: str) -> bool:
        """롱 매수 + 텔레그램에 '1차'/'2차'를 구분해 알린다. label 을 모르는 거래소 객체(테스트용 가짜)에는 label 없이 부른다."""
        fn = self.ex.open_long
        kw = {"take_profit": take_profit} if take_profit is not None else {}
        try:
            if "label" in inspect.signature(fn).parameters:
                kw["label"] = label
        except (TypeError, ValueError):
            pass
        return fn(sym, qty, stop, **kw)

    def _margin_used(self) -> float:
        """열린 증거금 합(USDT). 봇 기록 기준(롱은 예약 명목 ÷ 배율 — 아직 안 산 2차분 포함, 숏·다이버·급락반등은 1배)과
        거래소가 말하는 실제 증거금(positionIM) 중 큰 쪽을 쓴다. 기록이 틀어져도 모자라게 세지 않도록."""
        longs = sum(p["reserved"] / (p.get("lev") or self.cfg.leverage) for p in self.st["positions"].values())
        booked = longs + self._mod_gross()
        live = sum(float(v.get("im") or 0) for v in getattr(self, "_live_pos", {}).values())
        return max(booked, live)

    def _exchange_has(self, sym: str) -> bool:
        """거래소에 이 종목 포지션이 이미 있는가(롱·숏 모두). 봇 기록과 무관하게 새 주문을 막는 마지막 안전장치.

        단방향 모드에서 반대 방향 주문은 기존 포지션을 줄이고, 같은 방향 주문은 합쳐진다. 그리고 주문 전에
        배율을 바꾸면 기존 포지션 배율도 바뀐다(TIA 숏이 2배로 바뀜). 그래서 있으면 아예 건드리지 않는다.
        """
        return bool(getattr(self.ex, "live", False)) and sym in getattr(self, "_live_pos", {})

    def _note_once(self, sym: str, kind: str, text: str) -> None:
        """같은 종목·종류의 진입 건너뜀/실패 알림은 하루(UTC) 한 번만 보낸다."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        notes = {k: v for k, v in self.st.get("skip_notes", {}).items() if k.startswith(today)}
        key = f"{today}:{kind}:{sym}"
        if key not in notes:
            notes[key] = 1
            notify(text)
        self.st["skip_notes"] = notes
        save_state(self.st)

    def _margin_ok(self, sym: str, kind: str, new_margin: float, equity: float) -> bool:
        used = self._margin_used()
        if equity > 0 and used + new_margin <= MARGIN_CAP * equity:
            return True
        msg = (f"⏭ {NAME_KIND.get(kind, kind)} 신호 {sym} 건너뜀 — 증거금 부족 "
               f"(사용 중 {used / equity * 100 if equity else 0:.0f}% + 새 {new_margin / equity * 100 if equity else 0:.0f}% "
               f"> 상한 {MARGIN_CAP * 100:.0f}%)")
        log.info("  %s", msg)
        self._note_once(sym, kind, msg)
        return False

    def _safe_order(self, sym: str, kind: str, fn, *args, **kw) -> bool:
        """주문 예외(110007 등)가 점검 전체를 끊지 않게 한다. 실패하면 그 신호만 건너뛴다."""
        try:
            return bool(fn(*args, **kw))
        except Exception as e:
            log.error("  %s %s 주문 실패 — 이 신호만 건너뜁니다: %s", sym, kind, e)
            self._note_once(sym, kind, f"❗ {NAME_KIND.get(kind, kind)} 주문 실패 {sym}: {str(e)[:120]} — 이 신호만 건너뜀")
            return False

    def _held_symbols(self) -> set:
        """한 종목을 두 모듈이 동시에 잡지 않는다 (백테스트도 그렇다)."""
        return set(self.st["positions"]) | set(self.st.get("mod_positions", {}))

    def _close_mod(self, sym: str, p: dict, reason: str) -> bool:
        spec = self.ex.spec(sym)
        q = round_qty(p["qty"], spec)
        if not q:
            log.error("  %s 청산 수량이 0 — 수동 확인 필요", sym)
            return False
        fn = self.ex.close_short if p["side"] == "Sell" else self.ex.close_long
        if not fn(sym, q, reason):
            return False
        self.st["mod_positions"].pop(sym, None)
        save_state(self.st)
        return True

    def _daily_pass(self, equity: float, can_enter: bool) -> None:
        """하루 한 번만 도는 계열. 일봉을 받아 숏·다이버전스를 판정한다.

        4시간봉 롱은 tick()마다 돌지만 이쪽은 일봉·주봉이라 하루에 한 번
        이상 볼 이유가 없다. 42종 일봉 조회가 가볍지도 않다.
        """
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if self.st.get("last_daily_scan") == today:
            return
        mode = REG.read()["mode"]
        mods = self.st.setdefault("mod_positions", {})
        log.info("일봉 계열 점검 — 보유 %d건 · %s", len(mods), REG.describe())

        opened_short_this_pass = 0
        gross = sum(p["reserved"] for p in self.st["positions"].values()) + self._mod_gross()
        cap = equity * self.cfg.max_gross * self.cfg.leverage

        for sym in S.SYMBOLS:
            try:
                d = self.ex.daily(sym)
            except Exception as e:
                log.warning("%s 일봉 조회 실패: %s", sym, e)
                continue
            if len(d) < 60:
                continue
            last_bar = int(pd.Timestamp(d["dt"].iloc[-1]).value // 10**6)

            # ① 보유분 — 시간 청산
            p = mods.get(sym)
            if p is not None and p["kind"] == "crash":
                continue          # 급락반등은 4시간봉이라 tick()이 관리한다
            if p is not None:
                now_bar = last_bar
                if p["kind"] == "short":
                    # 확정된 주봉만 센다. 진행 중인 주의 라벨은 미래
                    # 월요일이라 그대로 쓰면 한 봉 일찍 닫는다.
                    w = MOD.to_weekly(d, drop_partial=True)
                    if len(w) == 0:
                        continue
                    now_bar = int(pd.Timestamp(w["dt"].iloc[-1]).value // 10**6)
                held = MOD.bars_since(p["kind"], p["signal_bar"], now_bar)
                if MOD.should_exit(p["kind"], p["signal_bar"], now_bar):
                    if self._close_mod(sym, p, f"{held}봉 경과"):
                        gross -= p["reserved"]
                else:
                    px = float(d["close"].iloc[-1])
                    sgn = -1 if p["side"] == "Sell" else 1
                    log.info("  보유 %s [%s] %d/%d봉  진입 %.6g  현재 %.6g (%.1f%%)",
                             sym, p["kind"], held, MOD.hold_bars(p["kind"]),
                             p["entry"], px, sgn * (px / p["entry"] - 1) * 100)
                continue

            # ② 신규 판정
            if not can_enter or sym in self._held_symbols() or sym in self.ex.delisting():
                continue
            if self._exchange_has(sym):
                continue          # 거래소에 이미 포지션이 있다 (롱·숏 불문) — 건드리지 않는다
            sig = None
            if REG.enabled("short", mode):
                sig = MOD.evaluate_short(sym, d)
                if sig and opened_short_this_pass >= MOD.SHORT_MAX_CONCURRENT:
                    # 2020-03-23에 숏 2건이 동시에 터져 그 주가 -76.7%p였다.
                    log.info("  숏 신호 %s — 이번 주 동시 진입 상한으로 건너뜀", sym)
                    sig = None
            if sig is None and REG.enabled("div", mode):
                sig = MOD.evaluate_div(sym, d)
            if sig is None:
                continue

            frac = (self.cfg.per_trade_short if sig.kind == "short"
                    else self.cfg.per_trade_div)
            notional = equity * frac          # 숏·다이버는 배율 1배
            if gross + notional > cap:
                log.info("  %s 신호 %s — 총노출 상한 초과로 건너뜀", sig.kind, sym)
                continue
            px = float(d["close"].iloc[-1])
            spec = self.ex.spec(sym)
            qty = round_qty(notional / px, spec, px)
            if qty <= 0:
                log.info("  %s 신호 %s — 수량이 최소주문량 미만", sig.kind, sym)
                continue
            stop = MOD.stop_price(px, sig.side, MOD.stop_pct(sig.kind))
            log.info("🔔 %s 신호 %s  종가 %.6g  →  %.2f USDT (%.4g개) · 손절 %.6g",
                     sig.kind, sym, px, notional, qty, stop)
            if not self._margin_ok(sym, sig.kind, notional, equity):
                continue
            self.ex.set_leverage(sym, 1)
            if not self.ex.set_isolated(sym, 1):
                log.error("  %s 격리마진 전환 실패 — 진입을 건너뜁니다", sym)
                continue
            fn = self.ex.open_short if sig.side == "Sell" else self.ex.open_long
            if self._safe_order(sym, sig.kind, fn, sym, qty, stop):
                mods[sym] = {"kind": sig.kind, "side": sig.side, "qty": qty,
                             "entry": px, "stop": stop, "signal_bar": sig.bar_time,
                             "reserved": notional,
                             "opened_at": datetime.now(timezone.utc).isoformat()}
                gross += notional
                if sig.kind == "short":
                    opened_short_this_pass += 1
                save_state(self.st)

        self.st["last_daily_scan"] = today
        save_state(self.st)

    def _try_crash(self, sym: str, closes: list, bar_time: int,
                   equity: float, gross: float, cap: float) -> bool:
        """급락반등 진입. 익절·손절을 함께 걸어 거래소에 맡긴다."""
        notional = equity * self.cfg.per_trade_crash      # 배율 1배
        if self._exchange_has(sym):
            return False
        if gross + notional > cap:
            log.info("  급락반등 신호 %s — 총노출 상한 초과로 건너뜀", sym)
            return False
        price = float(closes[-1])
        spec = self.ex.spec(sym)
        qty = round_qty(notional / price, spec, price)
        if qty <= 0:
            log.info("  급락반등 신호 %s — 수량이 최소주문량 미만", sym)
            return False
        drop = (closes[-1] / closes[-2] - 1) * 100
        tp = price * (1 + MOD.CRASH_TP / 100)
        sl = price * (1 - MOD.CRASH_SL / 100)
        log.info("🔔 급락반등 %s  한 봉 %.1f%%  종가 %.6g  →  %.2f USDT (%.4g개)"
                 "  · 목표 %.6g (+%.0f%%) · 손절 %.6g (-%.0f%%)",
                 sym, drop, price, notional, qty, tp, MOD.CRASH_TP,
                 sl, MOD.CRASH_SL)
        self.ex.set_leverage(sym, 1)
        if not self.ex.set_isolated(sym, 1):
            log.error("  %s 격리마진 전환 실패 — 진입을 건너뜁니다", sym)
            return False
        if not self._margin_ok(sym, "crash", notional, equity):
            return False
        if not self._safe_order(sym, "crash", self.ex.open_bracket, sym, qty, sl, tp):
            return False
        self.st.setdefault("mod_positions", {})[sym] = {
            "kind": "crash", "side": "Buy", "qty": qty, "entry": price,
            "stop": sl, "tp": tp, "signal_bar": bar_time,
            "reserved": notional,
            "opened_at": datetime.now(timezone.utc).isoformat()}
        save_state(self.st)
        return True

    def _verify_stops(self, positions: dict) -> None:
        """거래소에 손절이 실제로 걸려 있는지 매 점검마다 확인한다.

        진입 주문에 stopLoss를 실어 보내지만 그게 무시되거나 나중에
        취소되는 일이 있다. 손절이 없는 줄 모르고 도는 것이 이 봇에서
        가장 크게 잃는 경로다 — -40%에서 끊기라고 설계한 포지션이
        배율 2배 기준 -49.5% 강제청산까지 간다. 백테스트는 손절이
        항상 걸려 있다고 가정하므로, 그 가정이 깨지면 검증한 것과
        다른 것을 굴리는 셈이다.

        0.5% 이상 어긋나면 다시 건다. 가격 소수점 반올림 때문에
        완전히 같을 수는 없다.
        """
        if not positions:
            return
        try:
            live_pos = self.ex.positions()
        except Exception as e:
            log.warning("포지션 조회 실패 — 손절 확인을 건너뜁니다: %s", e)
            return
        for sym, p in positions.items():
            lp = live_pos.get(sym)
            if lp is None:
                continue                       # reconcile이 따로 처리한다
            want = p["stop"]
            have = lp.get("stop", 0.0)
            want_tp = p.get("tp") or None
            have_tp = lp.get("tp", 0.0)
            sl_ok = have > 0 and abs(have / want - 1) <= 0.005
            tp_ok = want_tp is None or (have_tp > 0 and abs(have_tp / want_tp - 1) <= 0.005)
            if sl_ok and tp_ok:
                continue
            if not sl_ok:
                log.error("  ⚠️ %s 손절이 %s (기대 %.6g) — 다시 겁니다",
                          sym, f"{have:.6g}" if have > 0 else "없음", want)
            if not tp_ok:
                log.error("  ⚠️ %s 익절이 %s (기대 %.6g) — 다시 겁니다",
                          sym, f"{have_tp:.6g}" if have_tp > 0 else "없음", want_tp)
            self.ex.set_stop(sym, want, take_profit=want_tp)

    def _manage_shorts(self) -> None:
        """주봉 숏 두 가지를 5분마다 챙긴다 (2026-11-23).

        ① 거래소 손절을 진입 평단 +40% 로 맞춘다. 이미 열린 포지션(+50%로 들어간 것)도 고친다.
        ② 트레일: 진입가 -25% 이하까지 내려간 적이 있고 지금가가 그 최저가 +12% 이상이면 시장가 청산.
        최저가는 진입 이후 4시간봉 저가(진행 중 봉 포함)와 상태에 저장한 값 중 낮은 것.
        """
        mods = self.st.get("mod_positions", {})
        shorts = {s: p for s, p in mods.items() if p.get("kind") == "short"}
        if not shorts:
            return
        try:
            live_pos = self.ex.positions()
        except Exception as e:
            log.warning("포지션 조회 실패 — 숏 손절·트레일 점검을 건너뜁니다: %s", e)
            return
        for sym, p in list(shorts.items()):
            lp = live_pos.get(sym)
            if self.ex.live and lp is None:
                continue                       # reconcile이 따로 처리한다
            entry = lp["entry"] if lp else p["entry"]
            if (os.getenv("OS_RESTORE_SHORT_LEV", "0") == "1"
                    and lp and lp.get("lev") and abs(lp["lev"] - 1.0) > 1e-9):
                # 기본은 꺼 둔다(사용자 지시 2026-12-05: 수익 중인 TIA 숏을 1배로 돌리지 말 것).
                # 켜면 숏이 1배가 아닐 때 하루 한 번 1배로 되돌린다.
                today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                tried = getattr(self, "_lev_try", {})
                if tried.get(sym) != today:
                    tried[sym] = today
                    self._lev_try = tried
                    log.warning("  🔧 %s 숏 배율 %gx → 1x 로 되돌립니다", sym, lp["lev"])
                    self.ex.set_leverage(sym, 1)
            want = MOD.stop_price(entry, "Sell", MOD.SHORT_STOP)
            have = lp.get("stop", 0.0) if lp else want
            if have <= 0 or abs(have / want - 1) > 0.005:
                log.warning("  🔧 %s 숏 손절 %s → %.6g (평단 %.6g +%g%%)", sym,
                            f"{have:.6g}" if have > 0 else "없음", want, entry, MOD.SHORT_STOP)
                if self.ex.set_stop(sym, want):
                    p["stop"] = want
                    save_state(self.st)
            try:
                rows = self.ex.klines(sym)
            except Exception as e:
                log.warning("%s 트레일 점검용 조회 실패: %s", sym, e)
                continue
            if not rows:
                continue
            if not p.get("opened_at"):
                continue                       # 진입 시각을 모르면 진입 전 저가를 섞을 수 있어 트레일은 건너뛴다
            opened = datetime.fromisoformat(p["opened_at"]).timestamp() * 1000
            since = [r for r in rows if int(r[0]) + BAR_MS > opened]
            if not since:
                continue
            price = float(rows[-1][4])
            low = min([float(r[3]) for r in since] + ([p["low"]] if p.get("low") else []))
            if p.get("low") != low:
                p["low"] = low
                save_state(self.st)
            if MOD.trail_hit(entry, low, price):
                log.info("🔔 숏 트레일 청산 %s  최저 %.6g (평단 대비 %.1f%%) → 현재 %.6g (+%.1f%%)",
                         sym, low, (low / entry - 1) * 100, price, (price / low - 1) * 100)
                self._close_mod(sym, p, f"트레일 (최저 {(low/entry-1)*100:.0f}% 후 +{(price/low-1)*100:.0f}%)")

    def _update_auto_bear(self) -> bool:
        """하루 한 번 BTC 일봉으로 자동 폭락장 상태를 갱신하고 돌려준다."""
        ab = self.st.setdefault("auto_bear", {"on": False, "day": "", "r60": None})
        if not self.cfg.bear_leverage:
            return False
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if ab.get("day") == today:
            return bool(ab.get("on"))
        try:
            d = self.ex.daily("BTCUSDT", limit=REG.AUTO_BEAR_N + 10)   # 확정봉만 (어제 종가까지)
            c = d["close"].values
            if len(c) <= REG.AUTO_BEAR_N:
                return bool(ab.get("on"))
            r60 = (c[-1] / c[-1 - REG.AUTO_BEAR_N] - 1) * 100
        except Exception as e:
            log.warning("자동 폭락장 판단 실패 — 어제 상태를 쓴다: %s", e)
            return bool(ab.get("on"))
        prev = bool(ab.get("on"))
        prev_mid = REG.mid_regime(ab.get("r60"))
        on = REG.auto_bear_update(prev, r60)
        ab.update(on=on, day=today, r60=round(float(r60), 2))
        mid = REG.mid_regime(r60)
        if mid != prev_mid and not on:
            msg = (f"ℹ️ 횡보·약상승 구간 (BTC 60일 {r60:+.1f}%) — 새 롱은 {self.cfg.bear_leverage:g}배로 들어갑니다."
                   if mid else f"ℹ️ 횡보·약상승 구간 벗어남 (BTC 60일 {r60:+.1f}%) — 새 롱은 다시 {self.cfg.leverage:g}배.")
            log.warning(msg); notify(msg)
        if on != prev:
            msg = (f"⚠️ 자동 폭락장 진입 — BTC 60일 {r60:+.1f}%. 새 롱은 {self.cfg.bear_leverage:g}배로 들어갑니다."
                   if on else f"✅ 자동 폭락장 해제 — BTC 60일 {r60:+.1f}%. 새 롱은 다시 {self.cfg.leverage:g}배.")
            log.warning(msg); notify(msg)
        save_state(self.st)
        return on

    def _long_leverage(self, bear_on: bool, crash_on: bool) -> tuple:
        """새 롱 배율과 횡보·약상승 여부. 폭락장·급락 창·횡보·약상승 중 하나면 낮은 배율(2배)."""
        mid_on = bool(self.cfg.bear_leverage) and REG.mid_regime(self.st.get("auto_bear", {}).get("r60"))
        low = bear_on or crash_on or mid_on
        return (self.cfg.bear_leverage if low else self.cfg.leverage), mid_on

    def _update_crash_window(self, now_ms: int) -> bool:
        """BTC 4시간봉으로 급락을 감지하고, 3일 창 안이면 True."""
        cw = self.st.setdefault("crash", {"until": 0, "bar": 0, "drop": None})
        if not self.cfg.bear_leverage:
            return False
        try:
            rows = self.ex.klines("BTCUSDT", limit=REG.CRASH_BARS + 2)
            last_open = int(rows[-1][0])
            confirmed = rows[:-1] if now_ms < last_open + BAR_MS else rows
            bar = int(confirmed[-1][0])
            drop = REG.crash_drop([float(r[4]) for r in confirmed])
        except Exception as e:
            log.warning("급락 감지 실패 — 이전 상태를 쓴다: %s", e)
            return now_ms < cw.get("until", 0)
        if drop is not None and bar != cw.get("bar"):
            cw["bar"] = bar
            if drop <= REG.CRASH_DROP:
                until = bar + REG.CRASH_DAYS * 86_400_000
                was = now_ms < cw.get("until", 0)
                cw.update(until=max(until, cw.get("until", 0)), drop=round(drop, 2))
                if not was:
                    msg = (f"⚡ BTC 급락 감지 — 24시간 최고 대비 {drop:.1f}%. "
                           f"{REG.CRASH_DAYS}일 동안 새 롱은 {self.cfg.bear_leverage:g}배로 들어갑니다.")
                    log.warning(msg); notify(msg)
            save_state(self.st)
        return now_ms < cw.get("until", 0)

    def tick(self):
        self.reconcile(startup=False)
        equity = self.ex.equity()
        can_enter = self._guard(equity)
        positions = self.st["positions"]
        now_ms = int(time.time() * 1000)

        # 총노출은 "지금까지 순회하며 본 것"이 아니라 "현재 열려 있는
        # 전부"로 시작해야 한다. S.SYMBOLS는 고정된 순서(알파벳)라서,
        # 0.0에서 시작해 순회하며 누적하면 이미 열려 있는 포지션이
        # 이번 순회 뒤쪽 심볼일 경우 앞쪽 심볼의 신규 진입 판정 시점에는
        # 아직 그 노출이 안 잡힌다 — cap을 넘겨서 진입을 허용하게 된다
        # (test_replay.py가 실제로 잡아냈다: cap 2990인데 예약합 4036).
        # 모듈(숏·다이버) 노출도 같은 지갑에서 나간다 — 함께 세야 한다.
        gross = (sum(p["reserved"] for p in positions.values()) + self._mod_gross())
        mods = self.st.get("mod_positions", {})
        log.info("자본 %.2f USDT · 롱 %d종목 + 모듈 %d건 · 노출 %.0f%% · %s",
                 equity, len(positions), len(mods),
                 gross / equity * 100 if equity else 0,
                 "진입 가능" if can_enter else "진입 중단")

        self._verify_stops(positions)
        self._manage_shorts()
        bear_on = self._update_auto_bear()
        crash_on = self._update_crash_window(now_ms)
        long_lev, mid_on = self._long_leverage(bear_on, crash_on)
        if mid_on and not bear_on:
            log.info("  횡보·약상승 구간 (BTC 60일 %+.1f%%) — 새 롱 %g배",
                     self.st["auto_bear"].get("r60") or 0, long_lev)
        if bear_on:
            log.info("  자동 폭락장 (BTC 60일 %+.1f%%) — 새 롱 %g배",
                     self.st["auto_bear"].get("r60") or 0, long_lev)
        if crash_on:
            log.info("  급락 감지 창 (%s까지) — 새 롱 %g배",
                     datetime.fromtimestamp(self.st["crash"]["until"] / 1000, timezone.utc)
                     .strftime("%m-%d %H시"), long_lev)
        self._daily_pass(equity, can_enter)

        for sym in S.SYMBOLS:
            try:
                rows = self.ex.klines(sym)
            except Exception as e:
                log.warning("%s 조회 실패: %s", sym, e)
                continue
            if self.dump:
                dump_candles(sym, rows)
            if len(rows) < S.MA_PERIOD + 2:
                continue

            # 마지막 봉은 진행 중일 수 있다 — 확정봉만 쓴다
            last_open = int(rows[-1][0])
            confirmed = rows[:-1] if now_ms < last_open + BAR_MS else rows
            closes = [float(r[4]) for r in confirmed]
            bar_time = int(confirmed[-1][0])
            price = float(rows[-1][4])

            # ① 보유분 처리 — 시간 청산 또는 2차 분할매수 트리거
            # (노출은 "예약액" reserved = 1차+2차 전체 물량 기준이고,
            # 이미 tick() 맨 앞에서 현재 열린 전 종목분을 gross에 합쳐
            # 뒀다. 여기서 또 더하면 중복 계산이다 — 청산될 때만 뺀다.)
            # 급락반등은 익절·손절이 거래소에 걸려 있다. 봇이 할 일은
            # 시간청산뿐이고, 거래소가 이미 닫았으면 reconcile이 치운다.
            cp = self.st.get("mod_positions", {}).get(sym)
            if cp is not None and cp["kind"] == "crash":
                held = (bar_time - cp["signal_bar"]) // BAR_MS
                if held >= MOD.CRASH_MAX_BARS:
                    if self._close_mod(sym, cp, f"{held}봉 경과"):
                        gross -= cp["reserved"]
                else:
                    log.info("  보유 %s [급락반등] %d/%d봉  진입 %.6g  현재 %.6g (%.1f%%)"
                             "  목표 %.6g  손절 %.6g",
                             sym, held, MOD.CRASH_MAX_BARS, cp["entry"], price,
                             (price / cp["entry"] - 1) * 100, cp["tp"], cp["stop"])
                continue

            if sym in positions:
                p = positions[sym]
                held = (bar_time - p["entry_bar"]) // BAR_MS
                if S.should_exit(held):
                    spec = self.ex.spec(sym)
                    q = round_qty(p["qty"], spec)
                    if q and self.ex.close_long(sym, q, f"{held}봉 경과"):
                        positions.pop(sym)
                        gross -= p["reserved"]
                        save_state(self.st)
                else:
                    if p["tranche"] == 1:
                        self._try_scale_in(sym, p, price)
                    self._sync_tp(sym, p, closes)
                    tp = p.get("tp")
                    log.info("  보유 %s %d/%d봉 · %d/2차  평단 %.6g  현재 %.6g (%.1f%%)%s",
                             sym, held, S.HOLD_BARS, p["tranche"], p["entry"], price,
                             (price / p["entry"] - 1) * 100,
                             f"  목표 {tp:.6g} (+{(tp/p['entry']-1)*100:.1f}%)" if tp else "")
                continue

            # ② 신규 진입 판정
            if not can_enter:
                continue
            if sym in self.st.get("mod_positions", {}):
                continue          # 숏·다이버가 이미 잡고 있는 종목
            if self._relocked(sym, bar_time, closes, confirmed):
                continue          # 4배 강제청산 뒤 — 백테스트에선 아직 그 거래가 열려 있다
            if sym in self.ex.delisting():
                continue          # 상장폐지 예정 — 급락을 사면 안 되는 자리
            if not REG.enabled("long"):
                continue
            sig = S.evaluate(sym, closes, bar_time)
            if sig is None:
                # 과매도 롱 신호가 없으면 급락반등을 본다.
                # 둘 다 4시간봉이고 방향도 같아서 한 종목에 하나만 잡는다.
                if (REG.enabled("crash")
                        and MOD.crash_signal(closes)
                        and self._try_crash(sym, closes, bar_time, equity,
                                            gross, cap=equity * self.cfg.max_gross
                                            * self.cfg.leverage)):
                    gross += equity * self.cfg.per_trade_crash
                continue
            full_notional = equity * self.cfg.per_trade * long_lev
            cap = equity * self.cfg.max_gross * self.cfg.leverage
            if gross + full_notional > cap:
                log.info("  신호 %s (%.1f%%) — 총노출 상한 초과로 건너뜀", sym, sig.vs_ma20)
                continue
            notional1 = full_notional * S.SCALE_IN_FIRST_FRAC
            spec = self.ex.spec(sym)
            qty1 = round_qty(notional1 / price, spec, price)
            if qty1 <= 0:
                log.info("  신호 %s — 1차 수량이 최소주문량 미만", sym)
                continue
            stop1 = S.stop_price(price)
            tp1 = S.take_profit_price(closes, price)
            trigger = S.scale_in_trigger_price(price)
            log.info("🔔 신호 %s  종가 %.6g  20MA대비 %.1f%%  →  1차 진입 %.6g USDT (%.4g개)"
                     "  · 2차 트리거 %.6g%s", sym, sig.close, sig.vs_ma20, notional1, qty1, trigger,
                     f"  · 목표 {tp1:.6g}" if tp1 else "  · 목표 없음(상단이 진입가 아래)")
            if self._exchange_has(sym):
                log.warning("  신호 %s — 거래소에 이미 포지션이 있어 사지 않습니다 (봇 기록과 어긋남)", sym)
                self._note_once(sym, "dup", f"⚠️ 롱 신호 {sym} 건너뜀 — 거래소에 이미 포지션이 있음 (봇 기록과 어긋남, --adopt 로 맞출 수 있음)")
                continue
            if not self._margin_ok(sym, "long", full_notional / long_lev, equity):
                continue
            self.ex.set_leverage(sym, long_lev)
            if not self.ex.set_isolated(sym, long_lev):
                log.error("  %s 격리마진 전환 실패 — 진입을 건너뜁니다", sym)
                continue
            if self._safe_order(sym, "long", self._open_long_labeled, sym, qty1, stop1, tp1, "1차"):
                positions[sym] = {"qty": qty1, "entry": price, "stop": stop1, "lev": long_lev,
                                  "tp": tp1,
                                  "entry_bar": bar_time, "tranche": 1,
                                  "notional": notional1, "reserved": full_notional,
                                  "full_notional": full_notional, "trigger": trigger,
                                  "opened_at": datetime.now(timezone.utc).isoformat()}
                # 이번 폴링에서 아직 안 본 다른 종목들의 노출 계산도 예약액
                # (전체 물량) 기준으로 더한다 — 1차만 체결됐어도 2차가 걸릴
                # 자리를 이미 잡아둔 것으로 본다.
                gross += full_notional
                save_state(self.st)


def capital_check(ex, cfg, symbols) -> dict:
    """이 자본으로 42종 중 몇 종을 실제로 거래할 수 있는가.

    1차 진입액 = 자본 × per_trade × 배율 × 분할1차비율 이다.
    기본값이면 자본의 3%뿐이라, 소액 계좌에서는 상당수 종목이
    최소주문량에 못 미쳐 신호가 떠도 그냥 건너뛴다. 지금까지는
    그 사실을 "신호가 떴을 때 로그 한 줄"로만 알 수 있었다 —
    돈을 넣기 전에 알아야 하는 정보다.

    거래 가능 종목이 줄면 백테스트와 다른 것을 굴리게 된다.
    백테스트는 42종 전부에서 신호를 받았다.
    """
    eq = ex.equity()
    notional1 = eq * cfg.per_trade * cfg.leverage * S.SCALE_IN_FIRST_FRAC
    ok, bad, err, need = [], [], [], {}
    for sym in symbols:
        try:
            spec = ex.spec(sym)
            rows = ex.klines(sym, limit=2)
            price = float(rows[-1][4])
        except Exception:
            # 조회 실패는 "거래 불가"와 다르다. 섞어 세면 네트워크가
            # 잠깐 끊겼을 때 "0/42종 거래 가능"이라는 거짓 경보가 뜬다.
            err.append(sym)
            continue
        min_notional = min_order_qty(spec, price) * price
        if round_qty(notional1 / price, spec, price) > 0:
            ok.append(sym)
        else:
            bad.append(sym)
            need[sym] = min_notional
    return {"equity": eq, "notional1": notional1, "ok": ok, "bad": bad,
            "err": err, "need": need,
            # 전 종목을 커버하려면 필요한 자본
            "need_equity": (max(need.values()) /
                            (cfg.per_trade * cfg.leverage * S.SCALE_IN_FIRST_FRAC)
                            if need else 0.0)}


def capital_table(ex, cfg, symbols, levels=None):
    """자본이 얼마면 몇 종목을 실제로 거래할 수 있는가.

    소액 계좌에서 가장 먼저 부딪히는 벽이다. 1차 진입액이 거래소
    최소주문량에 못 미치면 신호가 떠도 그냥 건너뛴다. 백테스트는
    42종 전부에서 신호를 받았으므로, 종목이 빠지면 검증한 것과
    다른 것을 굴리게 된다.

    한 번 조회한 종목 정보를 여러 자본 수준에 재사용한다 — 42종을
    자본마다 다시 조회하면 레이트리밋에 걸린다.
    """
    need = {}
    err = []
    for sym in symbols:
        try:
            spec = ex.spec(sym)
            price = float(ex.klines(sym, limit=2)[-1][4])
        except Exception:
            err.append(sym)
            continue
        # round_qty가 0을 내지 않는 최소 명목가. 거래소가 minNotional을
        # 따로 두는 경우가 있어 spec 쪽 값도 같이 본다.
        need[sym] = min_order_qty(spec, price) * price
    if not need:
        return None
    frac = cfg.per_trade * cfg.leverage * S.SCALE_IN_FIRST_FRAC
    vals = sorted(need.values())
    if levels is None:
        levels = [100, 200, 300, 500, 700, 1000, 2000, 3000, 5000, 10000]
    rows = [(cap, cap * frac, sum(1 for v in vals if v <= cap * frac))
            for cap in levels]
    return dict(need=need, err=err, frac=frac, rows=rows, n=len(need))


def whoami(ex) -> int:
    """이 API 키가 어느 계정의 것이고, 그 계정 어느 지갑에 돈이 있는가.

    서브계정을 쓰기 시작하면 "키는 A 계정 것인데 돈은 B 계정에 있다",
    "돈이 펀딩 지갑에 있어 봇에게 0으로 보인다" 같은 어긋남이 생긴다.
    봇은 통합거래(UNIFIED) 지갑만 읽는다. 키와 지갑을 한 화면에 찍어
    어긋남을 바로 보이게 한다. 키 문자열 자체는 찍지 않는다.
    """
    print("\n" + "=" * 64)
    print("  이 API 키는 누구인가")
    print("=" * 64)
    if not ex.live:
        print("  --live 와 함께 실행해야 거래소에 물어봅니다.")
        return 1
    try:
        r = ex.session.get_api_key_information()["result"]
        perms = r.get("permissions", {}) or {}
        on = [k for k, v in perms.items() if v]
        print(f"  계정 UID        {r.get('userID')}")
        print(f"  키 메모         {r.get('note') or '-'}")
        print(f"  읽기 전용       {'예' if str(r.get('readOnly')) in ('1','True','true') else '아니오'}")
        print(f"  IP 제한         {', '.join(r.get('ips') or []) or '없음'}")
        print(f"  권한            {', '.join(on) or '-'}")
        w = perms.get("Wallet") or []
        if any("Withdraw" in x for x in w):
            print("  ⚠️  출금 권한이 켜져 있습니다. 끄세요.")
    except Exception as e:
        print(f"  키 정보 조회 실패: {e}")
    try:
        u = ex.session.get_wallet_balance(accountType="UNIFIED")["result"]["list"][0]
        usdt = next((c for c in u.get("coin", []) if c.get("coin") == "USDT"), {})
        print(f"\n  통합거래 지갑   총자산 {float(u.get('totalEquity') or 0):,.2f} USD"
              f" · USDT {float(usdt.get('walletBalance') or 0):,.4f}   ← 봇이 읽는 곳")
    except Exception as e:
        print(f"\n  통합거래 지갑 조회 실패: {e}")
    try:
        f = ex.session.get_coins_balance(accountType="FUND", coin="USDT")["result"]["balance"]
        fb = float(f[0].get("walletBalance") or 0) if f else 0.0
        print(f"  펀딩 지갑       USDT {fb:,.4f}"
              + ("   ← 여기 있으면 봇은 못 씀. 통합거래로 옮기세요" if fb > 0 else ""))
    except Exception as e:
        if "10005" in str(e):
            # 지갑 권한을 꺼둔 키는 펀딩 지갑을 못 본다. 출금 권한이 없다는
            # 뜻이기도 하니 오히려 안전한 상태다.
            print("  펀딩 지갑       (조회 권한 없음 — 지갑 권한을 꺼둔 키라 정상)")
        else:
            print(f"  펀딩 지갑 조회 실패: {e}")
    print("=" * 64)
    return 0


def status(ex, cfg) -> int:
    """실거래 봇이 잘 돌고 있는가 — 읽기만 한다. 주문을 내지 않는다.

    네 가지를 본다: 서비스가 살아 있나, 최근에 점검을 돌았나,
    봇의 기록(state_live.json)과 거래소의 실제 포지션이 같은가,
    포지션마다 손절·익절이 걸려 있나.
    """
    import subprocess
    bad = []
    print("\n" + "=" * 64)
    print("  실거래 봇 상태")
    print("=" * 64)

    def sh(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception:
            return ""
    act = sh(["systemctl", "is-active", "oversold-bot"])
    print(f"  서비스          {act or '확인 불가'}")
    if act and act != "active":
        bad.append("서비스가 꺼져 있다 — sudo systemctl start oversold-bot")
    last = [l for l in sh(["journalctl", "-u", "oversold-bot", "--since", "-30min",
                           "-o", "cat", "--no-pager"]).splitlines() if "자본" in l and "노출" in l]
    if last:
        print(f"  최근 30분 점검  {len(last)}회 · 마지막: {last[-1].strip()[-70:]}")
    elif act:
        print("  최근 30분 점검  0회")
        bad.append("30분 동안 점검 기록이 없다 — journalctl -u oversold-bot -n 50 확인")
    errs = [l for l in sh(["journalctl", "-u", "oversold-bot", "--since", "-24h",
                           "-o", "cat", "--no-pager"]).splitlines()
            if any(k in l for k in ("ERROR", "⚠️", "Traceback", "실패"))]
    print(f"  24시간 경고     {len(errs)}건")
    for l in errs[-5:]:
        print(f"    {l.strip()[:90]}")

    st = json.load(open(LIVE_STATE_PATH, encoding="utf-8")) if os.path.exists(LIVE_STATE_PATH) else {}
    eq = ex.equity()
    peak = st.get("peak_equity") or eq
    print(f"\n  자본            {eq:,.2f} USDT · 고점 {peak:,.2f} · 낙폭 {max(0, 1 - eq / peak) * 100:.1f}%")
    print(f"  {REG.describe()}")
    ab = st.get("auto_bear") or {}
    if ab.get("day"):
        print(f"  자동 폭락장     {'켜짐 — 새 롱 ' + format(cfg.bear_leverage, 'g') + '배' if ab.get('on') else '꺼짐'}"
              f" · BTC 60일 {ab.get('r60')}% ({ab.get('day')} 판단)")
    cw = st.get("crash") or {}
    if cw.get("until", 0) > time.time() * 1000:
        print(f"  급락 감지       켜짐 — "
              f"{datetime.fromtimestamp(cw['until'] / 1000, timezone.utc):%m-%d %H시}까지 새 롱 {cfg.bear_leverage:g}배")
    if st.get("halted_until"):
        print(f"  ⛔ 차단기 작동 중 — {st['halted_until']} 까지 신규 진입 없음")

    tracked = dict(st.get("positions", {}))
    mods = st.get("mod_positions", {})
    live = ex.positions()
    print(f"\n  봇 기록         롱 {len(tracked)}건 · 숏/다이버 {len(mods)}건")
    print(f"  거래소 실제     {len(live)}건")
    for sym, lp in live.items():
        mine = tracked.get(sym) or mods.get(sym)
        kind = "롱" if sym in tracked else (mods[sym].get("kind", "모듈") if sym in mods else "봇 기록에 없음")
        sl = f"{lp['stop']:.6g}" if lp["stop"] else "없음"
        tp = f"{lp['tp']:.6g}" if lp["tp"] else "없음"
        print(f"    {sym:<12s}{lp['side']:<5s}{kind:<8s} 수량 {lp['size']:g} · 평단 {lp['entry']:.6g}"
              f" · 손절 {sl} · 익절 {tp}")
        if mine is None:
            bad.append(f"{sym}: 거래소에만 있다 — 손으로 연 포지션이면 정리하라")
        elif sym in tracked and not lp["stop"]:
            bad.append(f"{sym}: 손절이 안 걸려 있다 (봇이 다음 점검에서 다시 건다)")
    for sym in list(tracked) + list(mods):
        if sym not in live:
            bad.append(f"{sym}: 봇 기록엔 있는데 거래소엔 없다 (다음 점검에서 정리된다)")

    # 감시 타이머(텔레그램 알림)가 살아 있는가
    print("\n  ── 텔레그램 감시 ──")
    tm = sh(["systemctl", "is-active", "oversold-monitor.timer"])
    print(f"  감시 타이머     {tm or '확인 불가'}")
    if tm and tm != "active":
        bad.append("감시 타이머가 꺼져 있다 — sudo systemctl enable --now oversold-monitor.timer")
    nxt = sh(["systemctl", "show", "oversold-monitor.timer", "-p", "NextElapseUSecRealtime", "--value"])
    if nxt:
        print(f"  다음 감시       {nxt}")
    mlog = sh(["journalctl", "-u", "oversold-monitor", "--since", "-3h", "-o", "cat", "--no-pager"])
    runs = mlog.count("Finished") + mlog.count("Deactivated successfully")
    fails = [l for l in mlog.splitlines() if "Traceback" in l or "Failed" in l or "실패" in l]
    print(f"  최근 3시간      감시 실행 기록 {'있음' if mlog.strip() else '없음'} · 실패 {len(fails)}건")
    for l in fails[-3:]:
        print(f"    {l.strip()[:90]}")
    if tm == "active" and not mlog.strip():
        bad.append("감시가 3시간 동안 한 번도 안 돌았다 — journalctl -u oversold-monitor -n 30")
    if fails:
        bad.append("감시 실행 중 실패가 있다 — journalctl -u oversold-monitor -n 30")

    tok, chat = os.getenv("TG_BOT_TOKEN"), os.getenv("TG_CHAT_ID")
    if not tok or not chat:
        print("  텔레그램        .env 에 TG_BOT_TOKEN / TG_CHAT_ID 없음")
        bad.append("텔레그램 설정이 없다")
    else:
        try:
            import requests
            r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                              json={"chat_id": chat, "text":
                                    f"🔧 점검 테스트 — 봇 {act or '?'} · 감시 {tm or '?'} · "
                                    f"자본 {eq:,.2f} USDT"}, timeout=15)
            ok = r.ok
            print(f"  텔레그램        시험 메시지 {'보냄 ✅ (휴대폰 확인)' if ok else f'실패 {r.status_code}'}")
            if not ok:
                bad.append(f"텔레그램 전송 실패 ({r.status_code}) — 토큰·채팅 ID 확인")
        except Exception as e:
            print(f"  텔레그램        전송 실패: {e}")
            bad.append("텔레그램 전송 실패 — 네트워크 확인")

    print("\n  " + ("✅ 이상 없음" if not bad else f"⚠️  확인할 것 {len(bad)}건"))
    for b in bad:
        print(f"    · {b}")
    print("=" * 64)
    return 1 if bad else 0


def smoke_test(ex, cfg, symbols) -> int:
    """주문 경로가 실제로 동작하는지 최소 금액으로 확인한다.

    모의로 몇 주를 돌린 뒤에 "주문이 안 나가네"를 발견하는 것이 가장
    나쁜 순서다. 신호를 기다릴 필요 없이 지금 확인한다.

    신호와 무관하게, 최소 주문 단위가 가장 싼 종목 하나를 골라
    사고 → 포지션을 읽고 → 손절·목표를 걸고 → 바로 닫는다. 실거래에서
    쓰는 함수를 그대로 탄다. 왕복 수수료는 명목가의 0.11% 남짓이다
    (5 USDT 주문이면 약 0.006달러).

    여기서 확인되는 것
      · API 키에 주문 권한이 있는가 (읽기 전용이면 여기서 막힌다)
      · IP 제한이 이 서버를 막고 있지 않은가
      · 최소 수량·금액 계산이 거래소와 맞는가
      · 주문이 체결되고 포지션으로 읽히는가
      · 손절·목표 주문이 실제로 걸리는가 (조용히 무시되는 경우가 있다)
      · 청산이 되는가

    포지션을 열고 못 닫는 것이 유일한 실질 위험이므로, 닫기는 실패해도
    세 번 다시 시도하고 그래도 안 되면 크게 경고한다.
    """
    print("\n" + "=" * 72)
    print("  주문 경로 점검 — 최소 금액으로 사고 바로 닫는다")
    print("=" * 72)

    # 1) 가장 싸게 살 수 있는 종목 찾기
    best = None
    for sym in symbols:
        try:
            spec = ex.spec(sym)
            price = float(ex.klines(sym, limit=2)[-1][4])
        except Exception:
            continue
        need = min_order_qty(spec, price) * price
        if best is None or need < best[1]:
            best = (sym, need, spec, price)
    if best is None:
        print("  ❌ 종목 정보를 하나도 조회하지 못했습니다 — 연결을 확인하세요")
        return 1
    sym, need, spec, price = best
    qty = min_order_qty(spec, price)
    if qty <= 0:
        print(f"  ❌ {sym} 최소 수량을 만들지 못했습니다 (필요 {need:.2f} USDT)")
        return 1
    notional = qty * price
    eq = ex.equity()
    print(f"\n  종목 {sym} · 현재가 {price:.6g} · 수량 {qty:g} · 명목가 {notional:.2f} USDT")
    print(f"  계좌 자본 {eq:,.2f} USDT · 예상 왕복 수수료 약 {notional * 0.0011:.3f} USDT")
    if not ex.live:
        print("\n  🟢 모의 모드입니다 — 주문은 나가지 않습니다.")
        print("     실제로 확인하려면 --live 와 OS_CONFIRM_LIVE=START 가 함께 필요합니다.")
    if ex.live and notional > eq * 0.5:
        print(f"\n  ❌ 최소 주문({notional:.2f})이 자본({eq:.2f})의 절반을 넘습니다. 중단합니다.")
        return 1

    # 포지션 모드 — 주문을 내기 전에 막는다
    mode = ex.position_mode()
    if mode == "hedge":
        print("\n  ❌ 계정이 **헤지 모드**입니다. 이 봇은 단방향(One-Way) 전용입니다.")
        print("     헤지 모드에서는 주문마다 어느 쪽 포지션인지 지정해야 하고,")
        print("     단방향용 주문은 ErrCode 10001로 거절됩니다.")
        print("\n     바이빗 앱 → 파생상품(USDT 무기한) → 설정 → 포지션 모드")
        print("     → '단방향(One-Way)' 로 바꾸세요. (열린 포지션이 있으면 못 바꿉니다)")
        return 1
    if mode == "unknown" and ex.live:
        print("\n  ⚠️  포지션 모드를 확인하지 못했습니다(열린 포지션이 없으면 알 수 없습니다).")
        print("     단방향(One-Way)인지 앱에서 확인하세요. 헤지 모드면 주문이 거절됩니다.")

    steps = []

    def step(name, fn):
        try:
            ok = fn()
        except Exception as e:
            steps.append((name, False, f"{type(e).__name__}: {e}"))
            return False
        steps.append((name, bool(ok), "" if ok else "실패 반환"))
        return bool(ok)

    # 1) 격리마진 — 실제 진입 경로와 똑같이 배율과 격리를 먼저 건다.
    # 통합거래계정(UTA)에서는 종목별 격리 전환이 거절될 수 있는데, 그러면
    # 실거래 봇은 "격리마진 전환 실패 — 진입을 건너뜁니다"로 모든 신호를
    # 버린다. 손해는 없지만 아무것도 안 하는 봇이 된다. 여기서 먼저 본다.
    def iso():
        ex.set_leverage(sym, cfg.leverage)
        return ex.set_isolated(sym, cfg.leverage)
    if not step("⓪ 배율·격리마진 설정", iso):
        print("\n  ❌ 격리마진으로 바꾸지 못했습니다. 이 상태로는 봇이 모든 진입을 건너뜁니다.")
        print("     바이빗 앱 → 파생상품 → 주문창의 마진 모드를 'Isolated'로 바꾸거나,")
        print("     계정 설정에서 마진 모드를 '격리(Isolated Margin)'로 바꾸세요.")

    # 2) 진입 — 손절은 멀리, 목표는 걸지 않는다 (바로 닫을 것이므로)
    stop = price * 0.5
    # 실제 봇은 진입 주문에 목표가를 실어 보낸다. 점검도 똑같이 해야
    # 그 경로가 거절되는지 알 수 있다(목표 없이 진입하면 통과해버린다).
    opened = step("① 진입 주문", lambda: ex.open_long(sym, qty, stop,
                                                    take_profit=price * 1.5)) \
        if steps[-1][1] else False

    # 3) 포지션 조회
    pos = {}
    if opened:
        def read():
            nonlocal pos
            pos = ex.positions()
            return sym in pos or not ex.live
        step("② 포지션 조회", read)
        if ex.live and sym in pos:
            p = pos[sym]
            print(f"\n  체결가 {p['entry']:.6g} · 수량 {p['size']:g} · "
                  f"거래소 손절 {p['stop'] or '없음'}")

    # 4) 손절·목표 재설정
    if opened:
        entry = pos.get(sym, {}).get("entry", price)
        step("③ 손절·목표 설정",
             lambda: ex.set_stop(sym, entry * 0.5, entry * 1.5))

    # 5) 청산 — 실패해도 세 번 다시
    if opened:
        def close():
            for i in range(3):
                q = ex.positions().get(sym, {}).get("size", qty) if ex.live else qty
                q = round_qty(q, spec)      # 감소 주문에는 금액 하한이 없다
                if q <= 0:
                    return True
                if ex.close_long(sym, q, "주문 경로 점검"):
                    if not ex.live:
                        return True
                    # "성공"을 믿지 않고 다시 읽는다. 찌꺼기가 남으면 실패다 —
                    # 봇은 닫았다고 기록하는데 거래소엔 포지션이 남는 상태가
                    # 가장 위험하다.
                    time.sleep(1)
                    left = ex.positions().get(sym, {}).get("size", 0)
                    if left and left > 0:
                        log.warning("  청산 뒤 %s %g개가 남았습니다 — 다시 닫습니다", sym, left)
                        continue
                    return True
                log.warning("  청산 실패 — 재시도 %d/3", i + 2)
                time.sleep(2)
            return False
        if not step("④ 청산", close):
            print("\n  🚨 포지션을 닫지 못했습니다. 거래소 앱에서 직접 닫으세요:")
            print(f"     {sym} 롱 {qty:g}")

    print(f"\n  {'단계':<20s}{'결과':>8s}")
    print("  " + "-" * 50)
    for name, ok, why in steps:
        print(f"  {name:<20s}{'✅ 통과' if ok else '❌ 실패':>8s}"
              + (f"   {why}" if why else ""))
    bad = [n for n, ok, _ in steps if not ok]
    print("\n  " + ("✅ 주문 경로 정상입니다." if not bad
                    else f"❌ {len(bad)}단계 실패 — 위 메시지를 확인하세요."))
    print("=" * 72)
    return 1 if bad else 0



def _is_network_blip(e: Exception) -> bool:
    """일시적인 네트워크 문제인가 (응답 지연·연결 끊김·5xx)."""
    try:
        import requests
        if isinstance(e, (requests.exceptions.Timeout, requests.exceptions.ConnectionError)):
            return True
    except Exception:
        pass
    msg = str(e)
    return any(k in msg for k in ("timed out", "Read timed out", "Connection aborted",
                                  "RemoteDisconnected", "502", "503", "504"))

def main():
    global STATE_PATH
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true", help="실거래 (기본은 모의)")
    # systemd·컨테이너에서는 START를 타이핑할 사람이 없다. 그렇다고
    # 확인 절차를 그냥 없애면 실수로 실거래가 도는 길이 생긴다.
    # 그래서 플래그와 환경변수 둘 다 있어야만 통과시킨다 —
    # 어느 한쪽만으로는 절대 켜지지 않는다.
    ap.add_argument("--live-nonint", action="store_true",
                    help="실거래 (무인). OS_CONFIRM_LIVE=START 도 함께 필요")
    ap.add_argument("--once", action="store_true", help="1회만 점검하고 종료")
    ap.add_argument("--capital-table", action="store_true",
                    help="자본이 얼마면 몇 종목을 거래할 수 있는지 표로 보고 종료")
    ap.add_argument("--status", action="store_true",
                    help="실거래 봇이 잘 돌고 있는지 보고 종료 (읽기만 한다)")
    ap.add_argument("--whoami", action="store_true",
                    help="이 API 키의 계정 UID·권한과 지갑별 잔고를 보고 종료")
    ap.add_argument("--smoke-test", action="store_true",
                    help="최소 금액으로 사고 바로 닫아 주문 경로만 확인하고 종료")
    ap.add_argument("--dump-candles", action="store_true", help="조회한 캔들 저장")
    ap.add_argument("--close-all", action="store_true", help="전량 청산하고 종료")
    ap.add_argument("--regime", choices=REG.MODES,
                    help="국면 스위치를 바꾸고 종료 (봇이 돌고 있어도 다음 틱에 반영된다)")
    ap.add_argument("--note", default="", help="--regime 과 함께 남길 메모")
    ap.add_argument("--adopt", action="store_true",
                    help="거래소에만 있는 포지션을 봇 기록에 올리고 종료 (봇을 멈춘 상태에서, 주문은 내지 않는다)")
    ap.add_argument("--yes", action="store_true", help="--adopt 확인 질문 없이 진행")
    ap.add_argument("--buy-history", action="store_true",
                    help="거래소 체결 내역으로 코인별 매수 주문(1차·2차)을 세어 텔레그램으로 보내고 종료 (읽기 전용)")
    ap.add_argument("--since", default="2026-12-05 00:00", help="--buy-history 시작 시각 (서버 시간)")
    ap.add_argument("--check", action="store_true",
                    help="거래소와 봇 기록을 비교해 이상(손절 없음·기록 불일치·초과 매수)을 보고 종료 (읽기 전용)")
    ap.add_argument("--trim-excess", action="store_true",
                    help="중복 매수로 정상 크기보다 커진 롱을 정상 크기로 줄이고 종료 (목록 확인 후 TRIM 입력)")
    ap.add_argument("--dry-run", action="store_true", help="--trim-excess 의 목록만 보고 주문은 내지 않는다")
    ap.add_argument("--only", default="", help="--trim-excess 를 이 종목들만 (쉼표로 구분, 예: RUNEUSDT,XRPUSDT)")
    a = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s",
                        datefmt="%m-%d %H:%M:%S")

    if a.regime:
        print("  " + REG.describe(REG.write(a.regime, a.note)))
        return

    load_env()
    cfg = Config()

    # --whoami 는 읽기만 한다. 주문을 내지 않으므로 START 확인 없이
    # 실거래 세션으로 바로 물어본다.
    if a.whoami:
        load_env()
        raise SystemExit(whoami(Exchange(live=True)))
    if a.status:
        raise SystemExit(status(Exchange(live=True), cfg))
    if a.buy_history:
        Trader.buy_history_report(Exchange(live=True), a.since)
        return
    if a.check:
        STATE_PATH = LIVE_STATE_PATH
        print()
        Trader(Exchange(live=True), cfg).check_report()
        return
    if a.trim_excess:
        STATE_PATH = LIVE_STATE_PATH
        only = {x.strip().upper() for x in a.only.split(",") if x.strip()} or None
        Trader(Exchange(live=True), cfg).trim_excess(only, dry=a.dry_run)
        return
    if a.adopt:
        STATE_PATH = LIVE_STATE_PATH
        log.info(f"상태 파일: {STATE_PATH}")
        Trader(Exchange(live=True), cfg).adopt_positions(yes=a.yes)
        return

    if a.live_nonint:
        if os.getenv("OS_CONFIRM_LIVE") != "START":
            print("  ⛔ --live-nonint 는 환경변수 OS_CONFIRM_LIVE=START 가 있어야 합니다.")
            print("     (사람이 없는 환경에서 실수로 실거래가 도는 것을 막기 위한 이중 잠금)")
            return
        a.live = True

    mode = "🔴 실거래" if a.live else "🟢 모의(dry-run)"
    print("=" * 84)
    print(f"  과매도 자동매매 — 바이빗 무기한, {len(S.SYMBOLS)}종(백테스트 {len(S.ALL_SYMBOLS)}종 중 "
          f"상장폐지 4종 제외), 4시간봉")
    print(f"  {mode}   {cfg.describe()}")
    print(f"  규칙: 20기간선 대비 {S.ENTRY_THRESH}% 이하 → 1차 {S.SCALE_IN_FIRST_FRAC*100:.0f}% 진입, "
          f"거기서 {S.SCALE_IN_TRIGGER_PCT}% 더 빠지면 2차 {(1-S.SCALE_IN_FIRST_FRAC)*100:.0f}% 추가")
    print(f"        → 볼린저 상단({S.BB_PERIOD}봉·{S.BB_K}σ) 도달 시 목표청산, "
          f"안 닿으면 {S.HOLD_BARS}봉 시간청산 · 손절(평단 대비) {S.STOP_PCT}%")
    print(f"  {REG.describe()}")
    print("=" * 84)

    if a.live and not a.live_nonint:
        print("\n  ⚠️  실제 자금으로 주문을 냅니다.")
        print(f"     배율 {cfg.leverage:g}x, 거래 1건의 전체 물량은 자본의 "
              f"{cfg.per_trade*100:.1f}%(최대 {int(1/cfg.per_trade)}건 동시), "
              f"그중 1차는 {cfg.per_trade*S.SCALE_IN_FIRST_FRAC*100:.1f}%만 즉시 나갑니다.")
        print(f"     백테스트(실거래와 같은 규칙, 평가손익 포함, 차단기 25%) 2017~ 중간값:")
        print(f"       약 30배 · 최대낙폭 36%(장중 40%) · 1년 손실확률 8% · 2024~ 5배")
        print(f"       (ml/breaker_compare.py 참고)")
        print(f"     실제 체결은 백테스트보다 나쁠 수 있습니다.")
        if input("\n  계속하려면 START 입력: ").strip() != "START":
            print("  중단했습니다."); return
    elif a.live_nonint:
        log.warning("무인 실거래로 시작합니다 (OS_CONFIRM_LIVE 확인됨)")

    if a.live:
        STATE_PATH = LIVE_STATE_PATH
        log.info(f"상태 파일: {STATE_PATH}")
    ex = Exchange(live=a.live)

    if a.whoami:
        raise SystemExit(whoami(ex))

    if a.smoke_test:
        raise SystemExit(smoke_test(ex, cfg, S.SYMBOLS))

    if (a.live or a.live_nonint) and ex.position_mode() == "hedge":
        raise SystemExit(
            "계정이 헤지 모드입니다. 이 봇은 단방향(One-Way) 전용입니다 — "
            "단방향용 주문은 ErrCode 10001로 거절됩니다. 바이빗 앱에서 "
            "파생상품 → 설정 → 포지션 모드 → 단방향 으로 바꾸세요.")

    if a.capital_table:
        t = capital_table(ex, cfg, S.SYMBOLS)
        if t is None:
            raise SystemExit("종목 정보를 하나도 조회하지 못했습니다 — 연결을 확인하세요")
        print(f"\n  1차 진입액 = 자본 × {cfg.per_trade*100:.1f}% × {cfg.leverage:.0f}배"
              f" × {S.SCALE_IN_FIRST_FRAC*100:.0f}% = 자본의 {t['frac']*100:.2f}%")
        print(f"  조회된 종목 {t['n']}종"
              + (f" (실패 {len(t['err'])}종)" if t["err"] else ""))
        print(f"\n  {'자본':>9s}{'1차 진입액':>12s}{'거래 가능':>11s}")
        print("  " + "-" * 34)
        for cap, n1, k in t["rows"]:
            bar = "" if k else "   ← 한 종목도 못 산다"
            print(f"  {cap:>8,}${n1:>11.2f}${k:>8}/{t['n']}종{bar}")
        cheap = sorted(t["need"].items(), key=lambda x: x[1])[:5]
        print(f"\n  가장 싼 5종 (최소주문액):")
        for sym, v in cheap:
            print(f"    {sym:12s}{v:>8.2f}$  → 자본 {v/t['frac']:>9,.0f}$ 필요")
        # 비싼 쪽 끝 — "N종까지 거래하려면 얼마"는 N번째로 싼 종목이 정한다
        dear = sorted(t["need"].items(), key=lambda x: x[1])
        print(f"\n  종목 수별 필요 자본 (비싼 쪽 끝):")
        for k in range(max(1, t["n"] - 6), t["n"] + 1):
            sym, v = dear[k - 1]
            print(f"    {k:>2}종까지  자본 {v/t['frac']:>9,.0f}$  "
                  f"(추가되는 종목 {sym}, 최소주문 {v:.2f}$)")
        print(f"\n  전 종목을 거래하려면 자본 {max(t['need'].values())/t['frac']:,.0f}$ 필요")
        return

    try:
        cc = capital_check(ex, cfg, S.SYMBOLS)
        print(f"\n  자본 {cc['equity']:,.2f} USDT · 1차 진입액 {cc['notional1']:,.2f} USDT"
              f" (자본의 {cfg.per_trade*cfg.leverage*S.SCALE_IN_FIRST_FRAC*100:.1f}%)")
        checked = len(cc["ok"]) + len(cc["bad"])
        if checked == 0:
            print(f"  ⚠️  종목 정보를 하나도 조회하지 못했습니다 "
                  f"({len(cc['err'])}종 실패) — 거래소 연결을 확인하세요")
        else:
            print(f"  거래 가능 종목 {len(cc['ok'])}/{checked}종"
                  + (f" (조회 실패 {len(cc['err'])}종)" if cc["err"] else ""))
        if cc["bad"]:
            print(f"  ⚠️  최소주문량 미달로 건너뛸 종목 {len(cc['bad'])}종: "
                  f"{', '.join(cc['bad'][:8])}{' …' if len(cc['bad']) > 8 else ''}")
            print(f"     42종 전부를 거래하려면 자본 약 {cc['need_equity']:,.0f} USDT 필요")
            print(f"     (백테스트는 42종 전부에서 신호를 받았다 — 종목이 빠지면")
            print(f"      검증한 것과 다른 것을 굴리게 된다)")
    except Exception as e:
        log.warning("자본 점검 실패: %s", e)

    tr = Trader(ex, cfg, dump=a.dump_candles)
    tr.reconcile()

    if a.close_all:
        tr.close_all("수동 전량 청산")
        return

    while True:
        try:
            tr.tick()
        except KeyboardInterrupt:
            print("\n  중단됨. 보유 포지션은 그대로 남아 있습니다 "
                  "(--close-all 로 청산 가능).")
            return
        except Exception as e:
            if _is_network_blip(e):
                # 바이빗 응답 지연·연결 끊김은 흔하고 다음 점검에서 풀린다.
                # 스택 전체를 찍으면 감시가 오류로 보고 알린다 — 한 줄만 남긴다.
                log.warning("바이빗 응답 지연 — 이번 점검 건너뜀, 다음 점검에 다시: %s",
                            type(e).__name__)
            else:
                log.exception("점검 중 오류: %s", e)
        if a.once:
            return
        time.sleep(cfg.poll_seconds)


if __name__ == "__main__":
    main()
