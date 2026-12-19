"""
ml/weak_bear_leverage.py — 2018년 흑자 전환 시도: 완만한 하락장(BTC 60일 -15~-5%) 새 롱 배율 낮추기/끄기 (2026-12-10, 사용자 요청)
근거: 2018년 롱 115건 분해(12/09) — BTC 60일 -15~-5% 진입 26건 평균 -4.7%, -5~+5% 21건 -3.8%, 폭락(≤-15%) 50건 +8.5%.
기준선 = 지금 실거래(횡보·약상승 -5~+10% 2배 포함). 바꾸는 건 '-15~-5% 구간 4배 롱'만.
판정: 2017~ · 2024~ · 곡선낙폭 · 1년손실 모두 기준선 이상이어야 채택. 2018 연간 수익도 같이 본다.
결과 (2026-12-10) — 기각. 기준선 47.2배·곡선 22%·1년손실 3.5%·2024~ 6.59배·2018 -10%.
  -15~-5 2배/1배/끔: 2018 -7/-6/-4% (흑자 전환 없음), 2017~ 44.2/42.7/45.3배, 2024~ 6.37/6.21/6.20 → 악화
  -10~-5 2배/1배/끔: 2018 -11/-10/-9%, 1년손실 3.5→5~7% → 악화
  -15~-10 2배/1배/끔: 2018 -7/-6/-5%, 2024~ 6.09~6.31 → 악화
  9개 변형 모두 2018을 흑자로 만들지 못하고 2024~ 또는 1년손실이 나빠짐.
  부수 발견: 백테스트 2018에는 주봉 숏이 0건 — 데이터가 2017-08 시작이라 60주선이 2018년 말에야 생김(첫 숏 2019-08).
  2022 하락장(+38%)은 숏 7건이 받쳐 줬다. 즉 2018 손실의 상당 부분은 '숏 헤지가 없는 데이터 공백' 때문이라 규칙으로 고칠 대상이 아니다.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
import ml.module_winrate as MW
from ml.bear_leverage import TE
from ml.strategy_review import build


def main():
    L0, Sh, Dv = build()
    lv = {"long": 4.0, "longb": 2.0, "longm": 2.0, "longw3": 3.0, "longw2": 2.0, "longw1": 1.0, "short": 1.0, "div": 1.0}
    pt = {k: .015 for k in lv}; pt.update(short=.40, div=.40)
    rem = lambda X, lo, hi, k: [dict(t, kind=k) if (t["kind"] == "long" and lo < t["r60"] <= hi) else t for t in X]
    L = rem(L0, -5, 10, "longm")                      # 지금 실거래 기준선

    def win(c):
        v = c.values
        return np.array([v[i + 365] / v[i] for i in range(0, len(c) - 365, 15)])

    def run(lab, Lx):
        tr = Lx + Sh + Dv
        fin, mdd, got, c = MW.taken(tr, pt, lv)
        a = MW.taken([t for t in tr if t["dt"] < TE], pt, lv)[0]
        h = MW.taken([t for t in tr if t["dt"] >= TE], pt, lv)[0]
        y = c.resample("YE").last(); yr = ((y / y.shift(1).fillna(1) - 1) * 100).round(0).astype(int)
        yd = dict(zip(yr.index.year, yr.values))
        r = dict(fin=fin, cdd=float((1 - c / c.cummax()).max() * 100), mdd=mdd * 100 if mdd < 1 else mdd,
                 l1=(win(c) < 1).mean() * 100, a=a, h=h, y18=yd.get(2018, 0))
        print(f"{lab:<24}{fin:>6.1f}배 곡선{r['cdd']:>4.0f}% 1년손실{r['l1']:>3.0f}% ~2023 {a:>5.1f}배 2024~ {h:>5.2f}배 "
              f"2018 {r['y18']:+d}% | " + " ".join(f"{k%100}:{v:+d}" for k, v in yd.items()), flush=True)
        return r

    base = run("지금(기준선)", L)
    R = {}
    for lo, hi in ((-15, -5), (-10, -5), (-15, -10)):
        for k, nm in (("longw2", "2배"), ("longw1", "1배"), (None, "끔")):
            Lx = [t for t in L if not (t["kind"] == "long" and lo < t["r60"] <= hi)] if k is None else rem(L, lo, hi, k)
            R[f"{lo}~{hi} {nm}"] = run(f"{lo}~{hi} {nm}", Lx)
    print()
    for k, r in R.items():
        bad = [f"{nm} {base[key]:.1f}→{r[key]:.1f}" for key, nm, sg in
               (("fin", "2017~", 1), ("h", "2024~", 1), ("cdd", "곡선낙폭", -1), ("l1", "1년손실", -1))
               if (r[key] - base[key]) * sg < -1e-9]
        print(f"  {k}: 2018 {base['y18']:+d}→{r['y18']:+d}% · {'통과' if not bad else '나빠짐 ' + ', '.join(bad)}")


if __name__ == "__main__":
    main()
