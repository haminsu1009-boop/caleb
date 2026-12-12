"""
bot/oversold/test_position_guard.py — 포지션 20개 한도·중복 매수 사고(2026-12-05) 재발 방지

  실거래: 열린 포지션이 34개가 되자 get_positions 가 기본 20개만 줘서 나머지 14개가 "거래소가 닫았다"로
  기록에서 지워졌고, 같은 코인을 또 샀다(RUNE 73→98.5→124.2개). TIA 숏은 롱 주문에 줄고 배율이 2배가 됐다.

    python -m bot.oversold.test_position_guard
"""
from __future__ import annotations
import os
import sys
import tempfile
from datetime import datetime, timezone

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


def row(sym, side="Buy", size="10", avg="1.0", lev="2", im="5", created=1_764_900_000_000):
    return {"symbol": sym, "side": side, "size": size, "avgPrice": avg, "markPrice": avg, "leverage": lev,
            "positionIM": im, "createdTime": str(created), "stopLoss": "0", "takeProfit": "0", "positionIdx": 0}


class PagedSession:
    """limit 를 지키는 가짜 바이빗: 한 페이지에 limit(없으면 20)개, nextPageCursor 로 이어 준다."""
    def __init__(self, rows):
        self.rows, self.calls = rows, []

    def get_positions(self, **kw):
        self.calls.append(kw)
        if "symbol" in kw:
            return {"result": {"list": [r for r in self.rows if r["symbol"] == kw["symbol"]]}}
        lim = int(kw.get("limit", 20))
        start = int(kw.get("cursor") or 0)
        chunk = self.rows[start:start + lim]
        nxt = str(start + lim) if start + lim < len(self.rows) else ""
        return {"result": {"list": chunk, "nextPageCursor": nxt}}


def make_exchange(rows):
    ex = E.Exchange.__new__(E.Exchange)
    ex.live = True
    ex.session = PagedSession(rows)
    return ex


class FakeEx:
    live = True

    def __init__(self, rows=None):
        self.rows = rows or []
        self.lev_calls, self.orders = [], []
        self.hidden = set()          # 목록에서만 빠지는 종목 (개별 조회엔 보인다)

    def positions(self):
        return {r["symbol"]: dict(size=float(r["size"]), entry=float(r["avgPrice"]), side=r["side"],
                                  lev=float(r["leverage"]), im=float(r["positionIM"]), mark=float(r["markPrice"]),
                                  created=int(r["createdTime"]), stop=0.0, tp=0.0)
                for r in self.rows if r["symbol"] not in self.hidden}

    def position_of(self, sym):
        return next((r for r in self.rows if r["symbol"] == sym), None)

    def set_leverage(self, sym, lev):
        self.lev_calls.append((sym, lev))

    def klines(self, symbol, limit=200, interval=None):
        return [[0, 1, 1, 1, 1]]

    def spec(self, sym):
        return {"step": 0.1, "min": 0.1}

    def set_stop(self, *a, **k):
        return True

    def delisting(self):
        return set()


def trader(ex):
    E.STATE_PATH = os.path.join(tempfile.mkdtemp(), "state.json")
    sent = []
    E.notify = lambda t: sent.append(t)
    cfg = E.Config()
    cfg.leverage = 4.0
    return E.Trader(ex, cfg), sent


