"""
ml/idle_time_check.py — ml/idle_time.py 의 추세 보유가 우연인지: 같은 길이의 거래를 무작위 시점(±6개월)에 넣은 60개와 비교 (2026-12-26)
실행: python ml/idle_time_check.py
결과: 지금 39.7배 · 가짜 중간 32.9배(상위10% 52.0) · 진짜 30/40/50일선 114/106/119배. 가짜가 이긴 비율 전체 2% · ~2023 2~5% · 2024~ 0~5%.
      단 낙폭은 가짜 절반 안팎과 비슷하거나 더 크다(30일선 43%).
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
from multiprocessing import Pool
import ml.live_faithful as F

NS = 20
BIG = ("BTCUSDT", "ETHUSDT")
GR = {"big": BIG, "btc": BIG[:1], "eth": BIG[1:]}
V = {"지금": ("now", None, {})}
for n in (30, 40, 50): V[f"진짜{n}"] = ("now", ("big", n), dict(w=dict(idle=.2)))
for q in range(60): V[f"가짜{q}"] = ("now", (f"fake{q}", 40), dict(w=dict(idle=.2)))


def trend(X, syms, n):
    out = []; idx = X["idx"]
    for s in syms:
        d = X["Dd"][s]; c, o = d["close"].values, d["open"].values; t = pd.to_datetime(d["dt"].values); j = X["syms"].index(s)
        m = pd.Series(c).rolling(n).mean().values; r = pd.Series(c).pct_change(60).values; e = None
        for i in range(n, len(c) - 1):
            if e is None and c[i] > m[i] and r[i] > 0: e = i + 1
            elif e is not None and c[i] < m[i]:
                a, z = idx.get_indexer([t[e], t[i + 1]])
                if a >= 0 and z >= 0:
                    out.append(dict(kind="idle", j=j, sym=s, t=a, e1=o[e], t2=None, x=z, px=o[i + 1] - o[e] * .0003 * (i + 1 - e), why="time", lev=1.0, atopen=True, dt=t[e]))
                e = None
        if e is not None: out.append(dict(kind="idle", j=j, sym=s, t=idx.get_indexer([t[e]])[0], e1=o[e], t2=None, x=None, px=None, why="open", lev=1.0, atopen=False, dt=t[e]))
    return [q for q in out if q["t"] >= 0]


def mk(g, n):
    if g == "big": return trend(X, BIG, n)
    if g == "hold":
        out = []
        for s in BIG:      # 30일 단위로 계속 다시 산다
            j = X["syms"].index(s); P = X["P"]["open"][:, j]
            for a in range(0, len(P) - 180, 180): out.append(dict(kind="idle", j=j, sym=s, t=a, e1=P[a], t2=None, x=a + 180, px=P[a + 180] * 1.004 - P[a] * .009, why="time", lev=1.0, atopen=True, dt=X["idx"][a]))
        return [q for q in out if q["e1"] == q["e1"] and q["px"] == q["px"]]
    T = trend(X, BIG, n); P = X["P"]["open"]; out = []
    r = np.random.default_rng(int(g[4:]) if g.startswith("fake") else 0)
    for t in T:
        t = dict(t)
        if g == "cost":
            if t["px"]: t["px"] -= t["e1"] * (.004 + .0003 * (t["x"] - t["t"]) / 6)
        elif g == "late":
            a, z = t["t"] + 6, (t["x"] + 6 if t["x"] else None)
            if z is None or z >= len(P): continue
            t.update(t=a, x=z, e1=P[a, t["j"]], px=P[z, t["j"]] - P[a, t["j"]] * .0003 * (z - a) / 6)
        else:              # 같은 길이·같은 해의 무작위 시점
            if not t["x"]: continue
            L = t["x"] - t["t"]; a = int(np.clip(t["t"] + r.integers(-1095, 1095), 0, len(P) - L - 1)); a -= a % 6
            t.update(t=a, x=a + L, e1=P[a, t["j"]], px=P[a + L, t["j"]] - P[a, t["j"]] * .0003 * L / 6)
        if t["e1"] == t["e1"] and (t["px"] is None or t["px"] == t["px"]): out.append(t)
    return out


def init():
    global X, TT, ID
    X = F.prepare(); o = F.shorts(X) + F.divs(X); TT = {"now": F.longs(X, True) + o}
    F.TOUCH = True; TT["touch"] = F.longs(X, True) + o; F.TOUCH = False
    ID = {(g, n): mk(g, n) for g, n in {v[1] for v in V.values() if v[1]}}


def job(a):
    n, sd = a; k, i, kw = V[n]; T = TT[k] + (ID[i] if i else [])
    T = [t for t in T if not sd or hash((t["kind"], t["j"], t["t"] // 60, sd)) % 1000 >= 100]
    ec, el, g = F.run(X, T, dloss=.05, cb=.25, **kw); s = F.stats(ec, el); q = ec[:"2023-12-31"].iloc[-1]
    return dict(n=n, sd=sd, fin=s["fin"], a=q, h=ec.iloc[-1] / q, dd=s["dd"], ddl=s["ddl"], l1=s["l1"], med=s["med"], yr=s["yr"])


def idle_map():
    init(); ec, el, g = F.run(X, TT["now"], dloss=.05, cb=.25); on = np.zeros(len(ec), bool)
    for t in g: on[t["t"]:t["xb"]] = True
    d = ec.index.floor("1D") - pd.Timedelta(days=1); r = X["r60"].reindex(d).values
    lab = pd.cut(r, [-99, -15, -5, 10, 30, 999], labels=["≤-15", "-15~-5", "-5~10", "10~30", ">30"]); z = pd.DataFrame(dict(r=lab, idle=~on))
    print("BTC 60일 구간별 — 전체 시간 비중 / 그중 노는 비율:", " · ".join(f"{k} {len(v)/len(z)*100:.0f}%/{v.idle.mean()*100:.0f}%" for k, v in z.groupby("r")))



if __name__ == "__main__":
    with Pool(4, init) as p: R = pd.DataFrame(p.map(job, [(n, 0) for n in V], chunksize=2)).set_index("n")
    f = R[R.index.str.startswith("가짜")]
    print("지금", R.loc["지금", ["fin", "a", "h", "dd", "l1"]].round(2).to_dict()); print("가짜 60개 중간", f[["fin", "a", "h", "dd", "l1"]].median().round(2).to_dict(), "상위10%", f[["fin", "a", "h"]].quantile(.9).round(2).to_dict())
    for n in (30, 40, 50):
        r = R.loc[f"진짜{n}"]; print(n, r[["fin", "a", "h", "dd", "l1"]].round(2).to_dict(), "가짜가 이긴 비율 전체 %.0f%% ~23 %.0f%% 24~ %.0f%%" % tuple((f[c] >= r[c]).mean() * 100 for c in ("fin", "a", "h")), "낙폭 더 작은 가짜 %.0f%%" % ((f.dd <= r.dd).mean() * 100))
