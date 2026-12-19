"""
ml/scale_in_depth.py — 2차 매수를 더 깊은 곳에서 하면 지갑이 나아지나 (2026-12-05, 사용자 요청: RUNE 보고 "추가매수가 너무 상단")

지금 규칙: 1차 30%를 진입가(다음 봉 시가)에 사고, 가격이 1차 진입가 대비 -5%에 닿으면 나머지 70%를 산다
(`strategy.SCALE_IN_TRIGGER_PCT = -5`, 시뮬레이터 step=5, 종가 기준 확인 후 다음 봉 시가).
변형: 2차 트리거를 -7·-10·-12·-15·-20% 로, 그리고 1차 비율(20·40·50%)도 바꿔 본다.
못 채운 2차는 투입되지 않으므로 deployed 가 작아진다(롱 수익·손실 모두 그만큼 작아짐).
기준선 = 지금 실거래 규칙 전체: 롱 직전 봉 밴드, 폭락장·급락·횡보(BTC 60일 -5~+10%) 2배, 숏 손절 +40%·트레일 25/12.
판정: 2017~ · 2024~ · 곡선낙폭 · 1년손실 모두 기준선 이상. 학습 ~2023 / 검증 2024~.
결과 (기준 = 지금 30/70 · -5%: 47.2배·곡선낙폭 21.9%·1년손실 3.5%·~2023 7.2배·2024~ 6.59배, 롱 평균 투입 69%):
  2차 트리거 깊이 (30/70): -2% 44.0배/26.5%/8.5% · -3% 42.8/23.5/9.5 · -4% 50.9/22/6.0(2017~·2024~ 좋아짐, 1년손실 악화)
                           -6% 40.9/23.3/3 · -7% 32.0/33.7/7.5 · -10% 24.1/30.3/9 · -12% 19.8/30.1/5.5 · -15% 16.9/27/2 · -20% 13.8/27/11
  1차 비율: 20/80 -5% 45.8배 · -10% 21.7 / 40/60 -5% 42.5 · -10% 30.7 / 50/50 -5% 35.3 · -10% 30.5 (전부 2017~ 악화)
  → 깊게 갈수록 2017~·2024~가 꾸준히 나빠진다(-7%부터 낙폭도 22→30%대로 커짐). 2차가 안 채워져 투입이 69%→37% 로 줄고,
    덜 빠진 채 반등하는 거래는 30% 크기로만 먹는다. -5% 근처가 국소 최적(-4%는 1년손실만 나빠져 통과 아님, 값이 흔들려 우연 가능성).
결론: 기각. 2차 매수를 더 깊게 하면 수익·낙폭 모두 나빠진다. 지금 -5% 유지.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
import ml.tp_band_below_entry as T
import ml.unified_pool as UP, ml.short_setups as SS
import ml.module_winrate as MW
import ml.short_take_profit as K
from bot.oversold import strategy as S, regime as REG, modules as MOD
from ml.backtest_current_bot import load
from ml.per_coin_walkforward import MENU
from ml.per_coin_portfolio import to_up
from ml.bear_leverage import bear_series, is_on, T0, TE
from ml.crash_window import crash_hits, in_window


def main():
    Dd = {s: SS.load_daily(s) for s in S.SYMBOLS}
    Dd = {k: v for k, v in Dd.items() if v is not None and len(v) >= 400}
    W = {s: SS.to_weekly(d) for s, d in Dd.items()}
    ma, th, hd, fr0, ou, st0 = MENU["A 지금 봇"]
    G = {s: load(s) for s in S.SYMBOLS}
    G = {s: g for s, g in G.items() if g is not None and len(g) >= 400}
    cut = lambda X: [t for t in X if t["dt"] >= T0]
    Dv = cut(UP.make_div(Dd))
    Sh = cut(K.make_short2(W, trail=(MOD.SHORT_TRAIL_ARM, MOD.SHORT_TRAIL_BACK), stop=MOD.SHORT_STOP))
    btc = Dd["BTCUSDT"].set_index("dt")["close"]
    B = bear_series(btc, REG.AUTO_BEAR_ON, REG.AUTO_BEAR_OFF, REG.AUTO_BEAR_N)
    hits = crash_hits(G["BTCUSDT"].set_index("datetime")["close"].astype(float))
    r60 = (btc / btc.shift(60) - 1) * 100
    def low(ts):
        d = pd.Timestamp(ts).floor("1D") - pd.Timedelta(days=1)
        v = float(r60.asof(d)) if d >= r60.index[0] else np.nan
        return is_on(B, ts) or in_window(hits, ts) or REG.mid_regime(v)
    T.UND["prev"], T.UND["nocond"], T.UND["act"] = True, False, (lambda ts: True)
    lv = {"long": 4.0, "longb": 2.0, "short": 1.0, "div": 1.0}
    pt = {"long": .015, "longb": .015, "short": .40, "div": .40}

    def longs(fracs, step):
        L = []
        for s, g in G.items():
            o, h, l, c = (g[q].astype(float).values for q in ("open", "high", "low", "close"))
            L += [to_up(t) for t in T.sim_u(o, h, l, c, g["datetime"].values, ma, th, hd, fracs, ou, S.STOP_PCT, sym=s, step=step)]
        return [dict(t, kind="longb") if low(t["dt"]) else t for t in cut(L)]

    def win(c):
        v = c.values
        return np.array([v[i + 365] / v[i] for i in range(0, len(c) - 365, 15)])

    def run(lab, fracs, step):
        Lx = longs(fracs, step)
        tr = Lx + Sh + Dv
        fin, mdd, got, c = MW.taken(tr, pt, lv)
        a = MW.taken([t for t in tr if t["dt"] < TE], pt, lv)[0]
        h = MW.taken([t for t in tr if t["dt"] >= TE], pt, lv)[0]
        dep = np.mean([t["deployed"] for t in Lx if t["kind"] == "long"]) * 100
        r = dict(fin=fin, cdd=float((1 - c / c.cummax()).max() * 100), l1=(win(c) < 1).mean() * 100, a=a, h=h)
        print(f"{lab:<22}{fin:>6.1f}배 곡선{r['cdd']:>4.0f}% 1년손실{r['l1']:>3.0f}% ~2023 {a:>5.1f}배 2024~ {h:>5.2f}배 | 롱 평균 투입 {dep:.0f}%", flush=True)
        return r

    base = run("지금 30/70 · -5%", [0.3, 0.7], 5.0)
    R = {}
    for step in (7.0, 10.0, 12.0, 15.0, 20.0):
        R[f"30/70 · -{step:g}%"] = run(f"30/70 · -{step:g}%", [0.3, 0.7], step)
    for f1 in (0.2, 0.4, 0.5):
        for step in (5.0, 10.0):
            R[f"{int(f1*100)}/{int(100-f1*100)} · -{step:g}%"] = run(f"{int(f1*100)}/{int(100-f1*100)} · -{step:g}%", [f1, 1 - f1], step)
    print()
    for k, r in R.items():
        bad = [f"{nm} {base[key]:.1f}→{r[key]:.1f}" for key, nm, sg in
               (("fin", "2017~", 1), ("h", "2024~", 1), ("cdd", "곡선낙폭", -1), ("l1", "1년손실", -1))
               if (r[key] - base[key]) * sg < -1e-9]
        print(f"  {k}: {'통과' if not bad else '나빠짐 ' + ', '.join(bad)}")


if __name__ == "__main__":
    main()
