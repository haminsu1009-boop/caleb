"""
ml/btc_trend_hedge.py — BTC 추세 하락 헤지 숏 (2026-12-11, 사용자 요청 "2018 흑자 어떻게든")
아이디어: 2018은 숏 모듈이 데이터 부족으로 0건 → 롱만 있었다. BTC 일봉은 2017-08부터 있으니
BTC 자체로 '추세 하락 중'일 때 1배 숏 헤지를 건다. 진입: 전날 종가 < N일선 이고 BTC 60일 ≤ X%.
청산: 전날 종가 > N일선 (다음날 시가). 손절 +20%. 수수료 왕복 0.40%(taken 쪽 처리와 동일 형식).
변형: N ∈ {50,100,200}, X ∈ {-5, -15}, 비중 20·40%. 판정: 2017~·2024~·곡선낙폭·1년손실 모두 기준선 이상.
결과 (2026-12-11) — 기각. 12개 변형(50·100·200일선 × 60일 ≤-5·-15% × 비중 20·40%) 전부 2018이 더 나빠짐(-11~-20%),
  2017~ 16.8~38.1배(지금 47.2), 1년손실 7~18%(지금 3.5%). 헤지 승률 14~31% — 추세 숏은 하락장 반등에 자주 털리고,
  헤지가 증거금을 잡아 정작 수익 나는 폭락장 롱(+8.5%)을 밀어낸다.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
import ml.module_winrate as MW, ml.short_setups as SS
from ml.bear_leverage import TE, T0
from ml.strategy_review import build


def hedge(d, n, x, stop=20.0):
    c, o, h, dt = d["close"].values, d["open"].values, d["high"].values, pd.to_datetime(d["dt"].values)
    m = pd.Series(c).rolling(n).mean().values
    r60 = pd.Series(c).pct_change(60).values * 100
    out, i = [], max(n, 61)
    while i < len(c) - 1:
        if c[i - 1] < m[i - 1] and r60[i - 1] <= x:
            e = o[i]; sl = e * (1 + stop / 100); j = i; px = None
            while j < len(c) - 1:
                if h[j] >= sl:
                    px = max(sl, o[j]); break
                if c[j] > m[j]:
                    j += 1; px = o[j]; break
                j += 1
            if px is None:
                px = c[j]
            out.append({"kind": "hedge", "sym": "BTCUSDT", "dt": dt[i], "exit": dt[j], "entry": e, "exit_px": px,
                        "mae": (1 - h[i:j + 1].max() / e) * 100, "deployed": 1.0, "bars_h": (j - i) * 24, "long": False})
            i = j + 1
        else:
            i += 1
    return [t for t in out if t["dt"] >= T0]


def main():
    L0, Sh, Dv = build()
    L = [dict(t, kind="longm") if (t["kind"] == "long" and -5 < t["r60"] <= 10) else t for t in L0]
    btc = SS.load_daily("BTCUSDT")

    def win(c):
        v = c.values
        return np.array([v[i + 365] / v[i] for i in range(0, len(c) - 365, 15)])

    def run(lab, Hx, w):
        lv = {"long": 4.0, "longb": 2.0, "longm": 2.0, "short": 1.0, "div": 1.0, "hedge": 1.0}
        pt = {"long": .015, "longb": .015, "longm": .015, "short": .40, "div": .40, "hedge": w}
        tr = L + Sh + Dv + Hx
        fin, mdd, got, c = MW.taken(tr, pt, lv)
        a = MW.taken([t for t in tr if t["dt"] < TE], pt, lv)[0]
        h = MW.taken([t for t in tr if t["dt"] >= TE], pt, lv)[0]
        y = c.resample("YE").last(); yr = ((y / y.shift(1).fillna(1) - 1) * 100).round(0).astype(int)
        yd = dict(zip(yr.index.year, yr.values))
        hr = np.array([(1 - t["exit_px"] / t["entry"]) * 100 - 0.4 for t in Hx]) if Hx else np.array([0.0])
        r = dict(fin=fin, cdd=float((1 - c / c.cummax()).max() * 100), l1=(win(c) < 1).mean() * 100, a=a, h=h, y18=yd.get(2018, 0))
        print(f"{lab:<22}헤지{len(Hx):>3}건 승률{(hr>0).mean()*100:>3.0f}% 평균{hr.mean():+5.1f}% | {fin:>6.1f}배 곡선{r['cdd']:>4.0f}% "
              f"1년손실{r['l1']:>3.0f}% ~2023 {a:>5.1f}배 2024~ {h:>5.2f}배 | " + " ".join(f"{k%100}:{v:+d}" for k, v in yd.items()), flush=True)
        return r

    base = run("지금", [], 0.0)
    R = {}
    for n in (50, 100, 200):
        for x in (-5, -15):
            H = hedge(btc, n, x)
            for w in (.2, .4):
                R[f"{n}일선·60일≤{x}·{int(w*100)}%"] = run(f"{n}일·≤{x}%·{int(w*100)}%", H, w)
    print()
    for k, r in R.items():
        bad = [f"{nm} {base[key]:.2f}→{r[key]:.2f}" for key, nm, sg in
               (("fin", "2017~", 1), ("h", "2024~", 1), ("cdd", "곡선낙폭", -1), ("l1", "1년손실", -1))
               if (r[key] - base[key]) * sg < -1e-9]
        print(f"  {k}: 2018 {base['y18']:+d}→{r['y18']:+d}% · {'통과' if not bad else '나빠짐 ' + ', '.join(bad)}")


if __name__ == "__main__":
    main()
