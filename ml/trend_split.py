"""
ml/trend_split.py — BTC·ETH 추세 보유에 분할매수를 넣으면 덜 지나 (2026-12-26, 사용자 제안)
기준: 40일선·60일 수익률>0·20%씩·1배(ml/paper_trend.py). 크기 합은 같게 두고 사는 방법만 바꾼다. 차단기 25%, 20개 세계 중간값.
실행: PYTHONHASHSEED=0 python ml/trend_split.py
결과 (추세 거래만: 승률·번 것·잃은 것·합 | 지갑: 최종·2024~·낙폭 종가/장중):
  한 번에        32% +1703 -533 = +1170 | 95.1배 6.26 39/41%   ← 모의 기록 중
  -3/-5/-10%에 더 32~34%, 잃은 것 -404/-358/-296 이지만 번 것 1191/1141/1017 → 합 788/783/722 | 77/77/58배 → 기각
  +5%에 더        23% +1491 -381 = +1110 | 90.2배 6.13 36/39% → 덜 잃는 방식 중 가장 낫다. 한 번에를 이긴 비율 25%(2024~ 0%)
  +10%·5일 버티면 합 1060·1132 | 69·78배. 3조각(30·40·50) 97.4배 6.38 37/39%(이김 60%), 3조각(20·40·60) 73.1배.
  평균선 여유 1~5% 승률 39~48%로 오르지만 질 때 -7~-13%로 커져 합은 그대로(1103~1172) | 72~96배.
  결론: 뚜렷이 나은 것 없음. 모의 규칙 유지. '+5%에 더'는 위험을 줄이고 싶을 때의 대안.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
from multiprocessing import Pool
import ml.live_faithful as F

NS = 20; BIG = ("BTCUSDT", "ETHUSDT")
V = {"추세 없음": None, "한 번에(지금 모의)": {},
     "떨어질 때 -3%에 절반 더": dict(add=("dn", .03)), "떨어질 때 -5%에 절반 더": dict(add=("dn", .05)), "떨어질 때 -10%에 절반 더": dict(add=("dn", .10)),
     "오를 때 +5%에 절반 더": dict(add=("up", .05)), "오를 때 +10%에 절반 더": dict(add=("up", .10)), "5일 버티면 절반 더": dict(add=("day", 5)),
     "3조각(20·40·60일선)": dict(ma=(20, 40, 60)), "3조각(30·40·50일선)": dict(ma=(30, 40, 50)),
     "여유 1%(넘을 때·깰 때)": dict(buf=.01), "여유 2%": dict(buf=.02), "여유 3%": dict(buf=.03), "여유 5%": dict(buf=.05)}


def trades(X, ma=(40,), add=None, buf=0.0):
    out = []; idx = X["idx"]
    for s in BIG:
        d = X["Dd"][s]; o, l, c = (d[k].values for k in ("open", "low", "close")); t = pd.to_datetime(d["dt"].values); j = X["syms"].index(s)
        r = pd.Series(c).pct_change(60).values
        for q, n in enumerate(ma):
            m = pd.Series(c).rolling(n).mean().values; e = None
            def put(e, z, two):
                a = idx.get_indexer([t[e]])[0]; zz = idx.get_indexer([t[z]])[0] if z is not None else None
                if a < 0 or (zz is not None and zz < 0): return
                f = .5 if add else 1.0; t2 = idx.get_indexer([t[two[0]]])[0] if two else None
                w = f + (1 - f if two else 0); px = None
                if z is not None: px = o[z] - o[e] * .0003 * (z - e)
                out.append(dict(kind="idle", j=j, sym=s, t=a, e1=o[e], t2=t2, e2=two[1] if two else None, f1=f, mw=1 / len(ma), slot=q if len(ma) > 1 else None,
                                x=zz, px=px, why="time" if z is not None else "open", lev=1.0, atopen=z is not None, dt=t[e], used=w))
            two = None
            for i in range(max(n, 60), len(c) - 1):
                if e is None:
                    if c[i] > m[i] * (1 + buf) and r[i] > 0: e, two = i + 1, None
                    continue
                if add and two is None and i >= e:
                    k, v = add
                    if k == "dn" and l[i] <= o[e] * (1 - v): two = (i, min(o[i], o[e] * (1 - v))) if i > e else (i, o[e] * (1 - v))
                    elif k == "up" and c[i] >= o[e] * (1 + v) and c[i] >= m[i]: two = (i + 1, o[i + 1])
                    elif k == "day" and i - e + 1 >= v and c[i] >= m[i]: two = (i + 1, o[i + 1])
                if c[i] < m[i] * (1 - buf):
                    put(e, i + 1, two); e = None
            if e is not None: put(e, None, two)
    return out


def init():
    global X, T, ID
    X = F.prepare(); T = F.longs(X, True) + F.shorts(X) + F.divs(X); ID = {n: [] if v is None else trades(X, **v) for n, v in V.items()}


def job(a):
    n, sd = a; tr = [t for t in T + ID[n] if not sd or hash((t["kind"], t["j"], t.get("slot"), t["t"] // 60, sd)) % 1000 >= 100]
    ec, el, g = F.run(X, tr, dloss=.05, cb=.25, w=dict(idle=.2)); s = F.stats(ec, el); q = ec[:"2023-12-31"].iloc[-1]
    return dict(n=n, sd=sd, fin=s["fin"], a=q, h=ec.iloc[-1] / q, dd=s["dd"], ddl=s["ddl"], l1=s["l1"], y18=s["yr"][2018], y22=s["yr"][2022])


if __name__ == "__main__":
    init()
    for n, v in ID.items():      # 추세 거래만: 코인당 20%를 다 썼을 때를 1로 본 수익(%)
        if not v: continue
        r = []; yr = []
        for t in v:
            if not t["px"]: continue
            f = t["f1"]; legs = [(f, t["e1"])] + ([(1 - f, t["e2"])] if t["t2"] is not None else [])
            r.append(sum(w * ((t["px"] / e - 1) * 100 - .4) for w, e in legs) * t["mw"]); yr.append(t["dt"].year)
        r, yr = np.array(r), np.array(yr); w, l = r[r > 0], r[r <= 0]
        print(f"{n:<22}{len(r):>4}건 승률 {len(w)/len(r)*100:3.0f}% 이길 때 {w.mean():+5.1f} 질 때 {l.mean():+5.1f} 최악 {r.min():+6.1f} | 합 {r.sum():+6.0f} (번 것 {w.sum():+5.0f} 잃은 것 {l.sum():+5.0f}) 24~ {r[yr >= 2024].sum():+4.0f} | 18년 {r[yr == 2018].sum():+4.0f} 22년 {r[yr == 2022].sum():+4.0f}")
    with Pool(4, init) as p: R = pd.DataFrame(p.map(job, [(n, s) for n in V for s in range(1, NS + 1)], chunksize=4))
    b = R[R.n == "한 번에(지금 모의)"].set_index("sd")
    for n in V:
        g = R[R.n == n].set_index("sd"); m = g.drop(columns="n").median()
        print(f"{n:<22}지갑 {m.fin:6.1f}배 ~23 {m.a:5.1f} 24~ {m.h:4.2f} 낙폭 {m.dd:.0f}/{m.ddl:.0f}% 1년손실 {m.l1:.0f}% 18년 {m.y18:+.0f} 22년 {m.y22:+.0f} | '한 번에'를 이김 전체 {(g.fin > b.fin).mean()*100:.0f} · 24~ {(g.h > b.h).mean()*100:.0f}%", flush=True)
