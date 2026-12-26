"""
bot/oversold/compare_live.py — 실거래 체결이 백테스트와 얼마나 다른가 (2026-12-26, 사용자 요청)

읽기 전용이다. 주문·설정 변경 함수는 부르지 않는다. 거래소 체결 내역과 4시간봉만 읽는다.
  ① 수수료      체결 내역의 execFee ÷ 체결 금액
  ② 진입 미끄러짐  1차 매수 평균가 vs 백테스트가 산다고 가정한 가격(그 4시간봉 시가)
  ③ 실제 왕복 비용  같은 신호의 (백테스트 수익 − 실거래 수익·수수료 뺀 것). 백테스트 가정은 0.40%
  ④ 빠진 신호    백테스트엔 있는데 실거래가 안 산 것
매수 주문이 3건 이상인 거래(2026-12-05 중복 매수 사고)는 비교에서 뺀다. 펀딩비는 넣지 않는다.

    .venv/bin/python -m bot.oversold.compare_live                 # 최근 30일, 텔레그램으로도 보냄
    .venv/bin/python -m bot.oversold.compare_live --since 2026-12-01 --dry   # 화면에만
"""
from __future__ import annotations
import argparse
import os
import statistics as st
import sys
import time
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from bot.oversold import strategy as S

BAR = 4 * 3600 * 1000
ASSUMED = 0.40            # 백테스트가 가정한 왕복 비용(%)
KST = timezone(timedelta(hours=9))


def backtest_longs(bars: list) -> list:
    """bars: [(시작 ms, 시, 고, 저, 종)] 확정봉, 오래된 순. 실거래처럼 2차는 -5%에 닿으면 산다. 끝난 거래만."""
    c = [b[4] for b in bars]
    out, i, n = [], S.MA_PERIOD - 1, len(bars)
    while i < n - 1:
        ma = sum(c[i - S.MA_PERIOD + 1:i + 1]) / S.MA_PERIOD
        if (c[i] / ma - 1) * 100 > S.ENTRY_THRESH:
            i += 1
            continue
        e1 = bars[i + 1][1]
        avg, trig, two, done = e1, S.scale_in_trigger_price(e1), False, None
        for b in range(i + 1, min(i + 1 + S.HOLD_BARS, n)):
            t, o, h, l, _ = bars[b]
            if l <= S.stop_price(avg):
                done = (b, min(o, S.stop_price(avg)), "손절"); break
            tp = S.take_profit_price(c[:b], avg)
            if tp and h >= tp:
                done = (b, max(o, tp), "익절"); break
            if not two and l <= trig:
                avg, two = S.blended_entry(e1, S.SCALE_IN_FIRST_FRAC / e1, min(o, trig), (1 - S.SCALE_IN_FIRST_FRAC) / min(o, trig)), True
        if done is None and i + 1 + S.HOLD_BARS < n:
            done = (i + 1 + S.HOLD_BARS, bars[i + 1 + S.HOLD_BARS][1], "시간")
        if done is None:
            out.append(dict(t=bars[i + 1][0], open=e1, avg=avg, x=None, px=None, why="보유 중", ret=None))
            break
        b, px, why = done
        out.append(dict(t=bars[i + 1][0], open=e1, avg=avg, x=bars[b][0], px=px, why=why, ret=(px / avg - 1) * 100))
        i = b + 1
    return out


def live_longs(rows: list) -> dict:
    """체결 내역 → 종목별 롱 거래(0에서 시작해 0으로 끝난 것). 조회 시작 전에 연 포지션과 숏은 버린다."""
    by = {}
    for r in rows:
        by.setdefault(r["symbol"], []).append(r)
    out = {}
    for sym, rs in by.items():
        cur = None
        for r in sorted(rs, key=lambda r: int(r["execTime"])):
            q, px, fee, closed = (float(r.get(k) or 0) for k in ("execQty", "execPrice", "execFee", "closedSize"))
            ts, buy = int(r["execTime"]), r["side"] == "Buy"
            opened = q - closed
            if buy and opened > 1e-12:
                if cur is None:
                    cur = dict(t=ts, qin=0.0, vin=0.0, qout=0.0, vout=0.0, fee=0.0, buys={}, x=None)
                    out.setdefault(sym, []).append(cur)
                cur["qin"] += opened; cur["vin"] += opened * px; cur["fee"] += fee * opened / q
                o = cur["buys"].setdefault(r.get("orderId") or ts, [0.0, 0.0]); o[0] += opened; o[1] += opened * px
            elif not buy and closed > 1e-12 and cur is not None:
                cur["qout"] += closed; cur["vout"] += closed * px; cur["fee"] += fee * closed / q; cur["x"] = ts
                if cur["qout"] >= cur["qin"] * (1 - 1e-6):
                    cur["closed"] = True; cur = None
    return out


