"""
bot/oversold/test_order_guard.py — 증거금 부족·주문 실패가 점검 전체를 끊지 않는지 (2026-12-02)

2026-11-27 실거래: 숏 2건이 증거금 약 80%를 쓰는 중 다이버전스 신호(VET·XRP)가 떠서 주문이 110007로 거절됐다.
예외가 _daily_pass 를 끊어 last_daily_scan 이 안 적혔고, 약 70초마다 같은 주문을 다시 넣었다(1시간 51건).

    python -m bot.oversold.test_order_guard
"""
from __future__ import annotations
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import pandas as pd
from bot.oversold import executor as E
from bot.oversold import modules as MOD

FAILS = []


def check(name, ok, detail=""):
    print(f"  {'✅' if ok else '❌'} {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILS.append(name)


class FakeEx:
    live = False

    def __init__(self, boom=False):
        self.boom = boom
        self.orders = []

    def daily(self, sym, limit=600):
        dt = pd.date_range("2026-01-01", periods=80, freq="D")
        return pd.DataFrame({"dt": dt, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0})

    def spec(self, sym):
        return {"step": 0.1, "min": 0.1}

    def set_leverage(self, sym, lev):
        pass

    def set_isolated(self, sym, lev):
        return True

    def delisting(self):
        return set()

    def open_long(self, sym, qty, stop, take_profit=None):
        self.orders.append(sym)
        if self.boom:
            raise Exception("ab not enough for new order (ErrCode: 110007)")
        return True

    open_short = open_long


def trader(ex):
    E.STATE_PATH = os.path.join(tempfile.mkdtemp(), "state.json")
    sent = []
    E.notify = lambda t: sent.append(t)
    cfg = E.Config()
    cfg.leverage = 4.0
    tr = E.Trader(ex, cfg)
    return tr, sent


def div_sig(sym, d):
    return MOD.Signal(symbol=sym, kind="div", side="Buy", price=1.0, bar_time=0, hold_bars=10)


def main():
    E.S.SYMBOLS = ["VETUSDT", "XRPUSDT"]
    MOD.evaluate_short = lambda sym, d: None
    MOD.evaluate_div = div_sig

    print("① 증거금 계산")
    tr, _ = trader(FakeEx())
    tr.st["positions"] = {"AAAUSDT": {"reserved": 60.0, "lev": 4.0}}
    tr.st["mod_positions"] = {"ALGOUSDT": {"kind": "short", "reserved": 400.0}}
    check("롱 60/4 + 숏 400 = 415", abs(tr._margin_used() - 415.0) < 1e-9, f"{tr._margin_used()}")

    print("② 숏 2건이 80%를 쓰는 중 다이버 신호 2개 (2026-11-27 상황)")
    ex = FakeEx()
    tr, sent = trader(ex)
    tr.st["mod_positions"] = {"ALGOUSDT": {"kind": "short", "side": "Sell", "reserved": 400.0, "signal_bar": 0, "qty": 1},
                              "TIAUSDT": {"kind": "short", "side": "Sell", "reserved": 400.0, "signal_bar": 0, "qty": 1}}
    MOD.should_exit = lambda *a: False
    tr._daily_pass(1000.0, True)
    check("거래소에 주문을 넣지 않는다", ex.orders == [], str(ex.orders))
    check("오늘 점검 완료가 기록된다(70초마다 재시도 안 함)", bool(tr.st.get("last_daily_scan")))
    check("건너뜀 알림 2건(코인당 1번)", len([t for t in sent if "건너뜀" in t]) == 2, str(sent))
    tr.st["last_daily_scan"] = ""
    tr._daily_pass(1000.0, True)
    check("같은 날 다시 돌아도 알림은 늘지 않는다", len([t for t in sent if "건너뜀" in t]) == 2, str(len(sent)))

    print("③ 증거금은 되는데 거래소가 거절(예외)")
    ex = FakeEx(boom=True)
    tr, sent = trader(ex)
    try:
        tr._daily_pass(1000.0, True)
        crashed = False
    except Exception as e:
        crashed = repr(e)
    check("예외가 밖으로 새지 않는다", crashed is False, str(crashed))
    check("두 코인 모두 시도했다(첫 실패가 다음 코인을 막지 않음)", ex.orders == ["VETUSDT", "XRPUSDT"], str(ex.orders))
    check("포지션으로 기록하지 않는다", not tr.st.get("mod_positions"))
    check("오늘 점검 완료 기록", bool(tr.st.get("last_daily_scan")))
    check("실패 알림 코인당 1번", len([t for t in sent if "주문 실패" in t]) == 2, str(sent))

    print("④ 여유가 있으면 정상 진입")
    ex = FakeEx()
    tr, sent = trader(ex)
    tr._daily_pass(1000.0, True)
    check("첫 신호는 진입(40%), 두 번째도 진입(80% ≤ 95%)", ex.orders == ["VETUSDT", "XRPUSDT"], str(ex.orders))
    check("상태에 기록", set(tr.st["mod_positions"]) == {"VETUSDT", "XRPUSDT"})
    ex = FakeEx()
    tr, sent = trader(ex)
    tr.st["mod_positions"] = {"ALGOUSDT": {"kind": "short", "side": "Sell", "reserved": 400.0, "signal_bar": 0, "qty": 1}}
    tr._daily_pass(1000.0, True)
    check("숏 40% 보유 중이면 다이버 1개만(80%), 두 번째는 건너뜀(120% > 95%)", ex.orders == ["VETUSDT"], str(ex.orders))

    print()
    print("전부 통과" if not FAILS else f"실패 {len(FAILS)}건: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
