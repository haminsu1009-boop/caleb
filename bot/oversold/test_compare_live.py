"""
bot/oversold/test_compare_live.py — 비교 도구가 알고 있는 답을 맞히는지 (거래소에 붙지 않는다)
    python -m bot.oversold.test_compare_live
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import pandas as pd
from bot.oversold import compare_live as C, strategy as S

FAIL = []
def check(n, ok, d=""):
    print(f"  {'✅' if ok else '❌'} {n}" + (f" — {d}" if d else "")); FAIL.extend([] if ok else [n])

def bars(sym, a="2026-10-20", z="2026-12-20"):
    d = pd.read_csv(f"data/{sym}_4h_all.csv.gz"); d["t"] = pd.to_datetime(d.iloc[:, 0], format="mixed")
    d = d[(d.t >= a) & (d.t < z)]
    return [(int(t.value // 10**6), o, h, l, c) for t, o, h, l, c in zip(d.t, d.open, d.high, d.low, d.close)]

SY = ["AAVEUSDT", "SOLUSDT", "TIAUSDT", "RUNEUSDT", "ADAUSDT", "CHZUSDT", "DOGEUSDT", "UNIUSDT"]
B = {s: bars(s) for s in SY}
since = int(pd.Timestamp("2026-12-01").value // 10**6)
BT = {s: [b for b in C.backtest_longs(B[s]) if b["t"] >= since] for s in SY}
check("12월 폭락 신호가 잡힌다", sum(map(len, BT.values())) >= 8, str({s[:-4]: len(v) for s, v in BT.items()}))

def rows(slip=.0005, fee=.00055, skip=(), dup=()):
    out, k = [], 0
    def add(s, side, q, px, t, closed, oid):
        out.append(dict(symbol=s, side=side, execQty=str(q), execPrice=str(px), execTime=str(t), closedSize=str(closed),
                        execFee=str(q * px * fee), orderId=oid))
    for s in SY:
        for b in BT[s]:
            if s in skip or b["ret"] is None: continue
            k += 1; q = 100 / b["avg"]
            for i in range(3 if s in dup else 1):      # 같은 주문이 두 번에 나뉘어 체결
                add(s, "Buy", q / 2, b["avg"] * (1 + slip), b["t"] + 60_000 + i, 0, f"{k}b{i}"); add(s, "Buy", q / 2, b["avg"] * (1 + slip), b["t"] + 61_000 + i, 0, f"{k}b{i}")
            m = 3 if s in dup else 1
            add(s, "Sell", q * m, b["px"] * (1 - slip), b["x"] + 60_000, q * m, f"{k}s")
    return out

r = C.compare(rows(), B, since); P = r["pairs"]
check("모든 거래가 짝지어진다", len(P) == sum(b["ret"] is not None for v in BT.values() for b in v) and not r["missed"] and not r["extra"], f"{len(P)}건")
mx = max(abs(p["cost"] - .21 * (1 + p["bt"] / 200)) for p in P)
check("넣은 비용(미끄러짐 0.10 + 수수료 0.11%)을 그대로 찾아낸다", mx < .02, f"최대 오차 {mx:.4f}%p")
check("수수료율", abs(r["fee"] - .055) < 1e-9)
check("청산 시점이 같다고 본다", all(p["same"] for p in P))
r = C.compare(rows(skip=("SOLUSDT",), dup=("TIAUSDT",)), B, since)
check("안 산 신호를 찾는다", set(r["missed"]) == {"SOLUSDT"})
check("중복 매수 거래는 뺀다", "TIAUSDT" in r["odd"] and all(p["sym"] != "TIAUSDT" for p in r["pairs"]))
pre = [dict(symbol="AAVEUSDT", side="Sell", execQty="1", execPrice="100", execTime=str(since + 1), closedSize="1", execFee="0.05", orderId="p"),
       dict(symbol="AAVEUSDT", side="Sell", execQty="1", execPrice="100", execTime=str(since + 2), closedSize="0", execFee="0.05", orderId="s"),
       dict(symbol="AAVEUSDT", side="Buy", execQty="1", execPrice="90", execTime=str(since + 3), closedSize="1", execFee="0.05", orderId="c")]
check("조회 전에 연 포지션과 숏은 롱으로 세지 않는다", C.live_longs(pre) == {})
check("거래가 없어도 보고서가 나온다", "없다" in C.report(C.compare([], B, since), since))
src = open(C.__file__, encoding="utf-8").read()
check("주문 함수를 부르지 않는다", not any(w in src for w in ("place_order", "open_long(", "close_long(", "set_stop", "set_leverage", "open_short(")))
# 연구용 시뮬레이터(2차 닿는 즉시)와 같은 거래인지
import ml.live_faithful as F
F.TOUCH = True; X = F.prepare(); L = {(t["sym"], int(t["dt"].value // 10**6)): t for t in F.longs(X)}
bad = [(s, b["why"]) for s in SY for b in BT[s] if b["ret"] is not None and (lambda t: t is None or abs(t["px"] / b["px"] - 1) > 1e-6)(L.get((s, b["t"])))]
check("연구용 시뮬레이터와 거래가 같다", not bad, str(bad))
print("\n" + C.report(C.compare(rows(dup=("TIAUSDT",)), B, since), since))
print("\n전부 통과" if not FAIL else f"\n실패 {len(FAIL)}건: {FAIL}"); sys.exit(bool(FAIL))
