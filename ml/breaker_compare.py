"""
ml/breaker_compare.py — 차단기 15·20·25·30·35%·없음 비교 (2026-12-26, 사용자 요청)
① 정상: 신호 10%를 무작위로 뺀 20개 세계 중간값  ② 매달 30만원 입금 3년(시작 72번)
③ 고장: 전략이 안 통하게 된 상황 — 롱·다이버 청산가를 8% 낮추고 숏은 8% 높여 거래당 기대값을 음수로 만든다. 2년, 시작 32번.
실행: PYTHONHASHSEED=0 python ml/breaker_compare.py
결과 (차단기: 정상 중간 최종 · 2024~ · 낙폭 종가/장중 · 1년손실 | 입금 3년 중간·20%보다 나음/못함 | 고장 2년 중간·최악):
  15%  18.1배 · 4.50 · 28/34% · 14% | 2,559만 ·  8/49% | -42% · -60%
  20%  19.7배 · 4.70 · 35/40% ·  9% | 2,602만 ·   -    | -36% · -57%   ← 지금
  25%  29.7배 · 5.09 · 36/40% ·  8% | 3,027만 · 43/32% | -37% · -68%
  30%  27.5배 · 5.09 · 36/40% ·  8% | 3,011만 · 28/51% | -40% · -67%
  35%  31.4배 · 5.09 · 36/40% ·  8% | 3,004만 · 28/53% | -40% · -68%
  없음 32.9배 · 5.09 · 36/40% ·  8% | 3,064만 · 50/32% | -45% · -61%
  바꾼다면 30%보다 25%. 단 이득은 2022-05·2024-07 두 사건, 고장 시 최악은 20%가 약 10%p 낫다. 사용자 결정.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
from multiprocessing import Pool
import ml.live_faithful as F

CB = (.15, .20, .25, .30, .35, 9.); DEP = 222 / 1277.16


def init():
    global X, T, BAD
    X = F.prepare(); T = F.longs(X, True) + F.shorts(X) + F.divs(X)
    BAD = [dict(t, px=t["px"] * (1.08 if t["kind"] == "short" else .92)) if t["px"] else t for t in T]


def job(a):
    k, cb, z = a
    if k == "n":
        ec, el, _ = F.run(X, [t for t in T if not z or hash((t["kind"], t["j"], t["t"] // 60, z)) % 1000 >= 100], dloss=.05, cb=cb)
        s = F.stats(ec, el); q = ec[:"2023-12-31"].iloc[-1]
        return dict(k=k, cb=cb, z=z, v=s["fin"], a=q, h=ec.iloc[-1] / q, dd=s["dd"], ddl=s["ddl"], l1=s["l1"], med=s["med"])
    yrs = 3 if k == "d" else 2
    ec, el, _ = F.run(X, T if k == "d" else BAD, dloss=.05, cb=cb, start=z, end=z + pd.DateOffset(years=yrs), dep=DEP if k == "d" else 0)
    return dict(k=k, cb=cb, z=z, v=ec.iloc[-1], dd=(1 - ec / ec.cummax()).max() * 100)


if __name__ == "__main__":
    J = [("n", c, s) for c in CB for s in range(21)] + [("d", c, s) for c in CB for s in pd.date_range("2018-01-01", "2023-12-01", freq="MS")] \
        + [("b", c, s) for c in CB for s in pd.date_range("2018-01-01", "2024-10-01", freq="QS")]
    with Pool(4, init) as p: R = pd.DataFrame(p.map(job, J, chunksize=4))
    name = lambda c: "없음" if c > 1 else f"{c*100:.0f}%"
    N = R[(R.k == "n") & (R.z != 0)]; b = N[N.cb == .2].set_index("z").v
    for c in CB:
        g = N[N.cb == c].set_index("z"); m = g.drop(columns="k").median(); f = R[(R.k == "n") & (R.cb == c) & (R.z == 0)].iloc[0]
        d = R[(R.k == "d") & (R.cb == c)].set_index("z").v; d0 = R[(R.k == "d") & (R.cb == .2)].set_index("z").v
        x = R[(R.k == "b") & (R.cb == c)]
        print(f"{name(c):<5}정상 전체신호 {f.v:.1f} 중간 {m.v:.1f}배(하위10% {g.v.quantile(.1):.1f}) 24~ {m.h:.2f} 낙폭 {m.dd:.0f}/{m.ddl:.0f}% 1년손실 {m.l1:.0f}% 중간1년 {m.med:+.0f}% 20%보다 나음 {(g.v > b).mean()*100:.0f}% | "
              f"입금3년 중간 {d.median()*172.7:,.0f}만 하위10% {d.quantile(.1)*172.7:,.0f}만 나음/못함 {(d > d0*1.01).mean()*100:.0f}/{(d < d0*.99).mean()*100:.0f}% | "
              f"고장2년 중간 {(x.v.median()-1)*100:+.0f}% 최악 {(x.v.min()-1)*100:+.0f}% 낙폭 {x.dd.median():.0f}%", flush=True)
