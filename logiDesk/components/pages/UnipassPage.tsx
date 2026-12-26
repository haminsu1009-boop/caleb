'use client'
import { useState } from 'react'

const SAMPLE_BLS = [
  { blNo: 'HTPE26002190', location: '인천공항 · 한국공항(주)', date: '12/24 11:42', status: '반출신고', statusClass: 'bg-green-50 text-green-700', interval: '10분' },
  { blNo: 'PSHA26005431', location: '인천세관', date: '12/26 09:15', status: '물품검사', statusClass: 'bg-amber-50 text-amber-700', interval: '5분' },
  { blNo: 'ABCD26001234', location: '부산항', date: '12/25 14:30', status: '수입신고', statusClass: 'bg-blue-50 text-blue-700', interval: '10분' },
  { blNo: 'XYZE26009988', location: '평택항', date: '12/23 16:00', status: '수입신고수리', statusClass: 'bg-green-50 text-green-700', interval: '30분' },
  { blNo: 'MNOP26007761', location: '인천공항', date: '12/26 08:00', status: '반송', statusClass: 'bg-red-50 text-red-700', interval: '10분' },
]

export default function UnipassPage() {
  const [blInput, setBlInput] = useState('')
  const [interval, setInterval] = useState('10')
  const [bls, setBls] = useState(SAMPLE_BLS)
  const [search, setSearch] = useState('')

  const handleAdd = () => {
    const lines = blInput.split(/\n/).map(l => l.trim()).filter(Boolean)
    lines.forEach(blNo => {
      if (!bls.find(b => b.blNo === blNo)) {
        setBls(prev => [...prev, { blNo, location: '조회 중...', date: new Date().toLocaleString('ko'), status: '추적 시작', statusClass: 'bg-blue-50 text-blue-700', interval: interval + '분' }])
      }
    })
    setBlInput('')
  }

  const filtered = bls.filter(b => b.blNo.includes(search.toUpperCase()))

  return (
    <div className="flex gap-3.5 h-[calc(100vh-94px)]">
      {/* Sidebar */}
      <div className="w-64 min-w-64 flex flex-col gap-2.5 overflow-y-auto">
        {/* Add BL */}
        <div className="bg-white border border-[var(--border)] rounded-2xl">
          <div className="px-4 py-3 border-b border-[var(--border)]">
            <span className="text-[13px] font-bold">BL 추가</span>
          </div>
          <div className="p-4 flex flex-col gap-2">
            {/* Dropzone */}
            <div className="border-2 border-dashed border-[var(--border)] rounded-xl p-3 flex items-center gap-2.5 cursor-pointer bg-gradient-to-br from-blue-50 to-indigo-50 hover:border-blue-400 transition-colors">
              <div className="w-8 h-8 min-w-8 bg-gradient-to-br from-blue-500 to-indigo-600 rounded-lg flex items-center justify-center">
                <svg width="16" height="16" fill="none" viewBox="0 0 24 24"><path d="M4 16l4-4 4 4 4-6 4 6" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/><rect x="3" y="3" width="18" height="18" rx="3" stroke="#fff" strokeWidth="2"/></svg>
              </div>
              <div>
                <div className="text-[12px] font-bold text-slate-700">이미지 드롭 / Ctrl+V</div>
                <div className="text-[10px] text-slate-400">이미지·PDF·Word·Excel</div>
              </div>
            </div>
            <label className="text-[11px] text-[var(--fg2)]">BL 번호 직접 입력</label>
            <textarea
              value={blInput}
              onChange={e => setBlInput(e.target.value)}
              placeholder={'HTPE26002190\nPSHA26005431'}
              className="w-full h-16 border border-[var(--border)] rounded-lg px-3 py-2 text-[13px] font-mono bg-[var(--surface2)] text-[var(--fg)] resize-none outline-none focus:border-blue-400"
            />
            <div className="flex gap-2">
              <select
                value={interval}
                onChange={e => setInterval(e.target.value)}
                className="px-2 py-1.5 border border-[var(--border)] rounded-lg text-[12px] bg-[var(--surface2)] text-[var(--fg)] outline-none"
              >
                <option value="5">5분마다</option>
                <option value="10">10분마다</option>
                <option value="30">30분마다</option>
              </select>
              <button onClick={handleAdd} className="flex-1 bg-[var(--accent)] text-white rounded-lg text-[12px] font-semibold hover:brightness-110 transition">
                추가
              </button>
            </div>
          </div>
        </div>

        {/* Notifications */}
        <div className="bg-white border border-[var(--border)] rounded-2xl">
          <div className="px-4 py-3 border-b border-[var(--border)]">
            <span className="text-[13px] font-bold">알림 채널</span>
          </div>
          <div className="p-4 flex flex-col divide-y divide-[var(--border)]">
            {[['✈️ 텔레그램', true], ['💬 카카오톡', true], ['🎮 디스코드', true]].map(([label, on]) => (
              <div key={label as string} className="flex items-center justify-between py-2 first:pt-0 last:pb-0">
                <span className="text-[13px] font-medium">{label as string}</span>
                <div className={`w-9 h-5 rounded-full cursor-pointer relative transition-colors ${on ? 'bg-blue-500' : 'bg-gray-200'}`}>
                  <div className={`absolute w-4 h-4 bg-white rounded-full top-0.5 shadow transition-all ${on ? 'left-4' : 'left-0.5'}`} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* BL List */}
      <div className="flex-1 flex flex-col overflow-hidden">
        <div className="flex gap-2 mb-3">
          <input
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="🔍  BL번호 검색..."
            className="flex-1 px-3 py-2 border border-[var(--border)] rounded-xl text-[13px] bg-white outline-none focus:border-blue-400"
          />
          <button className="px-3 py-2 bg-[var(--accent)] text-white rounded-xl text-[12px] font-semibold hover:brightness-110 transition">
            전체 조회
          </button>
        </div>
        <div className="flex-1 overflow-y-auto flex flex-col gap-2">
          {filtered.map((b) => (
            <div key={b.blNo} className="bg-white border border-[var(--border)] rounded-xl px-4 py-3 flex items-center gap-3 hover:border-blue-400 hover:shadow-sm transition-all group">
              <div className="flex-1 min-w-0">
                <div className="font-bold text-[13px] text-[var(--fg)]">{b.blNo}</div>
                <div className="text-[11px] text-[var(--fg2)]">{b.location} · {b.date}</div>
              </div>
              <span className={`text-[11px] font-semibold px-2.5 py-1 rounded-full whitespace-nowrap ${b.statusClass}`}>{b.status}</span>
              <span className="text-[10px] font-semibold bg-blue-50 text-blue-600 px-2 py-0.5 rounded-lg whitespace-nowrap">{b.interval}</span>
              <div className="flex gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                <button className="w-7 h-7 rounded-lg border border-[var(--border)] bg-[var(--surface2)] flex items-center justify-center text-xs hover:border-blue-400 transition-colors">🔍</button>
                <button onClick={() => setBls(prev => prev.filter(x => x.blNo !== b.blNo))} className="w-7 h-7 rounded-lg border border-[var(--border)] bg-[var(--surface2)] flex items-center justify-center text-xs hover:border-red-400 transition-colors">🗑</button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
