"""
ml/yearly_compare.py — 연도별 비교: 차단기 20/25% · 추세 보유 · 노는 돈 이자 · 매달 입금 (2026-12-26, 사용자 요청)
모두 ml/live_faithful.py (실거래와 같은 규칙, 평가손익 포함). 실제 역사 한 번을 그대로 돌린 값이다.
이자는 연 3% 가정, 증거금으로 안 쓰는 돈 전부에 매일 붙는 '상한선'이다. 추세 보유 = BTC·ETH 40일선 20%씩(ml/paper_trend.py).
결과 (2017-08~2026-12-24):
  차단기20 최종 23.8배·거래 1,720건·7번 작동(210일 쉼) / 차단기25 39.7배·1,797건·2번(60일). 차이 나는 해: 2020 +8→+14, 2022 +14→+56, 2024 +82→+106.
  신호 10% 뺀 20개 세계 연도별 중간값(17~26):
    차단기25     6 1 34 14 118 56 12 97 48 73 (29.7배) | +이자 7 4 38 17 124 60 16 102 52 77 (38.0배)
    +추세 45 -6 39 94 154 39 34 126 64 69 (93.6배)     | 둘 다 46 -4 42 98 159 42 37 131 68 72 (115배)
  주의: 추세를 넣으면 2022-05 차단기 25%가 걸리느냐 마느냐의 경계라 실제 역사 한 번(0% 또는 +40%)은 믿기 어렵다. 추세를 넣으면 차단기 작동이 2→5번(중간).
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
from multiprocessing import Pool
import ml.live_faithful as F, ml.idle_time as I

RATE = .03
V = {"차단기20": dict(cb=.20), "차단기25": dict(cb=.25), "+이자": dict(cb=.25, rate=RATE), "+추세": dict(cb=.25, w=dict(idle=.2)),
     "+추세+이자": dict(cb=.25, rate=RATE, w=dict(idle=.2))}
Y = range(2018, 2027)


def init():
    global X, T, TT
    X = F.prepare(); T = F.longs(X, True) + F.shorts(X) + F.divs(X); TT = T + I.trend(X, I.BIG, 40)


def job(a):
    kind, n, y = a; H = []; kw = dict(V[n]); tr = TT if "추세" in n else T
    if kind == "full":
        ec, el, g = F.run(X, tr, dloss=.05, halts=H, **kw); q = ec.resample("YE").last(); r = (q / q.shift(1).fillna(1) - 1) * 100
        dd = {k: (1 - v / ec.cummax()[v.index]).max() * 100 for k, v in ec.groupby(ec.index.year)}
        off = np.zeros(len(ec), bool)
        for b in H: off[b:b + 180] = True
        off = pd.Series(off, ec.index).groupby(ec.index.year).sum() / 6
        G = pd.DataFrame(g); G["y"] = X["idx"][G.t].year; G["ret"] = G.pl / G["eq"] * 100
        return dict(n=n, ret={k.year: v for k, v in r.items()}, dd=dd, off=off.to_dict(), halts=[str(X["idx"][b])[:10] for b in H], fin=ec.iloc[-1],
                    cnt=G.groupby("y").size().to_dict(), win=G.groupby("y").ret.apply(lambda v: (v > 0).mean() * 100).to_dict(), kinds=G.groupby(["y", "kind"]).size().unstack(fill_value=0).to_dict("index"),
                    pl=G.groupby(["y", "kind"]).ret.sum().unstack(fill_value=0).round(1).to_dict("index"))
    st = f"{y}-01-01"; end = f"{y+1}-01-01" if kind == "one" else None
    ec, el, _ = F.run(X, tr, dloss=.05, dep=.2, start=st, end=end, **kw); m = (ec.index[-1].year - y) * 12 + ec.index[-1].month - 1
    return dict(kind=kind, n=n, y=y, put=150 + 30 * m, val=ec.iloc[-1] * 150, dd=(1 - ec / ec.cummax()).max() * 100)


if __name__ == "__main__":
    with Pool(4, init) as p:
        A = p.map(job, [("full", n, 0) for n in V], chunksize=1); B = pd.DataFrame(p.map(job, [(k, n, y) for k in ("one", "now") for n in V for y in Y], chunksize=4))
    A = {a["n"]: a for a in A}; pd.set_option("display.width", 220)
    print("연도별 수익률 %"); print(pd.DataFrame({n: a["ret"] for n, a in A.items()}).round(0).astype(int).T.to_string()); print("최종", {n: round(a["fin"], 1) for n, a in A.items()})
    print("그 해 최대낙폭 %"); print(pd.DataFrame({n: a["dd"] for n, a in A.items()}).round(0).astype(int).T.to_string())
    for n in ("차단기20", "차단기25"):
        a = A[n]; print(n, "작동", a["halts"], "쉰 날", {k: round(v) for k, v in a["off"].items() if v}); print(" 거래", a["cnt"], "합", sum(a["cnt"].values())); print(" 승률", {k: round(v) for k, v in a["win"].items()}); print(" 종류", a["kinds"])
    print("+추세 종류별 지갑 기여 합%", {k: v.get("idle") for k, v in A["+추세"]["pl"].items()}, "건수", {k: v.get("idle") for k, v in A["+추세"]["kinds"].items()})
    for k, lab in (("one", "그 해 1월 1일 150만 + 매달 30만 → 연말(만원)"), ("now", "그 해 1월 1일 시작 → 2026-12-24(만원)")):
        b = B[B.kind == k]; z = b.pivot(index="n", columns="y", values="val").reindex(list(V)).round(0).astype(int); print(lab, "넣은 돈", b.groupby("y").put.first().to_dict()); print(z.to_string())
    print("입금 시작별 최대낙폭(now)"); print(B[B.kind == "now"].pivot(index="n", columns="y", values="dd").reindex(list(V)).round(0).astype(int).to_string())
