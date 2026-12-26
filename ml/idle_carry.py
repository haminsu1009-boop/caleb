"""
ml/idle_carry.py — 놀고 있는 현금으로 펀딩 캐리를 받으면 지갑이 나아지나 (2026-12-01, 사용자 요청 "좋은 전략 찾아줘")

착안: 지금 지갑은 대부분의 날에 현금이 놀고 있다(백테스트 2019~ 모듈 평균 증거금 6~30%, 롱은 1.5%씩).
그 현금으로 BTC·ETH '현물 매수 + 무기한 숏'(델타 중립)을 들면 가격 방향과 무관하게 펀딩비가 들어온다.
규칙: BTC·ETH 반반. 직전 7일(21회) 평균 펀딩이 0보다 클 때만 보유, 바뀔 때 비용 0.2%(현물·선물 테이커).
캐리 자본 = α × (자본 − 열린 포지션 증거금). 펀딩 데이터가 없는 2020년 이전은 캐리 0.
한계(그래서 결과는 상한선): 현물-선물 가격차(베이시스) 변동, 숏 다리 증거금·청산 위험, 봇이 증거금이
필요할 때 캐리를 푸는 비용을 넣지 않았다.
판정: 지갑 전체(ml/module_winrate.taken 과 같은 규칙)에서 2017~ · 2024~ · 곡선낙폭 · 1년손실 모두 기준선 이상.
결과 (기준선 = 지금 실거래 규칙, 숏 손절 +40%·트레일 25/12 포함: 34.0배·곡선낙폭 24.9%·1년손실 8%·~2023 6.0배·2024~ 5.69배)
  캐리 자체(놀린 돈 100%): 2020 +21% · 2021 +32% · 2022 -0.5% · 2023 +7% · 2024 +11.5% · 2025 +3.4% · 2026 -1.0%
  α=0.3  40.8배 · 곡선 25.0% · 1년손실 8% · ~2023 6.9배 · 2024~ 5.91배
  α=0.5  46.0배 · 25.0% · 8% · 7.6배 · 6.05배
  α=0.7  51.8배 · 25.1% · 8% · 8.3배 · 6.18배
  → 수익은 늘지만 곡선낙폭이 0.1%p 커져 규칙상 '통과' 아님(사실상 같음). 이득은 2020~21(펀딩 높던 상승장)에 몰리고
    2025 +3%, 2026 -1%로 지금은 거의 0. 베이시스·청산·운영 비용을 빼면 더 작다.
결론: 보류. 펀딩이 다시 높아지는 장(BTC·ETH 7일 평균 펀딩이 연 10% 이상 등)에서만 다시 검토할 가치가 있다.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
import ml.tp_band_below_entry as T
import ml.unified_pool as UP, ml.short_setups as SS
import ml.module_winrate as MW
from bot.oversold import strategy as S
from bot.oversold import regime as REG
from bot.oversold import modules as MOD
from ml.backtest_current_bot import load
from ml.per_coin_walkforward import MENU
from ml.per_coin_portfolio import to_up
from ml.bear_leverage import bear_series, is_on, T0, TE
from ml.crash_window import crash_hits, in_window
import ml.short_take_profit as K


def carry_daily():
    out = []
    for s in ("BTCUSDT", "ETHUSDT"):
        x = pd.read_csv(f"data/funding/{s}_funding.csv.gz"); x["t"] = pd.to_datetime(x["datetime"])
        f = x.set_index("t")["funding_rate"]; f = f[~f.index.duplicated()].sort_index()
        sig = (f.rolling(21).mean().shift(1) > 0).astype(float)
        r = f * sig - sig.diff().abs().fillna(0) * 0.002
        out.append(r.resample("1D").sum())
    return (pd.concat(out, axis=1).fillna(0).mean(axis=1))


def taken_c(trades, per_trade, leverage, carry, alpha, max_gross=0.6, cb=0.20, cool_days=30, mcap=0.95):
    """MW.taken 과 같고, 날이 바뀔 때마다 놀고 있는 현금 × alpha × 그날 캐리 수익을 더한다."""
    cash = peak = 1.0; mdd = 0.0; open_ = []; halted = None; held = set(); curve = {}
    ts = sorted(trades, key=lambda x: x["dt"])
    days = pd.date_range(ts[0]["dt"].normalize(), ts[-1]["dt"].normalize(), freq="D"); di = 0
    cr = carry.reindex(days).fillna(0.0).values
    for t in ts:
        now = t["dt"]
        while di < len(days) and days[di] <= now:
            if alpha:
                idle = max(0.0, cash - sum(o[4] for o in open_))
                cash += alpha * idle * cr[di]
            curve[days[di]] = cash; di += 1
        keep = []
        for ex, res, pl, sym, mar in open_:
            if ex <= now:
                cash += pl; held.discard(sym)
            else:
                keep.append((ex, res, pl, sym, mar))
        open_ = keep
        if cash <= 1e-9:
            return 0.0, pd.Series(curve)
        peak = max(peak, cash); mdd = max(mdd, 1 - cash / peak)
        if halted is not None and now < halted:
            continue
        halted = None
        if 1 - cash / peak >= cb:
            halted = now + pd.Timedelta(days=cool_days); peak = cash; continue
        k = t["kind"]
        if t["sym"] in held:
            continue
        lev = leverage[k]; m = per_trade[k] * cash; reserved = m * lev
        if sum(o[1] for o in open_) + reserved > max_gross * cash * max(leverage.values()):
            continue
        if mcap is not None and sum(o[4] for o in open_) + m > mcap * cash:
            continue
        n_ = MW.net(t, lev)
        pl = max(m * t["deployed"] * lev * n_ / 100, -m * t["deployed"])
        open_.append((t["exit"], reserved, pl, t["sym"], m)); held.add(t["sym"])
    for o in open_:
        cash += o[2]
    return cash, pd.Series(curve)


def main():
    Dd = {s: SS.load_daily(s) for s in S.SYMBOLS}
    Dd = {k: v for k, v in Dd.items() if v is not None and len(v) >= 400}
    W = {s: SS.to_weekly(d) for s, d in Dd.items()}
    ma, th, hd, fr, ou, st = MENU["A 지금 봇"]
    G = {s: load(s) for s in S.SYMBOLS}
    G = {s: g for s, g in G.items() if g is not None and len(g) >= 400}
    cut = lambda X: [t for t in X if t["dt"] >= T0]
    Dv = cut(UP.make_div(Dd))
    Sh = cut(K.make_short2(W, trail=(MOD.SHORT_TRAIL_ARM, MOD.SHORT_TRAIL_BACK), stop=MOD.SHORT_STOP))  # 지금 실거래 숏 규칙
    btc = Dd["BTCUSDT"].set_index("dt")["close"]
    B = bear_series(btc, REG.AUTO_BEAR_ON, REG.AUTO_BEAR_OFF, REG.AUTO_BEAR_N)
    hits = crash_hits(G["BTCUSDT"].set_index("datetime")["close"].astype(float))
    bearf = lambda ts: is_on(B, ts) or in_window(hits, ts)
    T.UND["prev"], T.UND["nocond"], T.UND["act"] = True, False, (lambda ts: True)
    L = []
    for s, g in G.items():
        o, h, l, c = (g[q].astype(float).values for q in ("open", "high", "low", "close"))
        L += [to_up(t) for t in T.sim_u(o, h, l, c, g["datetime"].values, ma, th, hd, fr, ou, S.STOP_PCT, sym=s, step=st)]
    L = [dict(t, kind="longb") if bearf(t["dt"]) else t for t in cut(L)]
    lv = {"long": 4.0, "longb": 2.0, "short": 1.0, "div": 1.0}
    pt = {"long": .015, "longb": .015, "short": .40, "div": .40}
    tr = L + Sh + Dv
    carry = carry_daily()
    print("캐리 자체(놀린 돈 100% 기준) 연도별 %:", (carry.groupby(carry.index.year).sum() * 100).round(1).to_dict())

    def win(c):
        v = c.values
        return np.array([v[i + 365] / v[i] for i in range(0, len(c) - 365, 15)])

    def run(lab, alpha):
        fin, c = taken_c(tr, pt, lv, carry, alpha)
        a = taken_c([t for t in tr if t["dt"] < TE], pt, lv, carry, alpha)[0]
        h = taken_c([t for t in tr if t["dt"] >= TE], pt, lv, carry, alpha)[0]
        c19 = c[c.index >= "2019-01-01"]
        r = dict(fin=fin, cdd=float((1 - c / c.cummax()).max() * 100), l1=(win(c) < 1).mean() * 100,
                 l19=(win(c19) < 1).mean() * 100, a=a, h=h)
        y = c.resample("YE").last(); yr = ((y / y.shift(1).fillna(1) - 1) * 100).round(0).astype(int)
        print(f"{lab:<18}{fin:>7.1f}배 곡선{r['cdd']:>4.0f}% 1년손실{r['l1']:>3.0f}%(2019~ {r['l19']:.0f}%) "
              f"~2023 {a:>5.1f}배 2024~ {h:>5.2f}배 | 연도 {dict(zip(yr.index.year, yr.values))}", flush=True)
        return r

    base = run("지금(캐리 없음)", 0)
    R = {a: run(f"캐리 α={a}", a) for a in (0.3, 0.5, 0.7)}
    print()
    for a, r in R.items():
        bad = [f"{nm} {base[key]:.1f}→{r[key]:.1f}" for key, nm, sg in
               (("fin", "2017~", 1), ("h", "2024~", 1), ("cdd", "곡선낙폭", -1), ("l1", "1년손실", -1))
               if (r[key] - base[key]) * sg < -1e-9]
        print(f"  α={a}: {'통과' if not bad else '나빠짐 ' + ', '.join(bad)}")


if __name__ == "__main__":
    main()
