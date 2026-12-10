"""
ml/short_ma_length.py — 주봉 숏 기준 이동평균 길이 60주 → 20~50주 (2026-12-11, 사용자 요청 "2018 흑자 어떻게든 찾아줘")
근거: weak_bear_leverage.py 부수 발견 — 데이터가 2017-08 시작이라 60주선은 2018년 말에야 생겨 2018년 숏이 0건.
2022 하락장(+38%)은 숏이 받쳤다. 더 짧은 주선이면 2018에도 숏이 나온다. 단 모든 해에 같은 규칙을 쓰므로
다른 해에서 숏이 잘못 나와 손해 볼 수 있다 → 지갑 전체로 판정.
변형: MA ∈ {20,30,40,50,60(지금)}주 × 연속 음봉 4(지금)·3. 손절 +40%·트레일 25/12·4주 보유 그대로.
판정: 2017~ · 2024~ · 곡선낙폭 · 1년손실 모두 기준선 이상. 학습(~2023)·검증(2024~) 따로 봄.
결과 (2026-12-11) — 기각. 기준 47.2배·곡선 22%·1년손실 3.5%·2024~ 6.59배·2018 -10%(숏 27건 승률 85%).
  짧은 주선도 2018 숏은 0~2건뿐(2018엔 데이터 있는 코인 자체가 적음). 9개 변형 전부 악화:
  20주 15.7/6.4배, 30주 24.6/24.8배, 40주·4연속 43.5배(2024~ 5.76), 50주 26.8/5.4배, 60주·3연속 24.4배(2018 +7%이지만 2024~ 3.46·곡선 30%).
  주선이 짧을수록 숏이 잦아지고 승률이 85→62~79%로 떨어진다. 60주·4연속이 가장 좋다(지금 그대로).
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
import ml.module_winrate as MW, ml.short_setups as SS
from ml.bear_leverage import TE, T0
from ml.strategy_review import build
from bot.oversold import strategy as S, modules as MOD


def make_short(W, ma, streak, hold=4, stop=MOD.SHORT_STOP, trail=(MOD.SHORT_TRAIL_ARM, MOD.SHORT_TRAIL_BACK)):
    out = []
    for s, d in W.items():
        o, c, h, l, dt = (d[k].values for k in ("open", "close", "high", "low", "dt"))
        n = len(c); lock = -10**9
        for i in SS.setup_A(d, ma, streak):
            if i <= lock or i + 1 + hold >= n:
                continue
            e = o[i + 1]; sl = e * (1 + stop / 100); lowest = e
            ex_bar, ex_px, why = i + hold, c[i + hold], "time"
            for b in range(i + 1, i + 1 + hold):
                if h[b] >= sl:
                    ex_bar, ex_px, why = b, max(sl, o[b]), "stop"; break
                if lowest <= e * (1 - trail[0] / 100) and h[b] >= lowest * (1 + trail[1] / 100):
                    ex_bar, ex_px, why = b, max(lowest * (1 + trail[1] / 100), o[b]), "trail"; break
                lowest = min(lowest, l[b])
            out.append({"kind": "short", "sym": s, "dt": pd.Timestamp(dt[i + 1]), "exit": pd.Timestamp(dt[ex_bar]),
                        "entry": e, "exit_px": ex_px, "mae": (1 - h[i + 1:ex_bar + 1].max() / e) * 100, "deployed": 1.0,
                        "bars_h": (ex_bar - i) * 24 * 7, "long": False, "why": why, "wk": ex_bar - i})
            lock = ex_bar
    return [t for t in out if t["dt"] >= T0]


def main():
    L0, Sh0, Dv = build()
    L = [dict(t, kind="longm") if (t["kind"] == "long" and -5 < t["r60"] <= 10) else t for t in L0]
    Dd = {s: SS.load_daily(s) for s in S.SYMBOLS}
    W = {s: SS.to_weekly(d) for s, d in Dd.items() if d is not None and len(d) >= 400}
    lv = {"long": 4.0, "longb": 2.0, "longm": 2.0, "short": 1.0, "div": 1.0}
    pt = {"long": .015, "longb": .015, "longm": .015, "short": .40, "div": .40}

    def win(c):
        v = c.values
        return np.array([v[i + 365] / v[i] for i in range(0, len(c) - 365, 15)])

    def run(lab, Sh):
        tr = L + Sh + Dv
        fin, mdd, got, c = MW.taken(tr, pt, lv)
        a = MW.taken([t for t in tr if t["dt"] < TE], pt, lv)[0]
        h = MW.taken([t for t in tr if t["dt"] >= TE], pt, lv)[0]
        y = c.resample("YE").last(); yr = ((y / y.shift(1).fillna(1) - 1) * 100).round(0).astype(int)
        yd = dict(zip(yr.index.year, yr.values))
        sr = np.array([(1 - t["exit_px"] / t["entry"]) * 100 - 0.4 for t in Sh])
        n18 = sum(1 for t in Sh if t["dt"].year == 2018)
        r = dict(fin=fin, cdd=float((1 - c / c.cummax()).max() * 100), l1=(win(c) < 1).mean() * 100, a=a, h=h, y18=yd.get(2018, 0))
        print(f"{lab:<18}숏{len(Sh):>3}건(2018 {n18:>2}) 승률{(sr>0).mean()*100:>3.0f}% 평균{sr.mean():+5.1f}% | "
              f"{fin:>6.1f}배 곡선{r['cdd']:>4.0f}% 1년손실{r['l1']:>3.0f}% ~2023 {a:>5.1f}배 2024~ {h:>5.2f}배 | "
              + " ".join(f"{k%100}:{v:+d}" for k, v in yd.items()), flush=True)
        return r

    base = run("지금 60주·4연속", make_short(W, 60, 4))
    R = {}
    for ma in (20, 30, 40, 50):
        for st in (4, 3):
            R[f"{ma}주·{st}연속"] = run(f"{ma}주·{st}연속", make_short(W, ma, st))
    R["60주·3연속"] = run("60주·3연속", make_short(W, 60, 3))
    print()
    for k, r in R.items():
        bad = [f"{nm} {base[key]:.2f}→{r[key]:.2f}" for key, nm, sg in
               (("fin", "2017~", 1), ("h", "2024~", 1), ("cdd", "곡선낙폭", -1), ("l1", "1년손실", -1))
               if (r[key] - base[key]) * sg < -1e-9]
        print(f"  {k}: 2018 {base['y18']:+d}→{r['y18']:+d}% · {'통과' if not bad else '나빠짐 ' + ', '.join(bad)}")


if __name__ == "__main__":
    main()
