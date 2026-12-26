"""
ml/live_levers.py — 실거래와 같은 시뮬레이터(ml/live_faithful.py)로 지금 규칙 재검증 + 수익 손잡이 비교 (2026-12-25, 사용자 요청)
방법: 신호 묶음(코인·10일)을 무작위로 10% 뺀 20개 세계에서 같은 씨앗으로 돌려 중간값을 본다. '이김' = 같은 세계에서 지금보다 큰 비율.
실행: PYTHONHASHSEED=0 python ml/live_levers.py
결과 (중간값: 최종배수 · ~2023 · 2024~ · 낙폭 종가/장중 · 1년손실):
  지금 19.7 · 4.1 · 4.70 · 35/40% · 9%
  규칙 재검증 — 횡보 2배 빼면 12.1배, 숏 옛 방식 18.4배, 모듈 하나씩 빼면 11.0/12.3/3.0배 → 지금 규칙 유지가 맞다.
    폭락·급락 2배를 빼면 15.5배·낙폭 52%(2024~만 5.94로 좋음).
  차단기 25/30/35%: 29.7/27.5/31.4배, 2024~ 5.09, 낙폭 그대로, 1년손실 8% → 조건부 채택 권고(30%).
    단 이득은 2022(+12→+56%)와 2024(+77→+97%) 두 사건에서만 나온다. 시작일 32개 중 26개 나음·2개 나쁨(최악 0.98배).
  차단기 30%+롱 2%: 42.1배이지만 낙폭 46/51%·1년손실 12% (위험을 더 지는 것일 뿐). 2.5~3%는 더 벌지도 못하고 낙폭 54~60%.
  차단기 30%+숏 50% 19.4배, 다이버 30% 13.8배, 전부 0.75배 크기 16.7배·낙폭 30/35%.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
from multiprocessing import Pool
import ml.live_faithful as F

NS = 20      # '지금' = 비교 당시 차단기 20%
V = {"지금": ("now", {}),
     "[규칙] 횡보장 2배 빼기": ("nomid", {}), "[규칙] 폭락·급락 2배 빼기": ("nobear", {}), "[규칙] 전부 2배": ("all2", {}),
     "[규칙] 숏 옛 방식(손절50·트레일X)": ("oldshort", {}),
     "숏 빼기": ("now", dict(w=dict(short=0))), "다이버 빼기": ("now", dict(w=dict(div=0))), "롱 빼기": ("now", dict(w=dict(long=0))),
     "차단기 25%": ("now", dict(cb=.25)), "차단기 30%": ("now", dict(cb=.30)), "차단기 35%": ("now", dict(cb=.35)),
     "30%+롱 2%": ("now", dict(cb=.30, w=dict(long=.02))), "30%+롱 2.5%": ("now", dict(cb=.30, w=dict(long=.025))), "30%+롱 3%": ("now", dict(cb=.30, w=dict(long=.03))),
     "30%+숏 50%": ("now", dict(cb=.30, w=dict(short=.5))), "30%+다이버 30%": ("now", dict(cb=.30, w=dict(div=.3))), "30%+숏 주당 2건": ("now", dict(cb=.30, short_cap=2)),
     "30%+전부 0.75배": ("now", dict(cb=.30, w=dict(long=.01125, short=.3, div=.3)))}


def init():
    global X, TT
    X = F.prepare(); REG, MOD = F.REG, F.MOD
    L, Sh, D = F.longs(X, True), F.shorts(X), F.divs(X); TT = {"now": L + Sh + D}
    keep = REG.mid_regime; REG.mid_regime = lambda r: False; TT["nomid"] = F.longs(X, True) + Sh + D; REG.mid_regime = lambda r: True
    TT["all2"] = F.longs(X, True) + Sh + D; REG.mid_regime = keep
    B, H = X["B"], X["hits"]; X["B"], X["hits"] = B & False, H[:0]; TT["nobear"] = F.longs(X, True) + Sh + D; X["B"], X["hits"] = B, H
    a = MOD.SHORT_STOP, MOD.SHORT_TRAIL_ARM; MOD.SHORT_STOP, MOD.SHORT_TRAIL_ARM = 50.0, 1e9
    TT["oldshort"] = L + F.shorts(X) + D; MOD.SHORT_STOP, MOD.SHORT_TRAIL_ARM = a


def job(a):
    n, sd = a; k, kw = V[n]
    T = [t for t in TT[k] if not sd or hash((t["kind"], t["j"], t["t"] // 60, sd)) % 1000 >= 100]
    ec, el, _ = F.run(X, T, **dict(dict(dloss=.05, cb=.20), **kw)); s = F.stats(ec, el); q = ec[:"2023-12-31"].iloc[-1]
    return dict(n=n, sd=sd, fin=s["fin"], a=q, h=ec.iloc[-1] / q, dd=s["dd"], ddl=s["ddl"], l1=s["l1"], med=s["med"], y18=s["yr"][2018])


if __name__ == "__main__":
    with Pool(os.cpu_count(), init) as p:
        R = pd.DataFrame(p.map(job, [(n, s) for n in V for s in range(NS + 1)], chunksize=3))
    E = R[R.sd > 0]; b = E[E.n == "지금"].set_index("sd")
    for n in V:
        g = E[E.n == n].set_index("sd"); m = g.drop(columns="n").median(); f = R[(R.n == n) & (R.sd == 0)].fin.iloc[0]
        print(f"{n:<30}전체신호 {f:5.1f} | 중간 {m.fin:5.1f}배 ~23 {m.a:4.1f} 24~ {m.h:4.2f} 낙폭 {m.dd:.0f}/{m.ddl:.0f}% 1년손실 {m.l1:.0f}% 중간1년 {m.med:+.0f}% 2018 {m.y18:+.0f}% | "
              f"이김 {(g.fin > b.fin).mean()*100:.0f}/{(g.a > b.a).mean()*100:.0f}/{(g.h > b.h).mean()*100:.0f}", flush=True)