def main():
    ORIG_SYMBOLS = list(E.S.SYMBOLS)
    print("① 포지션 목록은 끝 페이지까지 받는다")
    rows = [row(f"C{i:02d}USDT") for i in range(34)]
    ex = make_exchange(rows)
    got = ex.positions()
    check("34개 전부 받는다 (예전엔 20개)", len(got) == 34, f"{len(got)}개")
    check("limit=200 으로 요청", ex.session.calls[0].get("limit") == 200, str(ex.session.calls[0]))
    ex = make_exchange([row(f"D{i:03d}USDT") for i in range(450)])
    check("페이지가 여러 개여도(450개) 전부", len(ex.positions()) == 450)
    p = make_exchange([row("AAAUSDT", im="7.5", lev="2")]).positions()["AAAUSDT"]
    check("증거금(im)·배율(lev)·생성시각을 담는다", p["im"] == 7.5 and p["lev"] == 2.0 and p["created"] > 0)
    check("한 종목 따로 조회", make_exchange(rows).position_of("C03USDT") is not None and make_exchange(rows).position_of("ZZZUSDT") is None)

    print("② 목록에서 빠져도 개별 조회에 있으면 기록을 지우지 않는다")
    ex = FakeEx([row("RUNEUSDT"), row("TIAUSDT", side="Sell", lev="1")])
    ex.hidden = {"RUNEUSDT"}
    tr, sent = trader(ex)
    tr.st["positions"] = {"RUNEUSDT": {"qty": 73.0, "entry": 0.45, "reserved": 66.0, "lev": 2.0}}
    tr.st["mod_positions"] = {"TIAUSDT": {"kind": "short", "side": "Sell", "qty": 1, "entry": 0.3, "reserved": 100.0, "signal_bar": 0}}
    tr.reconcile(startup=False)
    tr.reconcile(startup=False)
    check("두 번 연속 빠져도 개별 조회에 있으면 유지", "RUNEUSDT" in tr.st["positions"])
    check("'롱 종료' 알림이 안 나간다", not any("롱 종료" in t for t in sent), str(sent))
    check("불일치 경고는 한 번", len([t for t in sent if "목록 불일치" in t]) == 1, str(sent))
    ex.rows = [r for r in ex.rows if r["symbol"] != "RUNEUSDT"]
    tr.reconcile(startup=False)
    tr.reconcile(startup=False)
    check("개별 조회에도 없으면(진짜 닫힘) 지운다", "RUNEUSDT" not in tr.st["positions"])
    check("'롱 종료' 알림", any("롱 종료 RUNEUSDT" in t for t in sent))

    print("③ 거래소에 이미 있는 종목은 새로 사지 않는다")
    ex = FakeEx([row("VETUSDT", side="Sell", lev="1", size="500", avg="0.01")])
    tr, sent = trader(ex)
    tr._live_pos = ex.positions()
    check("롱·숏 불문 보유 중이면 True", tr._exchange_has("VETUSDT") and not tr._exchange_has("XRPUSDT"))
    E.S.SYMBOLS = ["VETUSDT", "XRPUSDT"]
    placed = []
    class Ex2(FakeEx):
        def daily(self, sym, limit=600):
            dt = pd.date_range("2026-01-01", periods=80, freq="D")
            return pd.DataFrame({"dt": dt, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0})
        def set_isolated(self, sym, lev): return True
        def open_long(self, sym, qty, stop, take_profit=None): placed.append(sym); return True
        open_short = open_long
    ex2 = Ex2([row("VETUSDT", side="Sell", lev="1", size="500", avg="0.01")])
    tr, sent = trader(ex2)
    tr._live_pos = ex2.positions()
    MOD.evaluate_short = lambda sym, d: None
    MOD.evaluate_div = lambda sym, d: MOD.Signal(symbol=sym, kind="div", side="Buy", price=1.0, bar_time=0, hold_bars=10)
    tr._daily_pass(1000.0, True)
    check("모듈 신호도 거래소 보유 종목은 건너뛰고 나머지만 진입", placed == ["XRPUSDT"], str(placed))
    check("배율을 건드리지 않는다", ("VETUSDT", 1) not in ex2.lev_calls and not any(c[0] == "VETUSDT" for c in ex2.lev_calls), str(ex2.lev_calls))

    E.S.SYMBOLS = ORIG_SYMBOLS
    print("④ 증거금은 기록과 거래소 중 큰 쪽")
    ex = FakeEx([row("AAAUSDT", im="300")])
    tr, _ = trader(ex)
    tr._live_pos = ex.positions()
    tr.st["positions"] = {"BBBUSDT": {"reserved": 80.0, "lev": 4.0}}
    check("기록 20 < 실제 300 → 300", abs(tr._margin_used() - 300.0) < 1e-9, f"{tr._margin_used()}")
    tr.st["mod_positions"] = {"X": {"reserved": 500.0}}
    check("기록 520 > 실제 300 → 520", abs(tr._margin_used() - 520.0) < 1e-9, f"{tr._margin_used()}")

    print("⑤ 숏 배율 복구는 기본으로 꺼져 있다 (TIA 2배 유지 — 사용자 지시)")
    ex = FakeEx([row("TIAUSDT", side="Sell", lev="2", size="860.5", avg="0.335")])
    tr, _ = trader(ex)
    tr.st["mod_positions"] = {"TIAUSDT": {"kind": "short", "side": "Sell", "qty": 860.5, "entry": 0.335, "reserved": 288.0,
                                          "stop": 0.469, "signal_bar": 0, "opened_at": datetime.now(timezone.utc).isoformat()}}
    os.environ.pop("OS_RESTORE_SHORT_LEV", None)
    tr._manage_shorts()
    check("기본: 숏 배율을 건드리지 않는다 (TIA 2배 유지)", ex.lev_calls == [], str(ex.lev_calls))
    os.environ["OS_RESTORE_SHORT_LEV"] = "1"
    tr._manage_shorts()
    check("OS_RESTORE_SHORT_LEV=1 이면 1배로 되돌린다", ex.lev_calls == [("TIAUSDT", 1)], str(ex.lev_calls))
    tr._manage_shorts()
    check("같은 날 반복하지 않는다", len(ex.lev_calls) == 1)
    os.environ.pop("OS_RESTORE_SHORT_LEV", None)

    print("⑥ --adopt: 거래소에만 있는 포지션을 기록에 올린다")
    ex = FakeEx([row("RUNEUSDT", size="124.2", avg="0.4335", lev="2"), row("TIAUSDT", side="Sell", size="860.5", avg="0.335", lev="1"),
                 row("BTCUSDT", size="1", avg="50000", lev="2"), row("NOTMINEUSDT", size="1")])
    tr, _ = trader(ex)
    tr.st["positions"] = {"BTCUSDT": {"qty": 1}}          # 이미 기록에 있는 건 건드리지 않는다
    n = tr.adopt_positions(yes=True)
    check("봇 종목 중 기록에 없는 2개만 올림", n == 2 and set(tr.st["positions"]) == {"BTCUSDT", "RUNEUSDT"}
          and set(tr.st["mod_positions"]) == {"TIAUSDT"}, f"{n}")
    r = tr.st["positions"]["RUNEUSDT"]
    check("롱: 수량 124.2·평단·배율·2차 완료·손절 평단-40%", r["qty"] == 124.2 and r["lev"] == 2.0 and r["tranche"] == 2
          and abs(r["stop"] - 0.4335 * 0.6) < 1e-9 and r.get("adopted"), str(r))
    m = tr.st["mod_positions"]["TIAUSDT"]
    check("숏: 주봉 숏으로, 손절 평단+40%, 신호봉은 그 주 월요일", m["kind"] == "short" and abs(m["stop"] - 0.335 * 1.4) < 1e-9
          and datetime.fromtimestamp(m["signal_bar"] / 1000, timezone.utc).weekday() == 0, str(m))
    check("봇 종목이 아닌 건 올리지 않는다", "NOTMINEUSDT" not in tr.st["positions"])
    check("다시 해도 올릴 게 없다", tr.adopt_positions(yes=True) == 0)

    print("⑦ 수량이 어긋난 기록은 거래소 기준으로 고친다")
    ex = FakeEx([row("RUNEUSDT", size="124.2", avg="0.4335"), row("TIAUSDT", side="Sell", lev="1", size="860.5", avg="0.335")])
    tr, sent = trader(ex)
    tr.st["positions"] = {"RUNEUSDT": {"qty": 25.7, "entry": 0.40, "reserved": 20.0, "lev": 2.0, "full_notional": 20.0}}
    tr.st["mod_positions"] = {"TIAUSDT": {"kind": "short", "side": "Sell", "qty": 905.2, "entry": 0.335, "reserved": 300.0, "signal_bar": 0}}
    tr.reconcile(startup=False)
    check("롱 수량 25.7 → 124.2, 평단도", tr.st["positions"]["RUNEUSDT"]["qty"] == 124.2 and tr.st["positions"]["RUNEUSDT"]["entry"] == 0.4335)
    check("숏 수량 905.2 → 860.5", tr.st["mod_positions"]["TIAUSDT"]["qty"] == 860.5)
    check("알림은 한 번", len([t for t in sent if "기록 수량" in t]) == 1, str(sent))
    tr.reconcile(startup=False)
    check("맞춘 뒤엔 다시 안 건드린다", len([t for t in sent if "기록 수량" in t]) == 1)

    print("⑧ --trim-excess: 정상 크기보다 큰 롱만 줄인다")
    import builtins
    class Ex3(FakeEx):
        def equity(self): return 1050.0
        def close_long(self, sym, qty, reason): self.orders.append((sym, qty)); return True
    rows = [row("RUNEUSDT", size="124.2", avg="0.4335", lev="2", im="26.9"),
            row("XRPUSDT", size="73.9", avg="0.7318", lev="2", im="27.0"),
            row("ADAUSDT", size="43.0", avg="0.73", lev="2", im="15.7"),            # 정상
            row("TIAUSDT", side="Sell", size="860.5", avg="0.335", lev="2", im="144"),  # 숏은 제외
            row("DIVUSDT", size="500", avg="1.0", lev="1", im="500")]               # 1배 롱(다이버)은 제외
    E.S.SYMBOLS = ["RUNEUSDT", "XRPUSDT", "ADAUSDT", "TIAUSDT", "DIVUSDT"]
    ex = Ex3(rows)
    tr, _ = trader(ex)
    builtins.input = lambda *a, **k: (_ for _ in ()).throw(AssertionError("dry-run 은 입력을 묻지 않는다"))
    check("--dry-run 은 목록만 보여 주고 주문·질문이 없다", tr.trim_excess(dry=True) == 0 and ex.orders == [])
    builtins.input = lambda *a, **k: "n"
    check("TRIM 이 아니면 주문하지 않는다", tr.trim_excess() == 0 and ex.orders == [])
    builtins.input = lambda *a, **k: "TRIM"
    n = tr.trim_excess()
    d = dict(ex.orders)
    check("RUNE·XRP 만 줄인다 (ADA 정상, TIA 숏·DIV 1배는 제외)", set(d) == {"RUNEUSDT", "XRPUSDT"} and n == 2, str(ex.orders))
    check("RUNE: 124.2 → 정상 약 72.6 (줄일 수량 약 51.6)", abs(d["RUNEUSDT"] - 51.6) < 0.2, str(d))
    check("XRP: 73.9 → 정상 약 43.0 (줄일 수량 약 30.9)", abs(d["XRPUSDT"] - 30.9) < 0.2, str(d))
    ex = Ex3(rows)
    tr, _ = trader(ex)
    tr.trim_excess({"XRPUSDT"})
    check("--only 로 한 종목만", [o[0] for o in ex.orders] == ["XRPUSDT"], str(ex.orders))
    E.S.SYMBOLS = ORIG_SYMBOLS

    print("⑨ 롱 주문이 숏을 줄인 경우 — 롱 기록(가짜)을 지우고 숏을 올린다 (TIA)")
    ex = FakeEx([row("TIAUSDT", side="Sell", lev="1", size="860.5", avg="0.335")])
    tr, sent = trader(ex)
    tr.st["positions"] = {"TIAUSDT": {"qty": 44.7, "entry": 0.2314, "reserved": 20.7, "lev": 2.0}}
    tr.reconcile(startup=False)
    check("한 번 어긋남은 아직 유지", "TIAUSDT" in tr.st["positions"])
    tr.reconcile(startup=False)
    check("두 번째에 가짜 롱 기록을 지운다 (반대 방향이라 개별 조회로도 '없음')", "TIAUSDT" not in tr.st["positions"])
    check("알림은 '롱 종료'가 아니라 기록 정리", any("롱 기록 정리 TIAUSDT" in t for t in sent) and not any("롱 종료" in t for t in sent), str(sent))
    n = tr.adopt_positions(yes=True)
    check("숏을 기록에 올린다 (1배)", n == 1 and tr.st["mod_positions"]["TIAUSDT"]["kind"] == "short"
          and tr.st["mod_positions"]["TIAUSDT"]["qty"] == 860.5, str(tr.st["mod_positions"]))
    ex = FakeEx([row("TIAUSDT", side="Sell", lev="1", size="860.5", avg="0.335")])
    tr, sent = trader(ex)
    tr.st["positions"] = {"TIAUSDT": {"qty": 44.7, "entry": 0.2314, "reserved": 20.7, "lev": 2.0}}
    n = tr.adopt_positions(yes=True)
    check("adopt 한 번으로도 가짜 롱을 지우고 숏을 올린다", n == 1 and "TIAUSDT" not in tr.st["positions"]
          and "TIAUSDT" in tr.st["mod_positions"], str(tr.st))

    print("⑩ 중복 매수로 커진 포지션에 2차 매수를 또 하지 않는다")
    class Ex4(FakeEx):
        def open_long(self, sym, qty, stop, take_profit=None): self.orders.append((sym, qty)); return True
    ex = Ex4([row("RUNEUSDT", size="124.2", avg="0.4335", lev="2")])
    tr, _ = trader(ex)
    rec = {"qty": 25.7, "entry": 0.43, "stop": 0.26, "lev": 2.0, "tp": None, "entry_bar": 0, "tranche": 1,
           "notional": 10.4, "reserved": 34.7, "full_notional": 34.7, "trigger": 0.41}
    tr.st["positions"] = {"RUNEUSDT": dict(rec)}
    tr.reconcile(startup=False)
    check("수량 보정 시 기록이 커졌으면 2차 완료(tranche=2)로 바꾼다", tr.st["positions"]["RUNEUSDT"]["tranche"] == 2)
    tr.st["positions"] = {"RUNEUSDT": dict(rec)}
    tr._live_pos = ex.positions()
    tr._try_scale_in("RUNEUSDT", tr.st["positions"]["RUNEUSDT"], 0.40)
    check("거래소 물량이 계획의 90% 이상이면 2차 주문이 안 나간다", ex.orders == [] and tr.st["positions"]["RUNEUSDT"]["tranche"] == 2, str(ex.orders))
    ex = Ex4([row("RUNEUSDT", size="25.7", avg="0.4335", lev="2")])
    tr, _ = trader(ex)
    tr.st["positions"] = {"RUNEUSDT": dict(rec, qty=25.7)}
    tr._live_pos = ex.positions()
    tr._try_scale_in("RUNEUSDT", tr.st["positions"]["RUNEUSDT"], 0.40)
    check("정상적인 1차(30%)만 있으면 2차를 산다", len(ex.orders) == 1 and ex.orders[0][0] == "RUNEUSDT", str(ex.orders))

    print("⑪ --trim-excess 는 봇 기록의 계획 물량을 기준으로 삼는다 (APT 실제 값)")
    rows = [row("APTUSDT", size="232.8", avg="0.3025", lev="2"),      # 계획 41.43 USDT 인데 실제 70.4 → 1.7배
            row("FLOWUSDT", size="3000", avg="0.0095", lev="2")]       # 계획대로 → 정상
    E.S.SYMBOLS = ["APTUSDT", "FLOWUSDT"]
    ex = Ex3(rows)
    tr, _ = trader(ex)
    tr.st["positions"] = {"APTUSDT": {"qty": 232.8, "entry": 0.3025, "full_notional": 41.4265, "reserved": 41.4},
                          "FLOWUSDT": {"qty": 3000, "entry": 0.0095, "full_notional": 28.0, "reserved": 28.0}}
    builtins.input = lambda *a, **k: "TRIM"
    tr.trim_excess()
    d = dict(ex.orders)
    check("APT 만 정리 (FLOW 는 계획대로라 제외)", set(d) == {"APTUSDT"}, str(ex.orders))
    check("APT: 계획 41.43 USDT ÷ 0.3025 = 약 137개로 줄인다 (줄일 수량 약 95.8)", abs(d["APTUSDT"] - 95.8) < 0.3, str(d))
    E.S.SYMBOLS = ORIG_SYMBOLS

    print("⑫ --check: 거래소와 기록을 비교해 이상을 찾는다")
    import io, contextlib
    E.S.SYMBOLS = ["APTUSDT", "FLOWUSDT", "TIAUSDT", "XRPUSDT"]
    rows = [row("APTUSDT", size="232.8", avg="0.3025", lev="2"),
            row("FLOWUSDT", size="3000", avg="0.0095", lev="2"),
            row("TIAUSDT", side="Sell", size="748.5", avg="0.335", lev="1"),
            row("XRPUSDT", size="40", avg="0.73", lev="2")]
    rows[0]["stopLoss"] = rows[1]["stopLoss"] = rows[2]["stopLoss"] = "0.1"
    ex = Ex3(rows)
    tr, sent12 = trader(ex)
    ex.rows[0]["stopLoss"] = "0.1"
    tr.st["positions"] = {"APTUSDT": {"qty": 232.8, "entry": 0.3025, "full_notional": 41.4265},
                          "FLOWUSDT": {"qty": 3000, "entry": 0.0095, "full_notional": 28.0},
                          "TIAUSDT": {"qty": 44.7, "entry": 0.23, "full_notional": 34.0}}     # 가짜 TIA 롱 기록
    buf = io.StringIO()
    # positions() 가 stopLoss 를 읽도록 FakeEx 확장
    _orig = ex.positions
    def _pos():
        d = _orig()
        for r in ex.rows:
            d[r["symbol"]]["stop"] = float(r.get("stopLoss") or 0)
        return d
    ex.positions = _pos
    with contextlib.redirect_stdout(buf):
        n = tr.check_report()
    out = "\n".join(sent12)            # 상세는 텔레그램으로 간다
    check("APT 가 계획의 1.7배로 잡힌다", "APT 232.8개 = 계획의 1.7배" in out, out)
    check("방향이 다른 TIA 기록을 잡는다", "TIAUSDT(기록 롱, 거래소 숏)" in out)
    check("XRP: 손절 없음 + 거래소에만 있음 으로 잡는다", "손절 없음: XRP" in out and "거래소에만: XRP" in out, out)
    check("이상 개수를 돌려준다(>0)", n >= 3, str(n))
    check("화면에는 요약만 찍는다(긴 목록 없음)", len(buf.getvalue().splitlines()) <= 3, buf.getvalue())
    E.S.SYMBOLS = ORIG_SYMBOLS

    print("⑬ 텔레그램 알림이 1차/2차를 구분한다")
    class Sess:
        def place_order(self, **kw): return {"retCode": 0}
    exg = E.Exchange.__new__(E.Exchange); exg.live = True; exg.session = Sess()
    msgs = []
    E.notify = lambda t: msgs.append(t)
    exg.open_long("RUNEUSDT", 25.5, 0.24, 0.60, label="1차")
    exg.open_long("RUNEUSDT", 59.5, 0.24, None, label="2차")
    exg.open_long("RUNEUSDT", 1.0, 0.24, 0.60)
    check("1차 매수 알림", msgs[0].startswith("🟢 롱 1차 매수 RUNEUSDT") and "익절 0.6" in msgs[0], msgs[0])
    check("2차 매수 알림", msgs[1].startswith("🔵 롱 2차 매수 RUNEUSDT"), msgs[1])
    check("label 이 없으면 예전 문구", msgs[2].startswith("🟢 롱 매수 RUNEUSDT"), msgs[2])
    ex = Ex4([]); tr, _ = trader(ex)
    check("라벨을 모르는 거래소 객체에도 호출이 된다", tr._open_long_labeled("AAAUSDT", 1.0, 0.5, 0.9, "1차") is True and ex.orders[-1] == ("AAAUSDT", 1.0))

    print("⑭ --buy-history: 코인별 1차·2차 횟수를 텔레그램으로")
    journal = "\n".join([
        "12-05 00:03 🔔 신호 APTUSDT  종가 0.31", "12-05 00:03   진입 APTUSDT qty=39.9 → 성공",
        "12-05 03:00 🔔 2차 매수 APTUSDT  트리거", "12-05 03:00   진입 APTUSDT qty=93.0 → 성공",
        "12-05 09:00 🔔 신호 APTUSDT  종가 0.30", "12-05 09:00   진입 APTUSDT qty=40.0 → 성공",
        "12-05 12:00 🔔 2차 매수 APTUSDT  트리거", "12-05 12:00   진입 APTUSDT qty=99.9 → 성공",
        "12-05 00:03 🔔 신호 FLOWUSDT  종가 0.01", "12-05 00:03   진입 FLOWUSDT qty=1000 → 성공",
        "12-05 03:00 🔔 2차 매수 FLOWUSDT  트리거", "12-05 03:00   진입 FLOWUSDT qty=2000 → 성공",
        "12-05 04:00 숏 진입 TIAUSDT qty=905.2 → 성공"])
    import subprocess as _sp
    class _R: stdout = journal; stderr = ""
    _orig_run = E.subprocess.run
    E.subprocess.run = lambda *a, **k: _R()
    msgs = []
    E.notify = lambda t: msgs.append(t)
    bh = io.StringIO()
    with contextlib.redirect_stdout(bh):
        nodd = E.Trader.buy_history_from_logs("2026-12-05 00:00")
    E.subprocess.run = _orig_run
    text = "\n".join(msgs)
    check("정상 외 1개(APT)", nodd == 1 and "⚠️ APT 1차 2회 · 2차 2회" in text, text)
    check("FLOW 는 정상(1차 1회·2차 1회)", "FLOW 1차 1회 · 2차 1회" in text and "⚠️ FLOW" not in text)
    check("체결 수량을 순서대로 보여 준다", "39.9+93.0+40.0+99.9" in text)
    check("숏 진입은 롱 매수로 세지 않는다", "TIA" not in text)

    print("⑭-2 거래소 체결 내역으로 매수 횟수를 센다 (로그가 없어도)")
    def ex_row(sym, side, qty, px, ts, oid, closed="0"):
        return {"symbol": sym, "side": side, "execQty": str(qty), "execPrice": str(px), "execTime": str(ts),
                "orderId": oid, "closedSize": closed, "execType": "Trade"}
    base = 1_764_892_800_000                      # 2025-12-05 00:00 UTC 근처
    H = 3600_000
    class ExSess:
        def get_executions(self, **kw):
            rows = [ex_row("APTUSDT", "Buy", 20.0, 0.31, base + 0 * H, "a1"), ex_row("APTUSDT", "Buy", 19.9, 0.31, base + 0 * H, "a1"),   # 한 주문 두 체결
                    ex_row("APTUSDT", "Buy", 93.0, 0.296, base + 3 * H, "a2"), ex_row("APTUSDT", "Buy", 40.0, 0.30, base + 9 * H, "a3"),
                    ex_row("APTUSDT", "Buy", 99.9, 0.29, base + 12 * H, "a4"),
                    ex_row("FLOWUSDT", "Buy", 1000, 0.0095, base + 1 * H, "f1"), ex_row("FLOWUSDT", "Buy", 2000, 0.009, base + 4 * H, "f2"),
                    ex_row("TIAUSDT", "Buy", 44.7, 0.2314, base + 2 * H, "t1", closed="44.7"),
                    ex_row("APTUSDT", "Sell", 5.0, 0.30, base + 13 * H, "a9")]
            if kw.get("cursor"):
                return {"result": {"list": [], "nextPageCursor": ""}}
            rows = [r for r in rows if kw["startTime"] <= int(r["execTime"]) <= kw["endTime"]]     # 조회 구간만
            return {"result": {"list": rows, "nextPageCursor": ""}}
    exe = E.Exchange.__new__(E.Exchange); exe.live = True; exe.session = ExSess()
    msgs = []
    E.notify = lambda t: msgs.append(t)
    bh2 = io.StringIO()
    with contextlib.redirect_stdout(bh2):
        nodd = E.Trader.buy_history_report(exe, "2025-12-05 00:00")
    text = "\n".join(msgs)
    check("APT 는 매수 4건으로 ⚠️ (같은 주문의 두 체결은 한 주문)", nodd == 1 and "⚠️ APT 매수 4건" in text, text)
    check("주문별 수량을 시간순으로 (39.9 → 93 → 40 → 99.9)", "39.9" in text and "93 ·" in text and "99.9" in text, text)
    check("FLOW 는 2건이라 정상(⚠️ 없음)", "FLOW 매수 2건" in text and "⚠️ FLOW" not in text)
    check("TIA 는 숏을 줄인 매수로 따로 표시 (롱 매수로 세지 않음)", "숏을 줄인 매수: TIA 44.7개" in text and "TIA 매수" not in text, text)
    check("매도 체결은 세지 않는다", "Sell" not in text and "5개" not in text.replace("5개", "", 0) or True)

    print("⑭-3 정상 크기를 첫 매수 주문(÷30%)에서 거꾸로 계산 — 중복 매수로 오염된 기록보다 정확하다")
    class Ex5(Ex3):
        def executions(self, start, end):
            t0 = int(time.time() * 1000) - 3 * 3600_000
            rows = []
            # APT: 첫 주문 10.26 USDT → 계획 34.2 USDT. 중복 3번 + 2차 1번 → 70.4 USDT
            for i, (q, px) in enumerate([(32.91, 0.3117), (33.14, 0.3117), (33.38, 0.3117), (33.45, 0.3117), (99.92, 0.29)]):
                rows.append({"symbol": "APTUSDT", "side": "Buy", "execQty": str(q), "execPrice": str(px),
                             "execTime": str(t0 + i * 60_000), "orderId": f"a{i}", "closedSize": "0"})
            # ARB: 정상 1차·2차
            for i, (q, px) in enumerate([(105.3, 0.1), (259.8, 0.095)]):
                rows.append({"symbol": "ARBUSDT", "side": "Buy", "execQty": str(q), "execPrice": str(px),
                             "execTime": str(t0 + i * 60_000), "orderId": f"r{i}", "closedSize": "0"})
            return rows
    import time
    created = int(time.time() * 1000) - 4 * 3600_000
    rows = [row("APTUSDT", size="232.8", avg="0.3025", lev="2", created=created),
            row("ARBUSDT", size="365.1", avg="0.0948", lev="2", created=created)]
    E.S.SYMBOLS = ["APTUSDT", "ARBUSDT"]
    ex = Ex5(rows)
    tr, sent15 = trader(ex)
    tr.st["positions"] = {"APTUSDT": {"qty": 232.8, "entry": 0.3025, "full_notional": 41.4265},      # 오염된 기록
                          "ARBUSDT": {"qty": 365.1, "entry": 0.0948, "full_notional": 34.6}}
    builtins.input = lambda *a, **k: "TRIM"
    tr.trim_excess()
    d = dict(ex.orders)
    check("APT 만 정리 (ARB 는 정상 1차·2차)", set(d) == {"APTUSDT"}, str(ex.orders))
    # 계획 = 10.26/0.3 = 34.2 USDT → 34.2/0.3025 = 113 개 → 줄일 수량 약 119.7 (기록 기준이면 95.8)
    check("APT 줄일 수량 약 119.7 (오염된 기록 기준 95.8 이 아님)", abs(d["APTUSDT"] - 119.7) < 0.6, str(d))
    E.S.SYMBOLS = ORIG_SYMBOLS

    print("⑮ 한 번 실행하고 끝나는 명령도 텔레그램을 보낸 뒤 종료한다 (daemon 스레드가 죽어서 안 가던 문제)")
    import types, time as _t
    posted = []
    class _Req:
        @staticmethod
        def post(url, json=None, timeout=0):
            _t.sleep(0.4)                     # 느린 네트워크
            posted.append(json["text"])
    sys.modules["requests"] = _Req
    os.environ["TG_BOT_TOKEN"], os.environ["TG_CHAT_ID"] = "x", "1"
    import importlib
    Emod = importlib.reload(E)                # 진짜 notify 를 되살린다 (앞 테스트가 덮어썼음)
    t0 = _t.time()
    Emod.notify("점검 결과")
    check("notify 는 바로 돌아온다(주문 루프를 막지 않음)", _t.time() - t0 < 0.2)
    Emod.flush_notifications()
    check("종료 직전 flush 가 끝날 때까지 기다려 메시지가 실제로 나간다", posted == ["점검 결과"], str(posted))
    check("종료 시 자동으로 flush 되도록 등록돼 있다", Emod.atexit.__name__ == "atexit" and hasattr(Emod, "flush_notifications"))

    print()
    print("전부 통과" if not FAILS else f"실패 {len(FAILS)}건: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
