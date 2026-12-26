'use client'
import { useState } from 'react'

export default function WarehousePage() {
  const [inDate, setInDate] = useState('')
  const [outDate, setOutDate] = useState('')
  const [free, setFree] = useState('3')
  const [rate, setRate] = useState('5000')
  const [qty, setQty] = useState('10')
  const [result, setResult] = useState<{ days: number; freeDays: number; billDays: number; total: number } | null>(null)

  const calc = () => {
    if (!inDate || !outDate) return
    const days = Math.ceil((new Date(outDate).getTime() - new Date(inDate).getTime()) / 86400000)
    const freeDays = Math.min(days, parseInt(free))
    const billDays = Math.max(0, days - freeDays)
    const total = billDays * parseInt(rate) * parseInt(qty)
    setResult({ days, freeDays, billDays, total })
  }

  return (
    <div className="grid grid-cols-2 gap-4">
      <div className="bg-white border border-[var(--border)] rounded-2xl">
        <div className="px-4 py-3 border-b border-[var(--border)]"><span className="text-[13px] font-bold">🏭 창고료 계산</span></div>
        <div className="p-4 flex flex-col gap-2.5">
          {[
            { label: '입고일', type: 'date', value: inDate, setter: setInDate },
            { label: '출고일', type: 'date', value: outDate, setter: setOutDate },
            { label: '무료 보관 기간 (일)', type: 'number', value: free, setter: setFree },
            { label: '보관 단가 (원/일·개)', type: 'number', value: rate, setter: setRate },
            { label: '수량', type: 'number', value: qty, setter: setQty },
          ].map(({ label, type, value, setter }) => (
            <div key={label}>
              <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">{label}</label>
              <input type={type} value={value} onChange={e => setter(e.target.value)}
                className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400" />
            </div>
          ))}
          <button onClick={calc} className="w-full bg-[var(--accent)] text-white rounded-lg py-2 text-[13px] font-semibold mt-1 hover:brightness-110 transition">
            계산하기
          </button>
        </div>
      </div>
      <div className="flex flex-col gap-3">
        <div className="bg-gradient-to-br from-blue-50 to-indigo-50 border border-[var(--border)] rounded-2xl p-5 text-center">
          <div className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-2">청구 창고료</div>
          <div className="text-[32px] font-bold font-display text-[var(--accent)]">
            {result ? `${result.total.toLocaleString()}원` : '—'}
          </div>
          <div className="text-[12px] text-[var(--fg2)] mt-1">
            {result ? `${result.billDays}일 × ${parseInt(rate).toLocaleString()}원 × ${qty}` : '날짜와 단가를 입력하세요'}
          </div>
        </div>
        <div className="bg-white border border-[var(--border)] rounded-2xl">
          <div className="p-4 flex flex-col divide-y divide-[var(--border)]">
            {[
              ['총 보관 일수', result ? `${result.days}일` : '—'],
              ['무료 차감', result ? `-${result.freeDays}일` : '—'],
              ['청구 대상 일수', result ? `${result.billDays}일` : '—'],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between py-2.5 text-[13px]">
                <span className="text-[var(--fg2)] font-medium">{k}</span>
                <span className="font-semibold">{v}</span>
              </div>
            ))}
            <div className="flex justify-between py-2.5 text-[13px]">
              <span className="text-[var(--accent)] font-bold">합계</span>
              <span className="font-bold text-[var(--accent)]">{result ? `${result.total.toLocaleString()}원` : '—'}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
