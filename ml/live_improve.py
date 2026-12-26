"""
ml/live_improve.py — 신호는 그대로 두고 위험·비용·배율 구조만 바꿔 보기 (2026-12-25, 사용자 질문 "더 개선할 방안은 없나")
옛 시뮬레이터(평가손실 제외)로 기각했던 것 중 구조적인 것만 ml/live_faithful.py 로 다시 본다. 방법은 live_levers.py 와 같다.
실행: PYTHONHASHSEED=0 python ml/live_improve.py
결과 (20개 세계 중간값: 최종 · 2024~ · 낙폭 종가/장중 · 1년손실; 지금 19.7배 · 4.70 · 35/40% · 9%):
  채택할 것 없음. 평상시 4배→3배(산 금액 같게, 증거금 2%) 20.8배 · 4.65 · 같음 · 7% → 보류(2024~ 조금 나쁨, 강제청산은 줄어듦).
  3배(증거금 1.5%) 16.3 · 총노출 80/120/160% 9.5/14.7/17.6 · 하루손실 3/8% 17.8/18.8 · 깊은 코인 먼저 19.6 → 기각.
  총노출을 줄여도 낙폭은 거의 그대로(33~35%)이고 수익만 준다.
  비용 0.40→0.30/0.20% 이면 21.0/22.4배, 0.60% 이면 17.4배 → 실제 체결 비용 확인이 중요.
  평균 증거금 사용 12%, 포지션이 하나도 없는 시간 52%.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
from multiprocessing import Pool
import ml.live_faithful as F

NS = 20
V = {"지금": ("4", {}, .40), "평상시 3배(증거금 1.5%)": ("3", {}, .40), "평상시 3배(산 금액 같게 2%)": ("3n", {}, .40), "평상시 2배(산 금액 같게 3%)": ("2n", {}, .40),
     **{f"총노출 {int(g*400)}%": ("4", dict(max_gross=g), .40) for g in (.2, .3, .4)},
     "깊이 빠진 코인 먼저": ("4", dict(deep=True), .40), "하루손실 3%": ("4", dict(dloss=.03), .40), "하루손실 8%": ("4", dict(dloss=.08), .40),
     "비용 0.40→0.30%": ("4", {}, .30), "비용 0.40→0.20%": ("4", {}, .20), "비용 0.60%라면": ("4", {}, .60),
     "총노출 160%+차단기30%": ("4", dict(max_gross=.4, cb=.3), .40), "산금액 같은 3배+차단기30%": ("3n", dict(cb=.3), .40)}


def init():
    global X, TT
    X = F.prepare(); o = F.shorts(X) + F.divs(X); TT = {}
    for k, hi, mw in (("4", 4., 1), ("3", 3., 1), ("3n", 3., 4 / 3), ("2n", 2., 2)):
        F.HI = hi; L = F.longs(X, True); F.HI = 4.0
        base = {(t["j"], t["t"]) for t in (TT["4"] if TT else L) if t["lev"] == 4}      # 원래 4배였던 롱만 증거금을 늘린다
        TT[k] = [dict(t, mw=mw) if (t["j"], t["t"]) in base else t for t in L] + ([] if False else o)


def job(a):
    n, sd = a; k, kw, fee = V[n]; F.ROUND_TRIP = fee
    T = [t for t in TT[k] if not sd or hash((t["kind"], t["j"], t["t"] // 60, sd)) % 1000 >= 100]
    ec, el, g = F.run(X, T, **dict(dict(dloss=.05, cb=.20), **kw)); s = F.stats(ec, el); q = ec[:"2023-12-31"].iloc[-1]
    use = np.zeros(len(ec))
    if sd == 0:
        for t in g: use[t["t"]:t["xb"]] += t["n"] / t["lev"] / t["eq"]
    return dict(n=n, sd=sd, fin=s["fin"], a=q, h=ec.iloc[-1] / q, dd=s["dd"], ddl=s["ddl"], l1=s["l1"], med=s["med"], use=use.mean(), idle=(use == 0).mean())


if __name__ == "__main__":
    with Pool(os.cpu_count(), init) as p:
        R = pd.DataFrame(p.map(job, [(n, s) for n in V for s in range(NS + 1)], chunksize=3))
    E = R[R.sd > 0]; b = E[E.n == "지금"].set_index("sd")
    for n in V:
        g = E[E.n == n].set_index("sd"); m = g.drop(columns="n").median(); f = R[(R.n == n) & (R.sd == 0)].fin.iloc[0]
        print(f"{n:<24}전체신호 {f:5.1f} | 중간 {m.fin:5.1f}배 ~23 {m.a:4.1f} 24~ {m.h:4.2f} 낙폭 {m.dd:.0f}/{m.ddl:.0f}% 1년손실 {m.l1:.0f}% 중간1년 {m.med:+.0f}% | "
              f"이김 {(g.fin > b.fin).mean()*100:.0f}/{(g.a > b.a).mean()*100:.0f}/{(g.h > b.h).mean()*100:.0f}", flush=True)
    z = R[(R.n == "지금") & (R.sd == 0)].iloc[0]; print(f"평균 증거금 사용 {z.use*100:.0f}% · 포지션이 하나도 없는 시간 {z.idle*100:.0f}%")
