"""
ml/paper_trend.py — BTC·ETH 추세 보유 모의 기록 (돈을 쓰지 않는다, 2026-12-26 사용자 지시)

규칙은 시작할 때 고정했다. 결과를 보고 바꾸면 모의 기록의 의미가 없으므로 바꾸지 않는다.
  산다: 일봉 종가 > 40일 평균 그리고 60일 수익률 > 0        판다: 일봉 종가 < 40일 평균
  한 종목에 자본의 20%, 1배. 비용 왕복 0.40% + 하루 0.03%(펀딩). 가격은 신호가 난 날의 종가(2020년 이후 다음날 시가와 0.2% 넘게 다른 날이 거의 없다).
기록: reports/paper/trend_log.csv 에 신호가 난 날마다 한 줄씩 '덧붙이기만' 한다. recorded_at 은 실제로 적은 시각이라
      나중에 과거를 고쳐 적지 않았다는 증거가 된다. 어디까지 봤는지는 trend_state.json.
판단 시점(미리 정함): 끝난 거래 10건 또는 2027-06-26 중 먼저 오는 때. 10건 누적(지갑 기준)이 백테스트 하위 5%인 -11.2% 보다 나쁘면 폐기.
      (백테스트에서도 10건 누적이 손실인 경우가 30%, 중간은 +9.0% 다. 10건으로 '된다'는 증명은 안 된다.)
      기록이 좋아도 실거래 적용은 사용자가 정한다.

    python ml/paper_trend.py             # 새 데이터 반영하고 한 줄 요약
    python ml/paper_trend.py --selftest  # 과거를 하루씩 흘려 백테스트와 같은 거래가 나오는지
매일 ml/strategy_health.py 가 부르고, 요약 한 줄이 점검 텔레그램에 붙는다.
"""
from __future__ import annotations
import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import pandas as pd
import ml.short_setups as SS

SYMS = ("BTCUSDT", "ETHUSDT")
MA, MOM, WEIGHT, FEE, FUND = 40, 60, 0.20, 0.40, 0.03
START = pd.Timestamp("2026-12-24")           # 이 날까지는 이미 본 데이터 — 다음 날부터 기록한다
LOG, STATE = "reports/paper/trend_log.csv", "reports/paper/trend_state.json"
COLS = ["recorded_at", "date", "symbol", "action", "price", "ma40", "ret60", "trade_ret"]


def step(d: pd.DataFrame, i: int, pos: dict | None):
    """i번째 일봉이 끝난 뒤의 판단. (행동, 새 포지션, 값) — 그날까지의 값만 본다."""
    c = d["close"].values; m = c[i - MA + 1:i + 1].mean(); r = (c[i] / c[i - MOM] - 1) * 100
    v = dict(price=float(c[i]), ma40=float(m), ret60=float(r))
    if pos is None and c[i] > m and r > 0:
        return "BUY", dict(price=float(c[i]), date=str(d["dt"].iloc[i].date())), v
    if pos is not None and c[i] < m:
        return "SELL", None, v
    return None, pos, v


def net(entry: float, px: float, days: int) -> float:
    return (px / entry - 1) * 100 - FEE - FUND * days


def advance(data: dict, state: dict, now: str) -> list:
    """아직 안 본 날을 날짜 순서대로 처리하고 새 기록을 돌려준다. state 를 고친다."""
    rows = []
    for s, d in data.items():
        last = pd.Timestamp(state["last"].get(s, START))
        for i in d.index[(d["dt"] > last)]:
            if i < MOM: continue
            pos = state["pos"].get(s); act, new, v = step(d, i, pos)
            if act:
                day = d["dt"].iloc[i]
                tr = round(net(pos["price"], v["price"], (day - pd.Timestamp(pos["date"])).days), 2) if act == "SELL" else ""
                rows.append(dict(recorded_at=now, date=str(day.date()), symbol=s, action=act, price=v["price"],
                                 ma40=round(v["ma40"], 4), ret60=round(v["ret60"], 2), trade_ret=tr))
            state["pos"][s] = new; state["last"][s] = str(d["dt"].iloc[i].date())
    return sorted(rows, key=lambda r: (r["date"], r["symbol"]))


def closed_days(d: pd.DataFrame, now: pd.Timestamp) -> pd.DataFrame:
    return d[d["dt"] + pd.Timedelta(days=1) <= now].reset_index(drop=True)      # 진행 중인 오늘 봉은 버린다


