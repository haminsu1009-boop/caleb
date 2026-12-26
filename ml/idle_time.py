"""
ml/idle_time.py — ① 2차 매수 '닿는 즉시'(실거래) vs '마감 확인'(백테스트) ② 노는 시간에 돌릴 추세 보유 (2026-12-26, 사용자 요청)
② 규칙: 전날 일봉 종가가 N일선 위 & 60일 수익률 > 0 이면 다음날 시가에 1배로 사고, N일선 아래로 마감하면 다음날 시가에 판다.
   펀딩 하루 0.03%를 뺀다. 새 자리는 다른 모듈을 먼저 채운 뒤에만 잡는다. 방법은 live_levers.py 와 같고 차단기 25%.
실행: PYTHONHASHSEED=0 python ml/idle_time.py
결과 (중간값: 최종 · 2024~ · 낙폭 종가/장중 · 1년손실; 지금 29.7배 · 5.09 · 36/40% · 8%):
  ① 2차 닿는 즉시(실거래) 27.1배 · 5.17 · 36/41% · 10% → 차이 작음, 실거래 유지.
  ② BTC·ETH 20%씩: 20일선 57.7·6.10·39/41·8 | 30일 78.0·6.14·37/41·6 | 40일 93.6·6.21·39/41·7 | 50일 101.3·6.33·37/40·8 |
     60~100일은 66~86배지만 낙폭 42~46%. 40일선 15%씩 73.3·6.35·36/39·9. 전 종목 5%씩은 2024~ 1.7~2.0 → 기각.
     연도: 2018 +1→-6~-8%, 2022 +56→+17~44%로 나빠지고 2019~21·2023~24가 좋아진다.
     버팀(ml/idle_time_check.py): 비용 2배 62~77배, 하루 늦게 83~100배, 그냥 계속 보유는 23.7배·낙폭 55%,
     무작위 시점 60개가 이긴 비율 2~5%(전체·~2023·2024~ 각각).
  결론: 보류(가장 유망) — 낙폭 1~3%p·하락장 해가 나빠져 '모두 개선' 기준은 못 넘음. 코인 선택(BTC·ETH)은 사후 지식. 모의 기록 후 판단.
  노는 시간은 BTC 60일 -5% 위에서 53~60%, 폭락장에서 35%.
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
V = {"지금(백테스트 방식)": ("now", None, {}), "2차 닿는 즉시(실거래)": ("touch", None, {})}
for n in (20, 30, 40, 50, 60, 70, 80, 100): V[f"+BTC·ETH {n}일선 20%씩"] = ("now", ("big", n), dict(w=dict(idle=.2)))
for w in (.1, .3): V[f"+BTC·ETH 50일선 {w*100:.0f}%씩"] = ("now", ("big", 50), dict(w=dict(idle=w)))
V["+BTC만 50일선 20%"] = ("now", ("btc", 50), dict(w=dict(idle=.2)))
V["+ETH만 50일선 20%"] = ("now", ("eth", 50), dict(w=dict(idle=.2)))
V["실거래 방식+BTC·ETH 50일선 20%씩"] = ("touch", ("big", 50), dict(w=dict(idle=.2)))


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


def init():
    global X, TT, ID
    X = F.prepare(); o = F.shorts(X) + F.divs(X); TT = {"now": F.longs(X, True) + o}
    F.TOUCH = True; TT["touch"] = F.longs(X, True) + o; F.TOUCH = False
    ID = {(g, n): trend(X, GR[g], n) for g, n in {v[1] for v in V.values() if v[1]}}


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
    idle_map()
    with Pool(os.cpu_count(), init) as p: R = pd.DataFrame(p.map(job, [(n, s) for n in V for s in range(NS + 1)], chunksize=3))
    E = R[R.sd > 0]; b = E[E.n == "지금(백테스트 방식)"].set_index("sd")
    for n in V:
        g = E[E.n == n].set_index("sd"); m = g.drop(columns=["n", "yr"]).median(); f = R[(R.n == n) & (R.sd == 0)].fin.iloc[0]
        print(f"{n:<26}전체신호 {f:5.1f} | 중간 {m.fin:5.1f}배 ~23 {m.a:4.1f} 24~ {m.h:4.2f} 낙폭 {m.dd:.0f}/{m.ddl:.0f}% 1년손실 {m.l1:.0f}% 중간1년 {m.med:+.0f}% | 이김 {(g.fin > b.fin).mean()*100:.0f}/{(g.a > b.a).mean()*100:.0f}/{(g.h > b.h).mean()*100:.0f} | " + " ".join(f"{y%100}:{np.median([q[y] for q in g.yr]):+.0f}" for y in range(2018, 2027)), flush=True)
