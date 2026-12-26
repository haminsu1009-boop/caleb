'use client'
import { useState } from 'react'

const SCHEDULES: Record<string, { vessel: string; carrier: string; color: string; etd: string; eta: string; transit: string; p20: number; p40: number }[]> = {
  SHA: [
    { vessel: 'COSCO SHIPPING ARIES', carrier: 'COSCO', color: '#E31837', etd: '12/27', eta: '12/31', transit: '4일', p20: 600, p40: 950 },
    { vessel: 'EVER GOODS', carrier: 'Evergreen', color: '#007A3D', etd: '12/28', eta: '01/01', transit: '4일', p20: 580, p40: 900 },
    { vessel: 'HMM BLESSING', carrier: 'HMM', color: '#003A88', etd: '12/29', eta: '01/02', transit: '4일', p20: 560, p40: 880 },
    { vessel: 'ONE COSMOS', carrier: 'ONE', color: '#E60012', etd: '12/30', eta: '01/03', transit: '4일', p20: 620, p40: 970 },
  ],
  TAO: [
    { vessel: 'HMM PROMISE', carrier: 'HMM', color: '#003A88', etd: '12/27', eta: '12/31', transit: '4일', p20: 540, p40: 860 },
    { vessel: 'COSCO UNIVERSE', carrier: 'COSCO', color: '#E31837', etd: '12/28', eta: '01/01', transit: '4일', p20: 560, p40: 880 },
  ],
  LAX: [
    { vessel: 'EVER GIFT', carrier: 'Evergreen', color: '#007A3D', etd: '12/28', eta: '01/14', transit: '17일', p20: 1800, p40: 2800 },
    { vessel: 'COSCO PRIDE', carrier: 'COSCO', color: '#E31837', etd: '12/30', eta: '01/16', transit: '17일', p20: 1750, p40: 2750 },
  ],
  RTM: [
    { vessel: 'MSC DIANA', carrier: 'MSC', color: '#F7901E', etd: '12/27', eta: '01/15', transit: '19일', p20: 1600, p40: 2500 },
  ],
}

const POD_OPTIONS = [
  { label: 'Shanghai (SHA)', key: 'SHA' },
  { label: 'Qingdao (TAO)', key: 'TAO' },
  { label: 'Los Angeles (LAX)', key: 'LAX' },
  { label: 'Rotterdam (RTM)', key: 'RTM' },
]

export default function SchedulePage() {
  const [pol, setPol] = useState('인천 (ICN)')
  const [pod, setPod] = useState('')
  const [ctnType, setCtnType] = useState('40GP')
  const [results, setResults] = useState<typeof SCHEDULES[string] | null>(null)

  const search = () => {
    const key = POD_OPTIONS.find(o => o.label === pod)?.key || 'SHA'
    setResults(SCHEDULES[key] || [])
  }

  return (
    <div>
      {/* Search */}
      <div className="bg-white border border-[var(--border)] rounded-2xl p-4 mb-4">
        <div className="grid grid-cols-5 gap-2.5 items-end">
          <div>
            <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">출발지 (POL)</label>
            <select value={pol} onChange={e => setPol(e.target.value)} className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400">
              {['인천 (ICN)', '부산 (PUS)', '평택 (PTK)'].map(o => <option key={o}>{o}</option>)}
            </select>
          </div>
          <div>
            <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">도착지 (POD)</label>
            <select value={pod} onChange={e => setPod(e.target.value)} className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400">
              <option value="">선택하세요</option>
              {POD_OPTIONS.map(o => <option key={o.key}>{o.label}</option>)}
            </select>
          </div>
          <div>
            <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">출항일 이후</label>
            <input type="date" defaultValue="2026-12-26" className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400" />
          </div>
          <div>
            <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">컨테이너</label>
            <select value={ctnType} onChange={e => setCtnType(e.target.value)} className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400">
              {['20GP', '40GP', '40HC'].map(o => <option key={o}>{o}</option>)}
            </select>
          </div>
          <button onClick={search} className="bg-[var(--accent)] text-white rounded-lg py-2 text-[13px] font-semibold hover:brightness-110 transition">
            조회
          </button>
        </div>
      </div>

      {results === null ? (
        <div className="text-center py-16 text-[var(--fg3)]">
          <div className="text-5xl mb-3">🗓️</div>
          <div className="text-[14px] font-semibold text-[var(--fg2)]">출발지, 도착지, 날짜를 선택 후 조회하세요</div>
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between mb-3">
            <span className="text-[13px] font-bold">{pol} → {pod} FCL 스케줄</span>
            <span className="text-[12px] text-[var(--fg2)]">{results.length}개 스케줄</span>
          </div>
          <div className="flex flex-col gap-2.5">
            {results.map((r, i) => (
              <div key={r.vessel} className="bg-white border border-[var(--border)] rounded-xl px-4 py-3.5 flex items-center gap-3.5 hover:border-blue-400 hover:shadow-sm transition-all cursor-pointer">
                <div className="w-9 h-9 rounded-lg flex items-center justify-center text-[11px] font-black text-white flex-shrink-0" style={{ background: r.color }}>
                  {r.carrier.substring(0, 3)}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="font-bold text-[14px]">{r.vessel}</div>
                  <div className="text-[11px] text-[var(--fg2)]">{r.carrier} · {pol.split(' ')[0]} → {pod.split(' ')[0]}</div>
                </div>
                <div className="flex gap-5 items-center">
                  <div className="text-center">
                    <div className="text-[10px] font-semibold text-[var(--fg3)] uppercase">ETD</div>
                    <div className="text-[14px] font-bold">{r.etd}</div>
                  </div>
                  <div className="text-[var(--fg3)]">→</div>
                  <div className="text-center">
                    <div className="text-[10px] font-semibold text-[var(--fg3)] uppercase">ETA</div>
                    <div className="text-[14px] font-bold">{r.eta}</div>
                  </div>
                </div>
                <span className="bg-blue-50 text-blue-600 text-[11px] font-semibold px-2.5 py-1 rounded-full whitespace-nowrap">🕐 {r.transit}</span>
                <div className="text-right">
                  <div className="text-[16px] font-bold">${ctnType === '20GP' ? r.p20 : r.p40}</div>
                  <div className="text-[11px] text-[var(--fg2)]">{ctnType} 기준</div>
                </div>
                {i === 0 && <span className="bg-green-50 text-green-700 text-[11px] font-bold px-2.5 py-1 rounded-full whitespace-nowrap">⚡ 최속</span>}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
