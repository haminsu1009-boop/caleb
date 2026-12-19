"""
ml/stock_demand_test.py — "수요가 몰리는 곳이 오른다"를 미국 주식 일봉(S&P100 계열 + 섹터 ETF)으로 검증 (2026-12-06, 사용자 질문)
가설: 최근 가격이 강하게 오르고(모멘텀) 거래량이 평소보다 몰린(수요 쏠림) 종목이 다음 달에도 많이 오른다.
방법: 매달 말 기준 신호 순위로 상위 20%를 골라 다음 달 수익을 비교. 학습 ~2015 / 검증 2016~ 로 나눠 본다.
  A 12-1개월 모멘텀 / B 3개월 모멘텀 / C 거래량 쏠림(20일 평균 ÷ 120일 평균) / D 모멘텀(3개월)+거래량 쏠림 합산 / E 무작위(기준)
한계: 현재 대형주만 있다(생존 편향 → 모든 결과가 실제보다 좋게 나옴), 수수료·세금 제외, 일부 ETF 포함 여부는 아래에서 걸러 낸다.
결과(100종목, 월말 상위20% 선택, 다음 달 수익):
  학습~2015: 12-1모멘텀 +0.37%p/월(무작위 -0.06), 거래량쏠림 +0.28, 3개월모멘텀 -0.01, 합산 -0.04
  검증2016~: 12-1모멘텀 +0.21, 3개월모멘텀 +0.25, 거래량쏠림 +0.01, 합산 +0.16, 무작위 -0.13
  '많이 오른 20%'에 든 비율 20~24%(무작위 20%) → 어느 종목이 크게 오를지는 못 맞힘. 약한 모멘텀 편향만 있고 생존편향으로 부풀려짐.
  거래량 쏠림은 검증기간 효과 0. 결론: 종목 맞히기 불가, 약한 우대 정렬만 가능(재무제표 데이터는 레포에 없음).
"""
import glob, os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
import numpy as np, pandas as pd

ETF = {"SPY", "QQQ", "DIA", "IWM", "VTI", "VOO", "XLF", "XLK", "XLE", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB", "XLRE", "XLC", "GLD", "TLT", "IEF", "SLV", "USO", "EEM", "EFA", "HYG", "LQD"}
C, V = {}, {}
for f in sorted(glob.glob("data/stocks/*_1d.csv.gz")):
    t = os.path.basename(f).split("_")[0]
    if t in ETF:
        continue
    d = pd.read_csv(f, parse_dates=["datetime"]).set_index("datetime")
    C[t], V[t] = d["close"], d["volume"]
C, V = pd.DataFrame(C).sort_index(), pd.DataFrame(V).sort_index()
print(f"종목 {C.shape[1]}개, {C.index[0].date()} ~ {C.index[-1].date()}")

me = C.resample("ME").last().index            # 매달 마지막 거래일들
me = [C.index[C.index.searchsorted(d, side="right") - 1] for d in me]
mom12 = C.shift(21) / C.shift(252) - 1          # 12-1개월
mom3 = C / C.shift(63) - 1
vsurge = V.rolling(20).mean() / V.rolling(120).mean()
rows = []
rng = np.random.default_rng(0)
for a, b in zip(me[:-1], me[1:]):
    fwd = C.loc[b] / C.loc[a] - 1
    feats = {"A 12-1개월 모멘텀": mom12.loc[a], "B 3개월 모멘텀": mom3.loc[a], "C 거래량 쏠림": vsurge.loc[a],
             "D 3개월 모멘텀+거래량": mom3.loc[a].rank(pct=True) + vsurge.loc[a].rank(pct=True)}
    ok = fwd.dropna().index
    for name, s in list(feats.items()) + [("E 무작위", pd.Series(rng.random(len(C.columns)), index=C.columns))]:
        s = s.reindex(ok).dropna()
        if len(s) < 30:
            continue
        k = max(5, int(len(s) * 0.2))
        pick = s.nlargest(k).index
        f = fwd.reindex(s.index)
        top20 = f.nlargest(k).index                      # 그 달 실제로 가장 많이 오른 20%
        rows.append(dict(date=b, name=name, excess=f[pick].mean() - f.mean(), hit=(f[pick] > f.median()).mean(),
                         big=len(set(pick) & set(top20)) / k, pick_ret=f[pick].mean(), uni=f.mean()))
R = pd.DataFrame(rows)
for lab, m in (("학습 ~2015", R.date < "2016-01-01"), ("검증 2016~", R.date >= "2016-01-01")):
    print(f"\n[{lab}] 매달 상위 20% 선택 — 다음 달 기준")
    print(f"{'신호':<22}{'평균 초과수익/월':>16}{'중앙값 이상 오른 비율':>22}{'많이 오른 20%에 든 비율':>24}{'월 초과수익 > 0 인 달':>22}")
    for n, g in R[m].groupby("name"):
        print(f"{n:<22}{g.excess.mean()*100:>+14.2f}%p{g.hit.mean()*100:>20.0f}%{g.big.mean()*100:>22.0f}%{(g.excess > 0).mean()*100:>20.0f}%")
print("\n(무작위 기준: 중앙값 이상 오른 비율 50%, 많이 오른 20%에 든 비율 20% 근처가 '아무 능력 없음')")
