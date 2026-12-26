'use client'
import { useState } from 'react'

const FREIGHT: Record<string, { carrier: string; p20: number; p40: number; p40h: number; valid: string; note: string }[]> = {
  SHA: [
    { carrier: 'COSCO', p20: 600, p40: 950, p40h: 1050, valid: '2027-01-31', note: 'BAF 포함' },
    { carrier: 'Evergreen', p20: 580, p40: 920, p40h: 1020, valid: '2027-01-31', note: 'BAF 포함' },
    { carrier: 'HMM', p20: 560, p40: 880, p40h: 980, valid: '2027-01-15', note: '' },
    { carrier: 'ONE', p20: 620, p40: 970, p40h: 1070, valid: '2027-01-31', note: 'THC 별도' },
  ],
  TAO: [
    { carrier: 'HMM', p20: 540, p40: 860, p40h: 960, valid: '2027-01-31', note: '' },
    { carrier: 'COSCO', p20: 560, p40: 880, p40h: 980, valid: '2027-01-31', note: 'BAF 포함' },
  ],
  LAX: [
    { carrier: 'Evergreen', p20: 1800, p40: 2800, p40h: 3100, valid: '2027-01-31', note: '' },
    { carrier: 'COSCO', p20: 1750, p40: 2750, p40h: 3050, valid: '2027-01-31', note: 'BAF 포함' },
  ],
  RTM: [
    { carrier: 'MSC', p20: 1600, p40: 2500, p40h: 2800, valid: '2027-01-31', note: '' },
  ],
}

const POD_OPTIONS = [
  { label: 'Shanghai', key: 'SHA' },
  { label: 'Qingdao', key: 'TAO' },
  { label: 'Los Angeles', key: 'LAX' },
  { label: 'Rotterdam', key: 'RTM' },
]

export default function FreightPage({ onGoSchedule }: { onGoSchedule: () => void }) {
  const [pod, setPod] = useState('')
  const [ctnType, setCtnType] = useState('40GP')
  const [results, setResults] = useState<typeof FREIGHT[string] | null>(null)
  const [schDate, setSchDate] = useState('2026-12-28')

  const search = () => {
    const key = POD_OPTIONS.find(o => o.label === pod)?.key || 'SHA'
    setResults(FREIGHT[key] || [])
  }

  const colKey = ctnType === '20GP' ? 'p20' : ctnType === '40HC' ? 'p40h' : 'p40'
  const minPrice = results ? Math.min(...results.map(r => r[colKey as keyof typeof r] as number)) : Infinity

  return (
    <div>
      <div className="bg-white border border-[var(--border)] rounded-2xl mb-4">
        <div className="px-4 py-3 border-b border-[var(--border)] flex items-center justify-between">
          <span className="text-[13px] font-bold">💰 구간별 운임 조회 (엑셀 연동)</span>
          <label className="px-3 py-1.5 bg-[var(--surface2)] border border-[var(--border)] rounded-lg text-[12px] font-medium cursor-pointer hover:border-blue-400 transition-colors">
            📎 엑셀 업로드
            <input type="file" accept=".xlsx,.xls,.csv" className="hidden" />
          </label>
        </div>
        <div className="p-4">
          <div className="grid grid-cols-4 gap-2.5 items-end">
            <div>
              <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">출발지</label>
              <select className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400">
                <option>인천</option><option>부산</option>
              </select>
            </div>
            <div>
              <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">도착지</label>
              <select value={pod} onChange={e => setPod(e.target.value)} className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400">
                <option value="">선택</option>
                {POD_OPTIONS.map(o => <option key={o.key} value={o.label}>{o.label}</option>)}
              </select>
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
      </div>

      {results === null ? (
        <div className="text-center py-16 text-[var(--fg3)]">
          <div className="text-5xl mb-3">💰</div>
          <div className="text-[14px] font-semibold text-[var(--fg2)]">구간을 선택 후 조회하거나 엑셀 파일을 업로드하세요</div>
          <div className="text-[12px] mt-1">선사별 운임 엑셀 → 업로드 시 자동으로 최신 데이터 반영</div>
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between mb-3">
            <span className="text-[13px] font-bold">인천 → {pod} 운임 ({ctnType})</span>
            <span className="text-[11px] text-[var(--fg3)]">📅 기준: 2026-12-26 · 엑셀 최신 데이터</span>
          </div>
          <div className="bg-white border border-[var(--border)] rounded-2xl overflow-hidden mb-3">
            <table className="w-full text-[13px] border-collapse">
              <thead>
                <tr className="bg-[var(--surface2)]">
                  {['선사', '20GP', '40GP', '40HC', '유효기간', '비고', ''].map(h => (
                    <th key={h} className="text-left text-[11px] font-semibold text-[var(--fg3)] uppercase tracking-wide px-4 py-3 border-b border-[var(--border)]">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {results.map(r => {
                  const price = r[colKey as keyof typeof r] as number
                  const best = price === minPrice
                  return (
                    <tr key={r.carrier} className={`border-b border-[var(--border)] last:border-none hover:bg-[var(--surface2)] ${best ? 'bg-blue-50/50' : ''}`}>
                      <td className="px-4 py-3 font-bold">
                        {r.carrier}
                        {best && <span className="ml-2 text-[9px] font-bold bg-blue-500 text-white px-1.5 py-0.5 rounded">최저가</span>}
                      </td>
                      <td className="px-4 py-3">${r.p20}</td>
                      <td className="px-4 py-3">${r.p40}</td>
                      <td className="px-4 py-3">${r.p40h}</td>
                      <td className="px-4 py-3 text-[var(--fg2)]">{r.valid}</td>
                      <td className="px-4 py-3 text-[var(--fg2)]">{r.note}</td>
                      <td className="px-4 py-3">
                        <button className="px-3 py-1 bg-[var(--surface2)] border border-[var(--border)] rounded-lg text-[12px] font-medium hover:border-blue-400 transition-colors">선택</button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <div className="bg-blue-50 rounded-xl px-4 py-3 text-[12px] text-blue-600 mb-3">
            💡 출항일자를 선택하면 해당 날짜 기준 최근 출항 스케줄로 바로 연결됩니다
          </div>
          <div className="flex gap-2.5 items-end">
            <div className="flex-1">
              <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">출항일자 선택</label>
              <input type="date" value={schDate} onChange={e => setSchDate(e.target.value)} className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-white outline-none focus:border-blue-400" />
            </div>
            <button onClick={onGoSchedule} className="px-4 py-2 bg-[var(--accent)] text-white rounded-lg text-[13px] font-semibold hover:brightness-110 transition whitespace-nowrap">
              📅 해당 스케줄 조회
            </button>
          </div>
        </>
      )}
    </div>
  )
}
