"""
ml/strategy_review.py — 지금 전략 전체 점검: 어디서 벌고 어디서 잃나 (2026-12-01, 사용자 요청 "지금 전략을 검토하고 다듬기")
기준 = 지금 실거래 규칙(롱 직전 봉 밴드, 폭락장·급락 2배, 숏 손절 +40%·트레일 25/12, 다이버 그대로).
① 모듈 빼기(ablation) ② 롱 청산 이유별 ③ 롱 진입 시 시장 상태(BTC 60일)별 ④ 연도별 ⑤ 배율별 청산(강제청산) 비율.
결과 (2026-12-01, 기준 34.0배·곡선 25%·1년손실 8%·2024~ 5.69배):
  ① 모듈 빼기: 롱 빼면 3.2배, 숏 빼면 14.2배(1년손실 18%), 다이버 빼면 12.6배(1년손실 26%) → 세 모듈 모두 필수.
     지갑 체결 손익 합(자본 대비 %): 롱4배 912건 +119, 롱2배 731건 +53, 다이버 48건 +112, 숏 14건 +106.
  ② 롱 청산 이유: 익절 1564건(승률 98%, 가격 +10.7%) / 시간청산 180건(가격 -12.9%, 증거금 -46%) / 손절 76건(가격 -41%, 증거금 -90%).
     손실은 거의 전부 시간청산·손절 256건(14%)에서 나온다.
  ③ 진입 때 BTC 60일: 폭락 +4.9%(청산 1.3%) · 약세 +5.7%(5.6%) · 횡보(-5~+5) +2.5%(9.9%) · 약상승(+5~+20) +1.9%(11.7%) · 강세(≥+20) +10.9%(3.0%).
     → 횡보·약상승이 가장 약하고 4배 강제청산이 가장 많다. 후속: ml/regime_leverage.py
  ⑤ 4배 롱 강제청산 8.2%, 2배 0.9%. 숏 23건 83% +13.8%, 다이버 66건 62% +4.4%.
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


def build():
    Dd = {s: SS.load_daily(s) for s in S.SYMBOLS}
    Dd = {k: v for k, v in Dd.items() if v is not None and len(v) >= 400}
    W = {s: SS.to_weekly(d) for s, d in Dd.items()}
    ma, th, hd, fr, ou, st = MENU["A 지금 봇"]
    G = {s: load(s) for s in S.SYMBOLS}
    G = {s: g for s, g in G.items() if g is not None and len(g) >= 400}
    cut = lambda X: [t for t in X if t["dt"] >= T0]
    Dv = cut(UP.make_div(Dd))
    Sh = cut(K.make_short2(W, trail=(MOD.SHORT_TRAIL_ARM, MOD.SHORT_TRAIL_BACK), stop=MOD.SHORT_STOP))
    btc = Dd["BTCUSDT"].set_index("dt")["close"]
    B = bear_series(btc, REG.AUTO_BEAR_ON, REG.AUTO_BEAR_OFF, REG.AUTO_BEAR_N)
    hits = crash_hits(G["BTCUSDT"].set_index("datetime")["close"].astype(float))
    bearf = lambda ts: is_on(B, ts) or in_window(hits, ts)
    T.UND["prev"], T.UND["nocond"], T.UND["act"] = True, False, (lambda ts: True)
    L, raw = [], []
    for s, g in G.items():
        o, h, l, c = (g[q].astype(float).values for q in ("open", "high", "low", "close"))
        for t in T.sim_u(o, h, l, c, g["datetime"].values, ma, th, hd, fr, ou, S.STOP_PCT, sym=s, step=st):
            u = to_up(t); u["reason"] = t["reason"]; L.append(u)
    L = [dict(t, kind="longb") if bearf(t["dt"]) else t for t in cut(L)]
    r60 = (btc / btc.shift(60) - 1) * 100
    for t in L:
        d = pd.Timestamp(t["dt"]).floor("1D") - pd.Timedelta(days=1)      # 전날 확정 종가
        t["r60"] = float(r60.asof(d)) if d >= r60.index[0] else np.nan
    return L, Sh, Dv


def main():
    L, Sh, Dv = build()
    lv = {"long": 4.0, "longb": 2.0, "short": 1.0, "div": 1.0}
    pt = {"long": .015, "longb": .015, "short": .40, "div": .40}

    def win(c):
        v = c.values
        return np.array([v[i + 365] / v[i] for i in range(0, len(c) - 365, 15)])

    def run(lab, tr):
        fin, mdd, got, c = MW.taken(tr, pt, lv)
        h = MW.taken([t for t in tr if t["dt"] >= TE], pt, lv)[0]
        print(f"  {lab:<14}{fin:>7.1f}배 곡선낙폭{(1 - c / c.cummax()).max() * 100:>4.0f}% 1년손실{(win(c) < 1).mean() * 100:>3.0f}% 2024~ {h:>5.2f}배")
        return got

    print("① 모듈 빼기 (지갑 전체)")
    got = run("전부", L + Sh + Dv)
    run("롱 빼기", Sh + Dv); run("숏 빼기", L + Dv); run("다이버 빼기", L + Sh)
    tot = {}
    for k, n_, pl in got:
        tot.setdefault(k, []).append(pl)
    print("  지갑에서 실제 체결된 거래(자본 대비 % 손익 합):", {k: (len(v), round(sum(v), 1)) for k, v in tot.items()})

    lev = lambda t: lv[t["kind"]]
    def ret(t):    # 배율 반영 거래 수익(증거금 대비 %), 강제청산 한도 적용
        return max(lev(t) * MW.net(t, 1.0) if False else MW.net(t, lev(t)) * lev(t), -100.0)
    df = pd.DataFrame([{"kind": t["kind"], "reason": t["reason"], "r60": t["r60"], "yr": pd.Timestamp(t["dt"]).year,
                        "px": MW.net(t, 1.0), "m": ret(t), "mae": t["mae"],
                        "liq": t["mae"] <= -(100 / lev(t) - 0.5)} for t in L])
    def show(g):
        return f"{len(g):>5}건 승률 {np.mean(g.px > 0) * 100:>3.0f}% 가격 평균 {g.px.mean():+5.1f}% 증거금 평균 {g.m.mean():+6.1f}% 강제청산 {g.liq.mean() * 100:>4.1f}%"
    print("\n② 롱 청산 이유별 (배율 전 가격 수익, 증거금 대비는 배율·청산 반영)")
    for k, g in df.groupby("reason"):
        print(f"  {k:<6}{show(g)}")
    print("\n③ 롱 진입 때 BTC 60일 수익(전날 종가)별")
    bins = [(-999, -15, "폭락(≤-15%)"), (-15, -5, "약세(-15~-5)"), (-5, 5, "횡보(-5~+5)"), (5, 20, "상승(+5~+20)"), (20, 999, "강세(≥+20)")]
    for lo, hi, nm in bins:
        g = df[(df.r60 > lo) & (df.r60 <= hi)]
        print(f"  {nm:<12}{show(g)}  | ~2023 {np.mean(g[g.yr < 2024].px > 0) * 100:.0f}%·{g[g.yr < 2024].px.mean():+.1f}%  2024~ {np.mean(g[g.yr >= 2024].px > 0) * 100:.0f}%·{g[g.yr >= 2024].px.mean():+.1f}%")
    print("\n④ 롱 연도별")
    for y, g in df.groupby("yr"):
        print(f"  {y} {show(g)}")
    print("\n⑤ 배율별")
    for k, g in df.groupby("kind"):
        print(f"  {k:<6}{show(g)}")
    print("\n⑥ 숏·다이버 (배율 1)")
    for nm, X in (("숏", Sh), ("다이버", Dv)):
        px = np.array([MW.net(t, 1.0) * (1 if t.get("long", True) else 1) for t in X])
        print(f"  {nm}: {len(X)}건 승률 {np.mean(px > 0) * 100:.0f}% 평균 {px.mean():+.1f}%")


if __name__ == "__main__":
    main()
