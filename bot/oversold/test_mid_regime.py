"""
bot/oversold/test_mid_regime.py — 횡보·약상승(BTC 60일 -5~+10%) 새 롱 2배 (2026-12-01)

    python -m bot.oversold.test_mid_regime
"""
from __future__ import annotations
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import pandas as pd
from bot.oversold import executor as E
from bot.oversold import regime as R

FAILS = []


def check(name, ok, detail=""):
    print(f"  {'✅' if ok else '❌'} {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILS.append(name)


class FakeEx:
    live = False

    def __init__(self, r60):
        self.r60 = r60

    def daily(self, sym, limit=70):
        n = R.AUTO_BEAR_N + 5
        c = [100.0] * n
        c[-1] = 100.0 * (1 + self.r60 / 100)
        return pd.DataFrame({"close": c})


def trader(r60, bear_lev=2.0):
    E.STATE_PATH = os.path.join(tempfile.mkdtemp(), "state.json")
    sent = []
    E.notify = lambda t: sent.append(t)
    cfg = E.Config()
    cfg.leverage = 4.0
    cfg.bear_leverage = bear_lev
    tr = E.Trader(FakeEx(r60), cfg)
    return tr, sent


def main():
    print("① 구간 판정")
    for v, want in ((-5.0, False), (-4.99, True), (0, True), (10.0, True), (10.01, False), (-20, False), (30, False),
                    (None, False), (float("nan"), False)):
        check(f"r60={v} → {want}", R.mid_regime(v) == want)

    print("② 봇 배율")
    for r60, want, nm in ((2.0, 2.0, "횡보 2%"), (8.0, 2.0, "약상승 8%"), (25.0, 4.0, "강세 25%"), (-12.0, 4.0, "약세 -12%(폭락장 꺼짐)")):
        tr, sent = trader(r60)
        bear = tr._update_auto_bear()
        lev, mid = tr._long_leverage(bear, False)
        check(f"{nm}: 새 롱 {want:g}배", lev == want, f"{lev}배, 폭락장 {bear}, 횡보 {mid}")
    tr, _ = trader(-20.0)
    bear = tr._update_auto_bear()
    check("폭락장(-20%)은 그대로 2배", tr._long_leverage(bear, False)[0] == 2.0 and bear)
    tr, _ = trader(25.0)
    check("강세장이라도 급락 창이면 2배", tr._long_leverage(False, True)[0] == 2.0)
    tr, _ = trader(2.0, bear_lev=0)
    tr._update_auto_bear()
    check("낮은 배율 기능을 꺼 두면(bear_leverage=0) 4배", tr._long_leverage(False, False)[0] == tr.cfg.leverage)

    print("③ 알림")
    tr, sent = trader(25.0)
    tr._update_auto_bear()
    tr.st["auto_bear"]["day"] = ""
    tr.ex.r60 = 3.0
    tr._update_auto_bear()
    check("강세→횡보로 들어가면 알림", any("횡보·약상승 구간 (" in t for t in sent), str(sent))
    tr.st["auto_bear"]["day"] = ""
    tr.ex.r60 = 15.0
    tr._update_auto_bear()
    check("횡보→약상승 밖으로 나가면 알림", any("벗어남" in t for t in sent), str(sent))

    print()
    print("전부 통과" if not FAILS else f"실패 {len(FAILS)}건: {FAILS}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
