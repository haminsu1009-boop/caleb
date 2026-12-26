"""
ml/monthly_deposit.py — 1,277 USDT 로 시작해 매달 30만원씩 넣으면 (2026-12-25, 사용자 질문)
실거래와 같은 시뮬레이터(ml/live_faithful.py). 과거 매달 1일에 시작한 경우를 모두 돌려 1·3·5년 뒤 잔고를 본다.
결과(환율 1,352원, 시작 173만원; 나쁨10%/중간/좋음10%, 만원):
  1년(넣은 돈 503) 차단기30% 516/656/884 · 20% 516/656/905 | 3년(1,223) 30% 2,265/3,009/3,411 · 20% 2,235/2,601/3,346
  5년(1,943) 30% 6,676/7,524/10,747 · 20% 5,092/6,215/8,178. 3년 시작 72번 중 30%가 나음 28%·나쁨 51%(1% 넘게) — 우위가 일정하지 않다.
  겹치는 구간이라 독립 표본은 5년짜리 2개 남짓. 과거에 맞춘 규칙이라 미래 기대치로 쓰면 안 된다.
"""
import os, sys, glob, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
from multiprocessing import Pool
import ml.live_faithful as F

START, KRW = 1277.16, 300_000


def fx():
    f = [x for x in glob.glob("data/upbit/*BTC*") if "1d" in x or "day" in x]
    u = pd.read_csv(f[0]); tc = [c for c in u.columns if "time" in c.lower() or "date" in c.lower() or c == "dt"][0]
    u[tc] = pd.to_datetime(u[tc]).dt.tz_localize(None).dt.normalize(); b = pd.read_csv("data/BTCUSDT_1d_all.csv.gz"); b["d"] = pd.to_datetime(b.iloc[:, 0], format="mixed").dt.normalize()
    r = (u.set_index(tc)["close"] / b.set_index("d")["close"]).dropna(); return float(r.tail(5).mean()), r.index[-1]


def init():
    global X, T
    X = F.prepare(); T = F.longs(X, True) + F.shorts(X) + F.divs(X)


def job(a):
    st, cb, dep = a; end = min(st + pd.DateOffset(years=5), X["idx"][-1])
    ec, el, _ = F.run(X, T, dloss=.05, cb=cb, dep=dep, start=st, end=end); o = []
    for y in (1, 3, 5):
        e = st + pd.DateOffset(years=y)
        if e <= X["idx"][-1]:
            n = y * 12 - 1; c = ec[:e - pd.Timedelta(hours=4)]; w = el[:c.index[-1]]
            o.append(dict(st=st, cb=cb, y=y, val=c.iloc[-1] * START, put=(1 + n * dep) * START, dd=(1 - w / c.cummax()).max() * 100, low=(c / np.array([1 + dep * ((t.year - st.year) * 12 + t.month - st.month) for t in c.index])).min()))
    return o


if __name__ == "__main__":
    r, d = fx(); dep = KRW / r / START; print(f"환율(업비트 BTC 역산, {d.date()}) {r:,.0f}원/USDT → 30만원 = {KRW/r:.0f} USDT, 시작 잔고 = {START*r/1e4:.0f}만원")
    S = pd.date_range("2018-01-01", "2025-12-01", freq="MS")
    with Pool(4, init) as p: R = pd.DataFrame(sum(p.map(job, [(s, c, dep) for s in S for c in (.2, .3)], chunksize=4), []))
    R["gain"] = (R.val / R.put - 1) * 100; k = r / 1e4
    for y in (1, 3, 5):
        for c in (.2, .3):
            g = R[(R.y == y) & (R.cb == c)]; q = g.val.quantile([.1, .5, .9]) * k; n = y * 12 - 1; m = 1.03 ** (1 / 12)
            sav = (START * m ** (12 * y) + sum(dep * START * m ** (12 * y - i) for i in range(1, n + 1))) * k
            print(f"{y}년 차단기{c*100:.0f}% 시작{len(g)}번 | 넣은 돈 {g.put.iloc[0]*k:,.0f}만 | 잔고 나쁨10% {q[.1]:,.0f} 중간 {q[.5]:,.0f} 좋음10% {q[.9]:,.0f}만 최악 {g.val.min()*k:,.0f} | "
                  f"수익률 {g.gain.quantile(.1):+.0f}/{g.gain.median():+.0f}/{g.gain.quantile(.9):+.0f}% 최악{g.gain.min():+.0f}% | 원금손실 {(g.gain<0).mean()*100:.0f}% | 중간 장중낙폭 {g.dd.median():.0f}% | 연3% 저축 {sav:,.0f}만")
    a = R[(R.y == 1) & (R.cb == .3)].assign(y0=lambda x: x.st.dt.year); print("1년 뒤 수익률, 시작 연도별 중간:", a.groupby("y0").gain.median().round(0).to_dict())
    w = R[R.y == 3].pivot(index="st", columns="cb", values="val"); print("3년: 30%가 나음", (w[.3] > w[.2] * 1.01).mean().round(2), "나쁨", (w[.3] < w[.2] * .99).mean().round(2))
