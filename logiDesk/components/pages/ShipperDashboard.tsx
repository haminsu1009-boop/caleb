'use client'

const SHIPMENTS = [
  {
    blNo: 'HTPE26002190', vessel: 'COSCO SHIPPING ARIES', ctn: '20GP × 1',
    status: '반출 완료', statusClass: 'bg-green-50 text-green-700',
    steps: ['선적', '출항', '입항', '수입신고', '수리', '반출'], current: 6,
    dates: [{ k: 'ETD', v: '12/20 (SHA)' }, { k: 'ETA', v: '12/24 (ICN)' }, { k: '수입신고', v: '12/24' }, { k: '반출', v: '12/24' }],
  },
  {
    blNo: 'PSHA26005431', vessel: 'COSCO SHIPPING ARIES', ctn: '40HC × 2',
    status: '물품검사 중', statusClass: 'bg-amber-50 text-amber-700',
    steps: ['선적', '출항', '입항', '검사 중', '수리', '반출'], current: 4,
    dates: [{ k: 'ETD', v: '12/22 (SHA)' }, { k: 'ETA', v: '12/26 (ICN)' }, { k: '검사 시작', v: '12/26' }, { k: '예상 완료', v: '미정' }],
  },
  {
    blNo: 'MNOP26007761', vessel: 'HMM PROMISE', ctn: '40GP × 1',
    status: '해상 운송 중', statusClass: 'bg-blue-50 text-blue-700',
    steps: ['선적', '운항 중', '입항', '수입신고', '수리', '반출'], current: 2,
    dates: [{ k: 'ETD', v: '12/25 (QIN)' }, { k: 'ETA', v: '12/31 (ICN)' }, { k: '입항 예정', v: '12/31' }, { k: '통관 예정', v: '미정' }],
  },
]

const stepIcons = ['📦', '🚢', '⚓', '🔍', '✅', '🏭']

export default function ShipperDashboard() {
  return (
    <div>
      {/* Header */}
      <div className="bg-gradient-to-br from-[#0F1623] to-[#1A2235] rounded-2xl p-5 mb-4">
        <div className="flex items-start justify-between mb-4">
          <div>
            <div className="font-display font-bold text-[18px] text-white mb-1">📍 화물 현황 대시보드</div>
            <div className="text-[12px] text-white/60">화주 전용 · 실시간 화물 위치 및 통관 현황</div>
          </div>
          <button className="px-3 py-1.5 bg-white/10 border border-white/20 text-white text-[12px] rounded-lg hover:bg-white/20 transition-colors">
            🔗 링크 공유
          </button>
        </div>
        <div className="grid grid-cols-4 gap-2.5">
          {[['진행 중', '3'], ['해상 운송 중', '1'], ['통관 진행', '1'], ['완료', '1']].map(([label, val]) => (
            <div key={label} className="bg-white/[0.08] rounded-xl p-3">
              <div className="text-[11px] text-white/50 mb-1">{label}</div>
              <div className="text-[22px] font-bold font-display text-white">{val}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Shipments */}
      <div className="text-[13px] font-bold mb-3">📦 화물 상세 현황</div>
      <div className="flex flex-col gap-3">
        {SHIPMENTS.map((s) => (
          <div key={s.blNo} className="bg-white border border-[var(--border)] rounded-2xl p-4">
            <div className="flex items-center justify-between mb-4">
              <div>
                <div className="font-bold text-[15px]">{s.blNo}</div>
                <div className="text-[12px] text-[var(--fg2)]">{s.vessel} · {s.ctn}</div>
              </div>
              <span className={`text-[11px] font-semibold px-3 py-1 rounded-full ${s.statusClass}`}>{s.status}</span>
            </div>

            {/* Timeline */}
            <div className="flex items-center mb-4">
              {s.steps.map((step, i) => {
                const done = i < s.current
                const active = i === s.current - 1
                const isLast = i === s.steps.length - 1
                return (
                  <div key={step} className="flex-1 flex flex-col items-center relative">
                    {!isLast && (
                      <div className={`absolute top-3.5 left-1/2 right-[-50%] h-0.5 ${done ? 'bg-blue-500' : 'bg-[var(--border)]'}`} />
                    )}
                    <div className={`w-7 h-7 rounded-full flex items-center justify-center text-xs border-2 relative z-10
                      ${done ? 'bg-blue-500 border-blue-500 text-white' : active ? 'bg-white border-blue-500 text-blue-500' : 'bg-[var(--surface2)] border-[var(--border)] text-[var(--fg3)]'}`}>
                      {done ? '✓' : stepIcons[i]}
                    </div>
                    <div className={`text-[10px] mt-1.5 font-medium text-center
                      ${done || active ? 'text-blue-600 font-semibold' : 'text-[var(--fg3)]'}`}>
                      {step}
                    </div>
                  </div>
                )
              })}
            </div>

            {/* Map placeholder for in-transit */}
            {s.current <= 2 && (
              <div className="bg-gradient-to-br from-blue-50 to-indigo-50 border border-[var(--border)] rounded-xl h-28 flex items-center justify-center mb-3 relative overflow-hidden">
                <div className="text-[12px] text-[var(--fg2)] z-10">🗺 운항 중 (ETA: {s.dates[1].v})</div>
                <div className="absolute text-2xl animate-bounce" style={{ left: '45%', top: '35%' }}>🚢</div>
              </div>
            )}

            {/* Dates */}
            <div className="grid grid-cols-4 gap-2 text-[12px]">
              {s.dates.map(({ k, v }) => (
                <div key={k}>
                  <div className="text-[var(--fg3)]">{k}</div>
                  <div className={`font-semibold ${v === '미정' ? 'text-amber-600' : ''}`}>{v}</div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
