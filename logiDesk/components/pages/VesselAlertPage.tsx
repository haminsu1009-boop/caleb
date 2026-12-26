'use client'
import { useState } from 'react'

export default function VesselAlertPage() {
  const [to, setTo] = useState('(주)한국무역 담당자')
  const [vessel, setVessel] = useState('COSCO SHIPPING ARIES')
  const [type, setType] = useState('ETA 지연')
  const [oldDate, setOldDate] = useState('2026-12-28')
  const [newDate, setNewDate] = useState('2026-12-30')
  const [msg, setMsg] = useState('')

  const genMessage = () => {
    setMsg(`안녕하세요, ${to} 담당자님\n\n아래와 같이 ${vessel} 모선 스케줄 변동 사항을 안내드립니다.\n\n━━━━━━━━━━━━━━━━━━━━\n■ 모선명  : ${vessel}\n■ 변동 내용: ${type}\n■ 기존 일자: ${oldDate}\n■ 변경 일자: ${newDate}\n━━━━━━━━━━━━━━━━━━━━\n\n일정에 차질이 없으시도록 미리 안내드립니다.\n문의 사항이 있으시면 언제든지 연락 주시기 바랍니다.\n\n감사합니다.`)
  }

  const copy = () => navigator.clipboard?.writeText(msg)

  return (
    <div>
      <div className="grid grid-cols-2 gap-4 mb-4">
        {/* Alerts */}
        <div>
          <div className="text-[13px] font-bold mb-3">🔔 스케줄 변동 알림</div>
          <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 mb-3">
            <div className="flex items-center gap-2 mb-2">
              <span className="text-base">⚠️</span>
              <span className="text-[13px] font-bold text-amber-700">ETA 변동 감지 — COSCO SHIPPING ARIES</span>
            </div>
            <div className="flex gap-4 text-[12px]">
              <div><div className="text-[10px] font-semibold text-[var(--fg3)]">기존 ETA</div><div className="line-through text-[var(--fg3)]">2026-12-28</div></div>
              <div className="text-[18px] text-[var(--fg3)]">→</div>
              <div><div className="text-[10px] font-semibold text-[var(--fg3)]">변경 ETA</div><div className="font-bold text-green-600">2026-12-30</div></div>
              <div className="ml-auto"><span className="bg-amber-100 text-amber-700 text-[11px] font-semibold px-2 py-0.5 rounded-full">+2일 지연</span></div>
            </div>
            <div className="mt-2 text-[11px] text-[var(--fg2)]">📦 연관 BL: HTPE26002190, PSHA26005431</div>
          </div>
          <div className="bg-blue-50 border border-blue-200 rounded-xl p-4">
            <div className="flex items-center gap-2 mb-2">
              <span className="text-base">✅</span>
              <span className="text-[13px] font-bold text-blue-700">ETD 변동 — HMM PROMISE</span>
            </div>
            <div className="flex gap-4 text-[12px]">
              <div><div className="text-[10px] font-semibold text-[var(--fg3)]">기존 ETD</div><div className="line-through text-[var(--fg3)]">2026-12-29</div></div>
              <div className="text-[18px] text-[var(--fg3)]">→</div>
              <div><div className="text-[10px] font-semibold text-[var(--fg3)]">변경 ETD</div><div className="font-bold text-green-600">2026-12-27</div></div>
              <div className="ml-auto"><span className="bg-blue-100 text-blue-700 text-[11px] font-semibold px-2 py-0.5 rounded-full">-2일 앞당겨짐</span></div>
            </div>
          </div>
        </div>

        {/* Message generator */}
        <div>
          <div className="text-[13px] font-bold mb-3">✉️ 화주 통보 메시지 자동 생성</div>
          <div className="bg-white border border-[var(--border)] rounded-2xl p-4 flex flex-col gap-2.5">
            {[
              { label: '수신자 (화주)', value: to, setter: setTo },
              { label: '모선명', value: vessel, setter: setVessel },
            ].map(({ label, value, setter }) => (
              <div key={label}>
                <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">{label}</label>
                <input value={value} onChange={e => setter(e.target.value)} className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400" />
              </div>
            ))}
            <div>
              <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">변동 내용</label>
              <select value={type} onChange={e => setType(e.target.value)} className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none">
                {['ETA 지연', 'ETA 앞당겨짐', 'ETD 변경', '항차 취소'].map(o => <option key={o}>{o}</option>)}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              {[['기존 일자', oldDate, setOldDate], ['변경 일자', newDate, setNewDate]].map(([label, value, setter]) => (
                <div key={label as string}>
                  <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">{label as string}</label>
                  <input type="date" value={value as string} onChange={e => (setter as (v: string) => void)(e.target.value)}
                    className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400" />
                </div>
              ))}
            </div>
            <button onClick={genMessage} className="w-full bg-[var(--accent)] text-white rounded-lg py-2 text-[13px] font-semibold hover:brightness-110 transition">
              메시지 생성
            </button>
            <pre className="bg-[var(--surface2)] border border-[var(--border)] rounded-xl p-3 text-[12px] leading-relaxed text-[var(--fg2)] whitespace-pre-wrap font-sans min-h-[80px]">
              {msg || '버튼을 눌러 메시지를 자동 생성하세요'}
            </pre>
            <button onClick={copy} className="w-full bg-[var(--surface2)] border border-[var(--border)] rounded-lg py-1.5 text-[12px] font-medium hover:border-blue-400 transition-colors">
              📋 복사
            </button>
          </div>
        </div>
      </div>

      {/* Monitoring table */}
      <div className="text-[13px] font-bold mb-3">📡 모니터링 중인 모선</div>
      <div className="bg-white border border-[var(--border)] rounded-2xl overflow-hidden">
        <table className="w-full text-[13px]">
          <thead>
            <tr className="bg-[var(--surface2)]">
              {['모선명', '선사', '구간', 'ETD', 'ETA', '상태', '알림'].map(h => (
                <th key={h} className="text-left text-[11px] font-semibold text-[var(--fg3)] uppercase tracking-wide px-4 py-3 border-b border-[var(--border)]">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[
              { v: 'COSCO SHIPPING ARIES', c: 'COSCO', r: 'SHA → ICN', etd: '2026-12-24', eta: <><s className="text-[var(--fg3)]">12/28</s> <b className="text-amber-600">12/30</b></>, st: <span className="bg-amber-50 text-amber-700 text-[11px] font-semibold px-2 py-0.5 rounded-full">⚠️ ETA 변동</span> },
              { v: 'HMM PROMISE', c: 'HMM', r: 'QIN → ICN', etd: <b className="text-green-600">12/27</b>, eta: '2026-12-31', st: <span className="bg-blue-50 text-blue-700 text-[11px] font-semibold px-2 py-0.5 rounded-full">ETD 앞당겨짐</span> },
              { v: 'EVER GOODS', c: 'Evergreen', r: 'NGB → PUS', etd: '2026-12-30', eta: '2027-01-04', st: <span className="bg-green-50 text-green-700 text-[11px] font-semibold px-2 py-0.5 rounded-full">정상</span> },
            ].map((row) => (
              <tr key={row.v} className="border-b border-[var(--border)] last:border-none hover:bg-[var(--surface2)]">
                <td className="px-4 py-3 font-bold">{row.v}</td>
                <td className="px-4 py-3 text-[var(--fg2)]">{row.c}</td>
                <td className="px-4 py-3 text-[var(--fg2)]">{row.r}</td>
                <td className="px-4 py-3">{row.etd}</td>
                <td className="px-4 py-3">{row.eta}</td>
                <td className="px-4 py-3">{row.st}</td>
                <td className="px-4 py-3">
                  <div className="w-9 h-5 bg-blue-500 rounded-full cursor-pointer relative">
                    <div className="absolute w-4 h-4 bg-white rounded-full top-0.5 left-4 shadow" />
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
