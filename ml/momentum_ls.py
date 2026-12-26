"""
ml/momentum_ls.py — 42종 횡단면 모멘텀/반전 롱숏(달러 중립) 주간 리밸런싱 (2026-12-01, 사용자 요청 "좋은 전략 찾아줘")
근거: Liu·Tsyvinski·Wu(시장·규모·모멘텀 3요인), Günther 외 2020(단기 반전). 롱온리 모멘텀(xs_momentum_module)은
2022 하락장 손실로 기각됐으니, 숏 다리로 시장을 상쇄하면 다른지 본다. 비용 = 교체된 비중 × 왕복 0.40%, 펀딩 반영.
결과:
  반전(하락주 롱·상승주 숏, 1~14일): 수수료 전부터 음수(주당 -0.1~-1.1%) → 우리 42종에선 단기 반전이 아니라 지속이 우세.
  모멘텀(상승주 롱·하락주 숏) 7·14·28·56일 × k 5·8: 학습(~2023) 주당 순 +0.4~+1.3% 이지만 검증(2024~) 8개 전부 음수
  (-0.04~-1.12%), 2026년 -26~-43%. 학습에서만 통하고 최근엔 깨진 전형. 기각.
"""
import warnings; warnings.filterwarnings("ignore")
import os,sys; sys.path.insert(0,"/home/user/caleb"); os.chdir("/home/user/caleb")
import pandas as pd, numpy as np
import ml.short_setups as SS
from bot.oversold import strategy as S
C={}
for s in S.SYMBOLS:
    d=SS.load_daily(s)
    if d is not None and len(d)>200: C[s]=d.set_index('dt')['close']
C=pd.DataFrame(C).sort_index(); C=C[C.index>="2018-01-01"]
F={}
for s in C.columns:
    p=f"data/funding/{s}_funding.csv.gz"
    if os.path.exists(p):
        x=pd.read_csv(p); x['t']=pd.to_datetime(x['datetime']); F[s]=x.set_index('t')['funding_rate'].resample('1D').sum()
F=pd.DataFrame(F).reindex(C.index).fillna(0.0001*3)   # 펀딩 없는 구간은 평균 수준 가정(롱이 냄)
def run(look,hold,k,leg_cost=0.004):
    idx=C.index; prevL,prevS=set(),set(); out=[]
    for i in range(look,len(idx)-hold,hold):
        past=C.iloc[i]/C.iloc[i-look]-1; fut=C.iloc[i+hold]/C.iloc[i]-1
        ok=past.notna()&fut.notna(); p,f=past[ok],fut[ok]
        if len(p)<2*k+4: continue
        L=set(p.nlargest(k).index); Sh=set(p.nsmallest(k).index)
        fund=F.iloc[i+1:i+hold+1].sum()
        g=np.mean([f[s]-fund.get(s,0) for s in L]) - np.mean([f[s]-fund.get(s,0) for s in Sh])  # 롱은 펀딩 냄, 숏은 받음
        turn=(len(L-prevL)+len(prevL-L)+len(Sh-prevS)+len(prevS-Sh))/(2*k)   # 0~2 (한쪽 기준 교체 비율 합)
        cost=turn*leg_cost/2*2/2  # 교체된 비중 × 왕복비용
        cost=(len(L^prevL)/k+len(Sh^prevS)/k)/2*leg_cost
        out.append((idx[i],g,cost)); prevL,prevS=L,Sh
    r=pd.DataFrame(out,columns=['t','g','c']).set_index('t'); r['n']=r.g-r.c
    return r
if __name__=="__main__":
    for look in (7,14,28,56):
        for k in (5,8):
            r=run(look,7,k)
            yr=r.n.groupby(r.index.year).apply(lambda v:(1+v/2).prod()-1)*100   # 두 다리 각 50% (총노출 1배)
            tr=r[r.index<"2024"].n.mean()*100; te=r[r.index>="2024"].n.mean()*100
            print(f"모멘텀 L/S {look}일 k={k}: 주당 총 {r.g.mean()*100:+.2f}% 비용 {r.c.mean()*100:.2f}% 순 {r.n.mean()*100:+.2f}% | ~2023 {tr:+.2f} 2024~ {te:+.2f} | 연도(총노출1배) {yr.round(0).astype(int).to_dict()}")
