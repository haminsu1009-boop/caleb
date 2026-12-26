"""
ml/live_faithful.py — 실거래와 같은 규칙으로 4시간봉마다 평가하는 지갑 시뮬레이터 (2026-12-25, 전략 검토)
기존 module_winrate.taken 과 다른 점(모두 실거래 코드 기준):
  1. 숏 진입 시각: 주봉(W-MON) 라벨은 그 주의 '마지막 날'이다. 기존은 진입가는 화요일 시가인데 시각은 6일 뒤로 적었다.
  2. 숏은 같은 주에 1건만(modules.SHORT_MAX_CONCURRENT). 기존은 증거금이 허락하는 만큼(2건).
  3. 자본·차단기·낙폭: 평가손익 포함(executor 는 거래소 자산으로 판단). 기존은 청산 손익만.
  5. 하루 손실 5% 제한(dloss), 막힌 롱 신호는 조건이 이어지면 다음 봉에 다시 시도(longs(every=True)).
  4. 익절: 직전 봉 볼린저 상단. 숏 손절·트레일: 4시간봉으로 따라감.
검산: 롱 신호 1,863건이 strategy_review.build 와 모두 일치, 청산가는 4배 강제청산 33건 외 동일.
결과 (2026-12-25, 데이터 12/23): 2017~ 23.8배 · 연 40% · 낙폭 38%(장중 43%) · 1년손실 8% · 2024~ 4.9배 · 2018 +2%.
  (위 숫자는 차단기 20% 때. 2026-12-26부터 실거래·기본값 25%: 39.7배·2024~ 비슷, ml/breaker_compare.py)
  옛 taken 은 같은 규칙·데이터로 55.3배·낙폭 21%. 숏 진입 시각만 고치면 40.2배, 숏 주당 1건 + 평가손익 차단기까지 26.2배.
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
import numpy as np, pandas as pd
from bot.oversold import strategy as S, regime as REG, modules as MOD
import ml.short_setups as SS, ml.unified_pool as UP
from ml.backtest_current_bot import load, ROUND_TRIP, FUNDING_PER_8H
from ml.bear_leverage import bear_series, is_on
from ml.crash_window import crash_hits, in_window

H4 = pd.Timedelta(hours=4)
HI = 4.0      # 평상시 롱 배율
TOUCH = False # True = 2차 매수를 실거래처럼 -5%에 닿는 순간(그 봉 안에서) 산다. False = 봉 마감 확인 뒤 다음 시가
F1, STEP, HOLD = S.SCALE_IN_FIRST_FRAC, -S.SCALE_IN_TRIGGER_PCT / 100, S.HOLD_BARS


def prepare():
    """모든 종목을 같은 4시간 격자에 올린다."""
    G = {s: load(s) for s in S.SYMBOLS}
    G = {s: g.set_index("datetime")[["open", "high", "low", "close"]].astype(float)
         for s, g in G.items() if g is not None and len(g) >= 400}
    idx = pd.date_range(min(g.index[0] for g in G.values()), max(g.index[-1] for g in G.values()), freq="4h")
    P = {k: np.column_stack([G[s][k].reindex(idx).values for s in G]) for k in ("open", "high", "low", "close")}
    Dd = {s: SS.load_daily(s) for s in G}
    btc = Dd["BTCUSDT"].set_index("dt")["close"]
    B = bear_series(btc, REG.AUTO_BEAR_ON, REG.AUTO_BEAR_OFF, REG.AUTO_BEAR_N)
    hits = crash_hits(G["BTCUSDT"]["close"])
    r60 = (btc / btc.shift(60) - 1) * 100
    return dict(syms=list(G), G=G, idx=idx, P=P, Dd=Dd, B=B, hits=hits, r60=r60)


def longs(X, every=False):
    """체결 순서 그대로: 진입 봉, 2차 봉, 청산 봉, 가격. 봉 번호는 공통 격자 기준."""
    out = []
    pos = {t: i for i, t in enumerate(X["idx"])}
    for j, s in enumerate(X["syms"]):
        g = X["G"][s]; o, h, l, c = (g[k].values for k in ("open", "high", "low", "close")); n = len(c)
        off = np.array([pos[t] for t in g.index])
        m = pd.Series(c).rolling(20).mean().values; up = m + 1.5 * pd.Series(c).rolling(20).std().values
        i = 0
        sig = np.where((c / m - 1) * 100 <= S.ENTRY_THRESH)[0]; lock = -1
        for i in sig:
            if (i <= lock and not every) or i + 1 >= n:
                continue
            ts = g.index[i + 1]
            d = ts.floor("1D") - pd.Timedelta(days=1)
            r = X["r60"].asof(d)
            lev = 2.0 if (is_on(X["B"], ts) or in_window(X["hits"], ts) or REG.mid_regime(float(r))) else HI
            e1 = o[i + 1]; avg, t2, e2 = e1, None, None; liq = 100 / lev - 0.5
            ex, px, why = None, None, "open"; relock = None
            for b in range(i + 1, min(i + 1 + HOLD, n)):
                stop = avg * (1 - min(liq, -S.STOP_PCT) / 100)
                if relock is None and l[b] <= stop:
                    ex, px, why = b, min(stop, o[b]) if lev < 3 else stop, "stop" if lev < 3 else "liq"
                    if lev < 3: break
                    relock = True
                tp = up[b - 1]
                if tp > avg and h[b] >= tp:
                    if relock is None: ex, px, why = b, max(tp, o[b]), "tp"
                    last = b; break
                if relock and l[b] <= avg * (1 + S.STOP_PCT / 100):
                    last = b; break
                if TOUCH and t2 is None and relock is None and l[b] <= e1 * (1 - STEP):
                    t2, e2 = b, min(o[b], e1 * (1 - STEP)); avg = F1 * e1 + (1 - F1) * e2
                if t2 is None and relock is None and c[b] <= e1 * (1 - STEP) and b + 1 < min(i + 1 + HOLD, n):
                    t2, e2 = b + 1, o[b + 1]; avg = F1 * e1 + (1 - F1) * e2
            else:
                last = min(i + 1 + HOLD, n - 1)
                if ex is None and i + 1 + HOLD < n:
                    ex, px, why = i + 1 + HOLD, o[i + 1 + HOLD], "time"
            if why in ("stop",): last = ex
            lock = last if ex is not None or relock else n
            out.append(dict(kind="long", j=j, sym=s, t=off[i + 1], e1=e1, t2=off[t2] if t2 else None, e2=e2,
                            x=off[ex] if ex is not None else None, px=px, why=why, lev=lev,
                            atopen=why == "time", lock=off[lock] + 1 if lock < n else 10**9, r60=float(r), sig=(c[i] / m[i] - 1) * 100, dt=ts))
    return out


def shorts(X):
    out = []; idx = X["idx"]; P = X["P"]
    for j, s in enumerate(X["syms"]):
        w = SS.to_weekly(X["Dd"][s])
        end = pd.to_datetime(w["dt"].values)
        for i in SS.setup_A(w, MOD.SHORT_MA_WEEKS, MOD.SHORT_STREAK):
            t0 = end[i] + pd.Timedelta(days=1)
            if t0 > idx[-1]: continue
            a = idx.get_indexer([t0])[0]
            if a < 0 or np.isnan(P["open"][a, j]): continue
            e = P["open"][a, j]; z = a + 6 * 7 * MOD.SHORT_HOLD_WEEKS; lowest = e; ex = px = None; why = "open"
            for b in range(a, min(z, len(idx))):
                hi, lo, op = P["high"][b, j], P["low"][b, j], P["open"][b, j]
                if np.isnan(hi): continue
                if hi >= e * (1 + MOD.SHORT_STOP / 100):
                    ex, px, why = b, max(op, e * (1 + MOD.SHORT_STOP / 100)), "stop"; break
                lvl = lowest * (1 + MOD.SHORT_TRAIL_BACK / 100)
                if lowest <= e * (1 - MOD.SHORT_TRAIL_ARM / 100) and hi >= lvl:
                    ex, px, why = b, max(op, lvl), "trail"; break
                lowest = min(lowest, lo)
            if ex is None and z < len(idx): ex, px, why = z, P["open"][z, j], "time"
            out.append(dict(kind="short", j=j, sym=s, t=a, e1=e, t2=None, x=ex, px=px, why=why, lev=1.0,
                            atopen=why == "time", dt=t0))
    return out


def divs(X):
    out = []; idx = X["idx"]; P = X["P"]
    for t in UP.make_div(X["Dd"]):
        j = X["syms"].index(t["sym"]); a = idx.get_indexer([t["dt"]])[0]
        if a < 0: continue
        z = idx.get_indexer([t["exit"] + pd.Timedelta(days=1)])[0]
        ex, px, why = (z, t["exit_px"], "time") if z >= 0 else (None, None, "open")
        stop = t["entry"] * .5
        for b in range(a, z if z > 0 else len(idx)):
            if P["low"][b, j] <= stop: ex, px, why = b, stop, "stop"; break
        out.append(dict(kind="div", j=j, sym=t["sym"], t=a, e1=t["entry"], t2=None, x=ex, px=px, why=why, lev=1.0,
                        atopen=why == "time", dt=t["dt"]))
    return out


def run(X, trades, w=None, max_gross=0.6, cb=0.25, cool=30, mcap=0.95, short_cap=1, start=None, end=None, mtm_cb=True, dloss=None, dep=0.0, deep=False, rate=0.0, halts=None, core=False, core_day=False, cb_all=9.0):
    """core: 차단기를 추세(idle) 손익을 뺀 자본으로 판단(core_day: 하루 손실도). 추세는 그 차단기에 안 걸린다. cb_all: 계좌 전체 차단기(모두 멈춤).
    w: 모듈별 자본 비중. 돌려주는 것: 시작 1 기준 평가자본(종가·장중 최악), 거래 목록."""
    w = dict(dict(long=.015, short=.40, div=.40, idle=0), **(w or {}))
    idx, P = X["idx"], X["P"]; order = {"short": 0, "div": 0, "long": 1, "idle": 2}
    i0 = 0 if start is None else idx.searchsorted(pd.Timestamp(start)); i1 = len(idx) if end is None else idx.searchsorted(pd.Timestamp(end))
    by = {}
    for t in trades:
        if i0 <= t["t"] < i1: by.setdefault(t["t"], []).append(t)
    for v in by.values(): v.sort(key=lambda t: (order[t["kind"]], t["sig"] if deep and t["kind"] == "long" else t["j"]))
    d0 = 1.0; locked = {}; cash = 1.0; op = []; eqc, eql = [], []; peak = 1.0; halt = -1; got = []; lastpx = np.full(P["close"].shape[1], np.nan)
    fee = ROUND_TRIP / 100 / 2

    rc = 0.0; cprev = 0.0; eqp = 1.0; nav = 1.0; navd = 1.0; pka = 1.0; hall = -1
    f1 = lambda t: t.get("f1", F1 if t["kind"] == "long" else 1.0)      # 1차에 사는 비중

    def val(p, px):
        q = sum(n / e for n, e in p["legs"]); cost = sum(n for n, _ in p["legs"])
        return (q * px - cost) if p["tr"]["kind"] != "short" else (cost - q * px)

    def close(p, px, b):
        nonlocal cash, rc
        tr = p["tr"]; n = sum(a for a, _ in p["legs"]); pl = val(p, px)
        pl -= n * fee * 2 + (n * FUNDING_PER_8H / 100 * (b - tr["t"]) / 2 if tr["lev"] > 1 else 0)
        pl = max(pl, -p["m"]) if tr["lev"] > 1 else pl
        cash += pl; rc += pl if tr["kind"] != "idle" else 0.0; got.append(dict(tr, pl=pl, eq=p["eq"], n=n, xb=b))

    for b in range(i0, i1):
        if dep and b > i0 and idx[b].day == 1 and idx[b].hour == 0: cash += dep; d0 += dep   # 매달 1일 입금(시작 자본 대비)
        if rate and idx[b].hour == 0: cash += max(cash - sum(p["m"] for p in op), 0) * rate / 365       # 증거금으로 안 쓰는 돈의 이자
        o, h, l, c = P["open"][b], P["high"][b], P["low"][b], P["close"][b]
        keep = []
        for p in op:
            if p["tr"]["x"] == b and p["tr"]["atopen"]: close(p, p["tr"]["px"], b)
            else: keep.append(p)
        op = keep
        for p in op:
            if p["tr"]["t2"] == b: p["legs"].append((p["full"] * (1 - f1(p["tr"])), p["tr"]["e2"]))
        ref = np.where(np.isnan(o), lastpx, o)
        eq = cash + sum(val(p, ref[p["tr"]["j"]]) for p in op)
        cnow = rc + sum(val(p, ref[p["tr"]["j"]]) for p in op if p["tr"]["kind"] != "idle")
        nav *= max(1 + (cnow - cprev) / eqp, 1e-9); cprev = cnow; eqp = eq          # 추세를 뺀 수익률만 이어 붙인 값
        pka = max(pka, eq)
        if b >= hall and 1 - eq / pka >= cb_all:
            hall = b + cool * 6; pka = eq
            if halts is not None: halts.append(-b)
        judge = nav if core else eq if mtm_cb else cash
        peak = max(peak, judge)
        if b >= halt and 1 - judge / peak >= cb:
            halt = b + cool * 6; peak = judge
            if halts is not None: halts.append(b)
        if idx[b].hour == 0: d0 = eq; navd = nav
        ns = 0; dl = dloss and (1 - nav / navd if core_day else 1 - eq / d0) >= dloss; ok = b >= halt and b >= hall and not dl; oki = b >= hall and (ok or core)
        for t in by.get(b, []) if ok or oki else []:
            if not (oki if t["kind"] == "idle" else ok): continue
            if any(p["tr"]["j"] == t["j"] and (t.get("slot") is None or p["tr"].get("slot") in (None, t["slot"])) for p in op): continue   # slot: 추세를 여러 조각으로 나눌 때만
            if t["kind"] == "long" and t["t"] <= locked.get(t["j"], -1): continue
            if t["kind"] == "short" and ns >= short_cap: continue
            m = w[t["kind"]] * eq * t.get("mw", 1.0); full = m * t["lev"]
            if m <= 0 or sum(p["full"] for p in op) + full > max_gross * 4 * eq + 1e-12: continue
            if sum(p["m"] for p in op) + m > mcap * eq: continue
            legs = [(full * f1(t), t["e1"])]
            if t["t2"] == b: legs.append((full * (1 - f1(t)), t["e2"]))      # 산 봉 안에서 2차까지 닿은 경우(TOUCH)
            op.append(dict(tr=t, m=m, full=full, legs=legs, eq=eq)); ns += t["kind"] == "short"
            if t["kind"] == "long": locked[t["j"]] = t["lock"]
        worst = cash + sum(val(p, (h if p["tr"]["kind"] == "short" else l)[p["tr"]["j"]]
                               if not np.isnan(l[p["tr"]["j"]]) and p["tr"]["x"] != b else
                               (p["tr"]["px"] if p["tr"]["x"] == b else lastpx[p["tr"]["j"]])) for p in op)
        keep = []
        for p in op:
            if p["tr"]["x"] == b: close(p, p["tr"]["px"], b)
            else: keep.append(p)
        op = keep
        lastpx = np.where(np.isnan(c), lastpx, c)
        eqc.append(cash + sum(val(p, lastpx[p["tr"]["j"]]) for p in op)); eql.append(worst)
        if eqc[-1] <= 0: break
    ix = idx[i0:i0 + len(eqc)]
    return pd.Series(eqc, ix), pd.Series(eql, ix), got


def stats(ec, el):
    pk = ec.cummax(); d = ec.resample("D").last().ffill()
    v = d.values; y = np.array([v[i + 365] / v[i] for i in range(0, len(v) - 365, 15)])
    q = d.resample("YE").last(); yr = (q / q.shift(1).fillna(1) - 1) * 100
    yrs = len(d) / 365
    return dict(fin=ec.iloc[-1], cagr=(ec.iloc[-1] ** (1 / yrs) - 1) * 100, dd=(1 - ec / pk).max() * 100,
                ddl=(1 - el / pk).max() * 100, l1=(y < 1).mean() * 100 if len(y) else np.nan,
                med=(np.median(y) - 1) * 100 if len(y) else np.nan, yr={k.year: x for k, x in yr.items()})


def line(lab, X, T, **k):
    ec, el, got = run(X, T, **k); s = stats(ec, el)
    e2, l2, _ = run(X, T, start="2024-01-01", **k); s2 = stats(e2, l2)
    print(f"{lab:<30}{s['fin']:>7.1f}배 연{s['cagr']:>4.0f}% 낙폭{s['dd']:>3.0f}%(장중{s['ddl']:>3.0f}%) 1년손실{s['l1']:>3.0f}% "
          f"중간1년{s['med']:>+4.0f}% | 2024~ {s2['fin']:>5.2f}배 낙폭{s2['dd']:>3.0f}% | "
          + " ".join(f"{y%100}:{v:+.0f}" for y, v in s["yr"].items()), flush=True)
    return s, s2, got


if __name__ == "__main__":
    X = prepare(); T = longs(X) + shorts(X) + divs(X); TE = longs(X, True) + shorts(X) + divs(X)
    t = pd.DataFrame(T); print(t.groupby("kind").size().to_dict(), t[t.kind == "long"].why.value_counts().to_dict())
    line("숏 2건·차단기 실현기준", X, T, short_cap=9, mtm_cb=False)
    line("숏 1건·차단기 실현기준", X, T, short_cap=1, mtm_cb=False)
    line("+ 평가손익 차단기", X, T)
    line("+ 재시도", X, TE)
    s, s2, got = line("실거래와 같게(+하루 5%)", X, TE, dloss=.05)
    g = pd.DataFrame(got); g["pct"] = g["pl"] / g["eq"] * 100
    print(g.groupby("kind").agg(n=("pct", "size"), win=("pct", lambda x: (x > 0).mean() * 100), avg=("pct", "mean"), tot=("pct", "sum"), worst=("pct", "min")).round(2))
