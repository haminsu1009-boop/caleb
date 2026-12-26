"""
ml/regime_leverage.py — 횡보·약상승장에서 새 롱 배율을 4배→2배로 (2026-12-01, strategy_review 후속)
근거(ml/strategy_review.py): 롱 진입 때 BTC 60일이 -5~+5%(횡보)·+5~+20%(약상승)인 구간이 가장 약하다
(가격 평균 +2.5%·+1.9%, 4배 강제청산 9.9%·11.7%; 폭락·강세장은 1.3%·3.0%). 아젠다에 '횡보장 롱 본전 문제'로 남아 있던 후보.
변형: 그 구간에서 들어가는 롱만 2배(증거금 1.5% 그대로 → 명목 절반), 나머지는 지금과 같다. 구간 경계는 미리 정해 둔 값.
판정: 2017~ · 2024~ · 곡선낙폭 · 1년손실 모두 기준선 이상.
결과 (기준 34.0배·곡선 24.9%·1년손실 8.5%(2019~ 0.6%)·2024~ 5.69배·공식낙폭 20.5%):
  횡보(-5~+5) 2배      36.5배 · 22.4% · 3.5% · 5.72배 → 통과(공식낙폭은 22.4%로 +1.9%p)
  약상승(+5~+20) 2배   36.4배 · 23% · 2% · 5.65배 (2024~ -0.04)
  -5~+20 2배           39.2배 · 22% · 2% · 5.68배 (2024~ -0.01)
  3배 변형들은 효과 작고 낙폭 그대로. 약세까지 넓히면(-15~+20) 2024~ 5.47 악화.
  경계 민감도(2배): -3~3 38.5배/22.4%/3.5%/6.02 · -7~7 37.9/22.4/8.5/5.80 · -10~10 39.9/21.9/7.0/5.77 ·
                   -5~10 41.0/21.9/3.5/5.71(공식 20.6%) · -3~10 43.1/21.8/3.5/5.97 · -5~15 40.3/21.9/2.5/5.72
  → 경계를 어떻게 잡아도 2017~·곡선낙폭·2024~가 모두 좋아지고 1년손실은 같거나 좋아진다(평탄한 개선 = 우연 가능성 낮음).
결론: 채택 권고(사용자 확인 필요). 후보 = BTC 60일 -5~+10%에서 새 롱 2배(41.0배·곡선 21.9%·1년손실 3.5%·2024~ 5.71배,
      공식낙폭 20.5→20.6%로 사실상 같음). 시험 변형 15개라 숫자는 다소 부풀려졌을 수 있지만 방향은 일관됨.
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
    L, Sh, Dv = build()
    lv = {"long": 4.0, "longb": 2.0, "longm": 2.0, "longm3": 3.0, "short": 1.0, "div": 1.0}
    pt = {"long": .015, "longb": .015, "longm": .015, "longm3": .015, "short": .40, "div": .40}

    def win(c):
        v = c.values
        return np.array([v[i + 365] / v[i] for i in range(0, len(c) - 365, 15)])

    def run(lab, Lx):
        tr = Lx + Sh + Dv
        fin, mdd, got, c = MW.taken(tr, pt, lv)
        a = MW.taken([t for t in tr if t["dt"] < TE], pt, lv)[0]
        h = MW.taken([t for t in tr if t["dt"] >= TE], pt, lv)[0]
        r = dict(fin=fin, cdd=float((1 - c / c.cummax()).max() * 100), l1=(win(c) < 1).mean() * 100, a=a, h=h)
        y = c.resample("YE").last(); yr = ((y / y.shift(1).fillna(1) - 1) * 100).round(0).astype(int)
        print(f"{lab:<26}{fin:>6.1f}배 곡선{r['cdd']:>4.0f}% 1년손실{r['l1']:>3.0f}% ~2023 {a:>5.1f}배 2024~ {h:>5.2f}배 | "
              f"{dict(zip(yr.index.year, yr.values))}", flush=True)
        return r

    def remap(lo, hi, kind):
        return [dict(t, kind=kind) if (t["kind"] == "long" and lo < t["r60"] <= hi) else t for t in L]

    base = run("지금", L)
    R = {}
    for lo, hi, nm in ((-5, 5, "횡보"), (5, 20, "약상승"), (-5, 20, "횡보+약상승"), (-15, 20, "약세~약상승")):
        R[f"{nm} 2배"] = run(f"{nm}({lo}~{hi}) 2배", remap(lo, hi, "longm"))
        R[f"{nm} 3배"] = run(f"{nm}({lo}~{hi}) 3배", remap(lo, hi, "longm3"))
    print()
    for k, r in R.items():
        bad = [f"{nm} {base[key]:.1f}→{r[key]:.1f}" for key, nm, sg in
               (("fin", "2017~", 1), ("h", "2024~", 1), ("cdd", "곡선낙폭", -1), ("l1", "1년손실", -1))
               if (r[key] - base[key]) * sg < -1e-9]
        print(f"  {k}: {'통과' if not bad else '나빠짐 ' + ', '.join(bad)}")


if __name__ == "__main__":
    main()
