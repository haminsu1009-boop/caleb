"""
ml/trend_breaker.py — 추세 보유를 넣을 때 차단기를 어떻게 셀까 (2026-12-26, 사용자 요청)
'기존용' = 추세(BTC·ETH) 손익을 뺀 수익률로 차단기 판단, 추세는 그 차단기에 안 걸린다. '전체용' = 계좌 전체가 줄면 모두 30일 멈춤.
① 신호 10% 뺀 20개 세계 중간값 ② 고장: 모든 거래 청산가를 8% 나쁘게, 2년, 시작 28번
실행: PYTHONHASHSEED=0 python ml/trend_breaker.py
결과 (중간 최종 · 2024~ · 낙폭 종가/장중 · 1년손실 | 고장 2년 중간/최악):
  추세 없음 25%        29.7 · 5.09 · 36/40 · 8 | -37/-68
  추세·지금 방식 25%    93.6 · 6.21 · 39/41 · 7 | -49/-68
  추세·지금 방식 30/35% 92.4/99.2 · 6.10 · 43/47 · 9/6 | -44/-80, -46/-81
  기존용 25%          111.9 · 6.10 · 43/47 · 6 | -53/-82   (+하루손실도 126.6 · 6.21 · 44/49 · 6 | -51/-82)
  기존용 25%+전체 40%  111.1 · 6.10 · 43/47 · 6 | -51/-77
  결론: 기각. 이득은 2023년 이전뿐이고(2024~ 같거나 조금 나쁨) 낙폭 +4%p·장중 +6%p, 고장 최악 -68→-82%. 추세를 넣더라도 차단기는 지금 방식 25%.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
from multiprocessing import Pool
import ml.live_faithful as F, ml.idle_time as I

NS = 20; W = dict(w=dict(idle=.2))
V = {"추세 없음·25%": (0, dict(cb=.25)), "추세·지금 방식 25%": (1, dict(cb=.25)), "추세·지금 방식 30%": (1, dict(cb=.30)), "추세·지금 방식 35%": (1, dict(cb=.35)),
     "기존용 20%": (1, dict(cb=.20, core=True)), "기존용 25%": (1, dict(cb=.25, core=True)), "기존용 30%": (1, dict(cb=.30, core=True)),
     "기존용 25%+하루손실도": (1, dict(cb=.25, core=True, core_day=True)),
     "기존용 25%+전체 35%": (1, dict(cb=.25, core=True, cb_all=.35)), "기존용 25%+전체 40%": (1, dict(cb=.25, core=True, cb_all=.40))}


def init():
    global A, B, X
    X = F.prepare(); T = F.longs(X, True) + F.shorts(X) + F.divs(X); R = I.trend(X, I.BIG, 40); A = {0: T, 1: T + R}
    bad = lambda t: dict(t, px=t["px"] * (1.08 if t["kind"] == "short" else .92)) if t["px"] else t
    B = {k: [bad(t) for t in v] for k, v in A.items()}


def job(a):
    n, k, z = a; i, kw = V[n]; H = []
    if k == "n":
        T = [t for t in A[i] if not z or hash((t["kind"], t["j"], t["t"] // 60, z)) % 1000 >= 100]
        ec, el, g = F.run(X, T, dloss=.05, halts=H, **W, **kw); s = F.stats(ec, el); q = ec[:"2023-12-31"].iloc[-1]
        return {**dict(n=n, k=k, z=z, v=s["fin"], a=q, h=ec.iloc[-1] / q, dd=s["dd"], ddl=s["ddl"], l1=s["l1"], halts=len(H), longs=sum(t["kind"] == "long" for t in g)), **s["yr"]}
    ec, el, _ = F.run(X, B[i], dloss=.05, start=z, end=z + pd.DateOffset(years=2), **W, **kw)
    return dict(n=n, k=k, z=z, v=ec.iloc[-1], dd=(1 - ec / ec.cummax()).max() * 100)


if __name__ == "__main__":
    J = [(n, "n", s) for n in V for s in range(NS + 1)] + [(n, "b", s) for n in V for s in pd.date_range("2018-01-01", "2024-10-01", freq="QS")]
    with Pool(4, init) as p: R = pd.DataFrame(p.map(job, J, chunksize=4))
    N = R[(R.k == "n") & (R.z != 0)]; b = N[N.n == "추세·지금 방식 25%"].set_index("z")
    for n in V:
        g = N[N.n == n].set_index("z"); m = g.drop(columns=["n", "k"]).median(); f = R[(R.n == n) & (R.k == "n") & (R.z == 0)].iloc[0]; x = R[(R.n == n) & (R.k == "b")]
        print(f"{n:<20}전체신호 {f.v:6.1f} 작동 {f.halts:.0f} 롱 {f.longs:.0f} | 중간 {m.v:6.1f} ~23 {m.a:5.1f} 24~ {m.h:4.2f} 낙폭 {m.dd:.0f}/{m.ddl:.0f}% 1년손실 {m.l1:.0f}% 작동 {m.halts:.0f} | 이김 {(g.v > b.v).mean()*100:.0f}/{(g.a > b.a).mean()*100:.0f}/{(g.h > b.h).mean()*100:.0f} | "
              f"고장 중간 {(x.v.median()-1)*100:+.0f} 최악 {(x.v.min()-1)*100:+.0f} 낙폭 {x.dd.median():.0f}% | " + " ".join(f"{y%100}:{m[y]:+.0f}" for y in range(2018, 2027)), flush=True)
