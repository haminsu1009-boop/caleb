'use client'
import { useState } from 'react'

type Item = { l: string; w: string; h: string; q: string }

export default function CbmPage() {
  const [unit, setUnit] = useState('cm')
  const [items, setItems] = useState<Item[]>([{ l: '80', w: '60', h: '50', q: '10' }])
  const [weight, setWeight] = useState('150')
  const [result, setResult] = useState<{ cbm: number; real: number; volS: number; volA: number; apply: number } | null>(null)

  const addItem = () => setItems(prev => [...prev, { l: '60', w: '40', h: '40', q: '5' }])
  const setItem = (i: number, k: keyof Item, v: string) =>
    setItems(prev => prev.map((item, idx) => idx === i ? { ...item, [k]: v } : item))

  const calc = () => {
    const f = unit === 'cm' ? 1 / 1e6 : 1
    const cbm = items.reduce((s, it) => s + parseFloat(it.l || '0') * parseFloat(it.w || '0') * parseFloat(it.h || '0') * parseInt(it.q || '1') * f, 0)
    const real = parseFloat(weight) || 0
    const volS = Math.round(cbm * 1000)
    const volA = Math.round(cbm * 167)
    const apply = Math.max(real, volA)
    setResult({ cbm, real, volS, volA, apply })
  }

  return (
    <div className="grid grid-cols-2 gap-4">
      <div className="bg-white border border-[var(--border)] rounded-2xl">
        <div className="px-4 py-3 border-b border-[var(--border)]"><span className="text-[13px] font-bold">📦 CBM / 용적중량 계산</span></div>
        <div className="p-4 flex flex-col gap-2.5">
          <div>
            <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">단위</label>
            <select value={unit} onChange={e => setUnit(e.target.value)} className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none">
              <option value="cm">cm</option><option value="m">m</option>
            </select>
          </div>
          <div className="grid grid-cols-4 gap-1.5">
            {['가로', '세로', '높이', '수량'].map(h => (
              <div key={h} className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide">{h}</div>
            ))}
          </div>
          {items.map((item, i) => (
            <div key={i} className="grid grid-cols-4 gap-1.5">
              {(['l', 'w', 'h', 'q'] as (keyof Item)[]).map(k => (
                <input key={k} type="number" value={item[k]} onChange={e => setItem(i, k, e.target.value)}
                  className="px-2 py-1.5 border border-[var(--border)] rounded-lg text-[12px] bg-[var(--surface2)] outline-none focus:border-blue-400 w-full" />
              ))}
            </div>
          ))}
          <button onClick={addItem} className="text-[12px] text-[var(--accent)] border border-[var(--border)] rounded-lg py-1.5 bg-[var(--surface2)] hover:border-blue-400 transition-colors">
            + 품목 추가
          </button>
          <div>
            <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">실중량 (kg)</label>
            <input type="number" value={weight} onChange={e => setWeight(e.target.value)}
              className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400" />
          </div>
          <button onClick={calc} className="w-full bg-[var(--accent)] text-white rounded-lg py-2 text-[13px] font-semibold mt-1 hover:brightness-110 transition">
            계산하기
          </button>
        </div>
      </div>
      <div className="flex flex-col gap-3">
        <div className="bg-gradient-to-br from-blue-50 to-indigo-50 border border-[var(--border)] rounded-2xl p-5 text-center">
          <div className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-2">총 CBM</div>
          <div className="text-[32px] font-bold font-display text-[var(--accent)]">
            {result ? `${result.cbm.toFixed(3)} CBM` : '—'}
          </div>
          <div className="text-[12px] text-[var(--fg2)] mt-1">{result ? `${items.length}개 품목` : '치수를 입력하세요'}</div>
        </div>
        <div className="bg-white border border-[var(--border)] rounded-2xl">
          <div className="p-4 flex flex-col divide-y divide-[var(--border)]">
            {[
              ['실중량', result ? `${result.real.toLocaleString()} kg` : '—'],
              ['용적중량 (해상 1CBM=1,000kg)', result ? `${result.volS.toLocaleString()} kg` : '—'],
              ['용적중량 (항공 1CBM=167kg)', result ? `${result.volA.toLocaleString()} kg` : '—'],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between py-2.5 text-[12px]">
                <span className="text-[var(--fg2)]">{k}</span>
                <span className="font-semibold">{v}</span>
              </div>
            ))}
            <div className="flex justify-between py-2.5 text-[13px]">
              <span className="text-[var(--accent)] font-bold">항공 적용중량</span>
              <span className="font-bold text-[var(--accent)]">{result ? `${result.apply.toLocaleString()} kg` : '—'}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