def compare(rows: list, bars_by: dict, since: int) -> dict:
    live = live_longs(rows)
    fee = sum(float(r.get("execFee") or 0) for r in rows)
    val = sum(float(r["execQty"]) * float(r["execPrice"]) for r in rows)
    res = dict(fee=fee / val * 100 if val else None, n_exec=len(rows), pairs=[], slip=[], odd=[], missed=[], extra=[], open=0)
    for sym, bars in bars_by.items():
        bt = [b for b in backtest_longs(bars) if b["t"] >= since]
        used = set()
        for t in live.get(sym, []):
            if t["t"] < since:
                continue
            m = next((k for k, b in enumerate(bt) if k not in used and abs(t["t"] // BAR * BAR - b["t"]) <= BAR), None)
            if m is not None:
                used.add(m)
            if len(t["buys"]) >= 3:
                res["odd"].append(sym); continue
            if m is None:
                res["extra"].append(sym); continue
            b = bt[m]
            q, v = next(iter(t["buys"].values()))
            if t["t"] // BAR * BAR == b["t"]:
                res["slip"].append((v / q / b["open"] - 1) * 100)
            if not t.get("closed") or b["ret"] is None:
                res["open"] += 1; continue
            gross = (t["vout"] / t["qout"]) / (t["vin"] / t["qin"]) * 100 - 100
            net = gross - t["fee"] / t["vin"] * 100
            res["pairs"].append(dict(sym=sym, live=net, bt=b["ret"], cost=b["ret"] - net, usd=t["vin"], why=b["why"],
                                     same=abs(t["x"] // BAR * BAR - b["x"]) <= BAR))
        res["missed"] += [sym for k, b in enumerate(bt) if k not in used]
    return res


def report(r: dict, since: int) -> str:
    L = [f"🔬 실거래 vs 백테스트 ({datetime.fromtimestamp(since / 1000, KST):%m/%d} 이후 과매도 롱)"]
    if r["fee"] is not None:
        L.append(f"수수료: 한 번 {r['fee']:.3f}% · 왕복 약 {r['fee'] * 2:.2f}% (모든 체결 {r['n_exec']}건)")
    if r["slip"]:
        L.append(f"진입 미끄러짐: 중간 {st.median(r['slip']):+.2f}% · 평균 {st.mean(r['slip']):+.2f}% ({len(r['slip'])}건, +면 비싸게 삼)")
    P = r["pairs"]
    if P:
        w = sum(p["usd"] for p in P)
        L += [f"짝지은 거래 {len(P)}건 — 실거래 평균 {st.mean(p['live'] for p in P):+.2f}% · 백테스트(비용 빼기 전) {st.mean(p['bt'] for p in P):+.2f}%",
              f"실제 왕복 비용: 중간 {st.median(p['cost'] for p in P):.2f}% · 평균 {st.mean(p['cost'] for p in P):.2f}% · "
              f"금액 가중 {sum(p['cost'] * p['usd'] for p in P) / w:.2f}% (가정 {ASSUMED:.2f}%)"]
        same = [p["cost"] for p in P if p["same"]]
        L.append(f"  청산 시점이 같은 {len(same)}건만: 중간 {st.median(same):.2f}%" if same else "  청산 시점이 같은 거래 없음")
        far = sorted(P, key=lambda p: -abs(p["cost"] - ASSUMED))[:6]
        L.append("차이 큰 거래(실거래/백테스트): " + ", ".join(f"{p['sym'][:-4]} {p['live']:+.1f}/{p['bt']:+.1f}%" for p in far))
        if len(P) < 20:
            L.append("⚠️ 20건 미만이라 아직 결론 내기 이르다")
    else:
        L.append("비교할 수 있는 끝난 거래가 없다")
    nm = lambda x: ", ".join(s[:-4] for s in x[:15]) + (" 외" if len(x) > 15 else "")
    if r["odd"]: L.append(f"뺀 거래(매수 3건 이상 = 중복 매수) {len(r['odd'])}건: {nm(r['odd'])}")
    if r["missed"]: L.append(f"백테스트엔 있는데 실거래가 안 산 신호 {len(r['missed'])}건: {nm(r['missed'])}")
    if r["extra"]: L.append(f"백테스트에 없는 롱(다이버전스·재매수 등) {len(r['extra'])}건: {nm(r['extra'])}")
    if r["open"]: L.append(f"아직 안 끝난 거래 {r['open']}건은 뺐다")
    L.append("※ 펀딩비 제외")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", help="이 날짜(UTC)부터, 예: 2026-12-01. 기본 30일 전")
    ap.add_argument("--dry", action="store_true", help="텔레그램으로 보내지 않고 화면에만")
    a = ap.parse_args()
    from bot.oversold import executor as E, monitor as M
    E.load_env()
    now = int(time.time() * 1000)
    since = (int(datetime.strptime(a.since, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
             if a.since else now - 30 * 86400_000)
    ex = E.Exchange(live=True)
    rows = [r for r in ex.executions(since, now) if r["symbol"] in S.SYMBOLS]
    bars = {}
    need = min(1000, (now - since) // BAR + S.MA_PERIOD + S.HOLD_BARS + 5)
    for sym in S.SYMBOLS:
        try:
            k = ex.klines(sym, limit=int(need))
        except Exception as e:
            print(f"{sym} 봉 조회 실패: {type(e).__name__}"); continue
        bars[sym] = [tuple([int(x[0])] + [float(v) for v in x[1:5]]) for x in k if int(x[0]) + BAR <= now]
    text = report(compare(rows, bars, since), since)
    print(text)
    if not a.dry:
        M.send(text)


if __name__ == "__main__":
    main()