def summary(data: dict, state: dict, log: pd.DataFrame, new: list) -> list:
    out = []
    for r in new:
        out.append(f"🧪 모의 {'매수' if r['action'] == 'BUY' else '매도'} {r['symbol'][:-4]} {r['price']:,.0f} ({r['date'][5:]} 종가)"
                   + (f" · 결과 {r['trade_ret']:+.1f}%" if r["action"] == "SELL" else ""))
    now = []
    for s, d in data.items():
        c = float(d["close"].iloc[-1]); m = float(d["close"].tail(MA).mean()); r = (c / float(d["close"].iloc[-1 - MOM]) - 1) * 100
        p = state["pos"].get(s)
        now.append(f"{s[:-4]} 보유 {net(p['price'], c, (d['dt'].iloc[-1] - pd.Timestamp(p['date'])).days):+.1f}%" if p
                   else f"{s[:-4]} 대기(40일선 {(c / m - 1) * 100:+.1f}%, 60일 {r:+.0f}%)")
    t = pd.to_numeric(log.loc[log["action"] == "SELL", "trade_ret"]) if len(log) else pd.Series(dtype=float)
    done = f"끝난 {len(t)}건 이김 {(t > 0).sum()} · 지갑 {t.sum() * WEIGHT:+.1f}%" if len(t) else "끝난 거래 0건"
    return out + [f"🧪 모의 추세(돈 안 씀): {' · '.join(now)} | {done}"]


def update() -> list:
    now = pd.Timestamp.now("UTC").tz_localize(None)
    data = {s: closed_days(SS.load_daily(s), now) for s in SYMS}
    state = json.load(open(STATE)) if os.path.exists(STATE) else {"last": {}, "pos": {}}
    new = advance(data, state, f"{now:%Y-%m-%d %H:%M}")
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    if new or not os.path.exists(LOG):
        pd.DataFrame(new, columns=COLS).to_csv(LOG, mode="a", header=not os.path.exists(LOG), index=False)
    for s in SYMS: state["last"].setdefault(s, str(START.date())); state["pos"].setdefault(s, None)
    json.dump(state, open(STATE, "w"), indent=1)
    return summary(data, state, pd.read_csv(LOG), new)


def selftest():
    import numpy as np, ml.live_faithful as F, ml.idle_time as I
    X = F.prepare(); bad = 0; allr = []
    for s in SYMS:
        d = X["Dd"][s]; st = {"last": {s: "2017-01-01"}, "pos": {}}; got = []
        for k in range(MOM + 1, len(d) + 1, 7): got += advance({s: d.iloc[:k]}, st, "t")          # 일주일씩 늦게 봐도 같아야 한다
        got += advance({s: d}, st, "t"); again = advance({s: d}, st, "t")
        b = [r["date"] for r in got if r["action"] == "BUY"]
        want = [str((t["dt"] - pd.Timedelta(days=1)).date()) for t in I.trend(X, (s,), MA)]
        rs = [r["trade_ret"] for r in got if r["action"] == "SELL"]
        T = [t for t in I.trend(X, (s,), MA) if t["px"]]
        diff = [abs(x - ((t["px"] / t["e1"] - 1) * 100 - FEE)) for x, t in zip(rs, T) if t["dt"].year >= 2019]    # 2017년은 시가·종가 틈이 커서 뺀다
        ok = b[:len(want)] == want and len(b) - len(want) <= 1 and not again and len(rs) >= len(T) and max(diff) < .25
        print("✅" if ok else "❌", s, f"매수 {len(b)}건 백테스트 {len(want)}건 · 수익률 최대 차이 {max(diff):.2f}%p(2019~ {len(diff)}건)"); bad += not ok
        allr += [(r["date"], r["trade_ret"]) for r in got if r["action"] == "SELL"]
    v = np.array([r for _, r in sorted(allr)]); w = np.array([v[i:i + 10].sum() for i in range(len(v) - 9)]) * WEIGHT
    print(f"10건 누적(지갑 %): 하위5% {np.quantile(w, .05):+.1f} · 중간 {np.median(w):+.1f} · 손실이던 비율 {(w < 0).mean() * 100:.0f}%")
    return bad


if __name__ == "__main__":
    if "--selftest" in sys.argv: sys.exit(selftest())
    print("\n".join(update()))
