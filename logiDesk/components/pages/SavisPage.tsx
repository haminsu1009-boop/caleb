'use client'
import { useState } from 'react'

export default function SavisPage() {
  const [form, setForm] = useState({ bl: '', shipper: '', consignee: '', notify: '', vessel: '', goods: '' })
  const [result, setResult] = useState<typeof form | null>(null)

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setForm(prev => ({ ...prev, [k]: e.target.value }))

  return (
    <div className="grid grid-cols-[320px_1fr] gap-4">
      {/* Form */}
      <div className="bg-white border border-[var(--border)] rounded-2xl">
        <div className="px-4 py-3 border-b border-[var(--border)]"><span className="text-[13px] font-bold">📋 BL 정보 입력</span></div>
        <div className="p-4 flex flex-col gap-2.5">
          {[
            { k: 'bl', label: 'B/L 번호', placeholder: 'HTPE26002190' },
            { k: 'shipper', label: 'Shipper', placeholder: '회사명' },
            { k: 'consignee', label: 'Consignee', placeholder: '수입자명' },
            { k: 'notify', label: 'Notify Party', placeholder: '통보처' },
            { k: 'vessel', label: 'Vessel / Voyage', placeholder: 'COSCO SHIPPING ARIES / 092E' },
          ].map(({ k, label, placeholder }) => (
            <div key={k}>
              <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">{label}</label>
              <input value={form[k as keyof typeof form]} onChange={set(k as keyof typeof form)} placeholder={placeholder}
                className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none focus:border-blue-400" />
            </div>
          ))}
          <div>
            <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">Port of Loading</label>
            <select className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none">
              <option>Shanghai, China</option><option>Qingdao, China</option><option>Ningbo, China</option>
            </select>
          </div>
          <div>
            <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">Port of Discharge</label>
            <select className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none">
              <option>Incheon, Korea</option><option>Busan, Korea</option><option>Pyeongtaek, Korea</option>
            </select>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">ETD</label>
              <input type="date" className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none" />
            </div>
            <div>
              <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">ETA</label>
              <input type="date" className="w-full px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] outline-none" />
            </div>
          </div>
          <div>
            <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">Description of Goods</label>
            <textarea value={form.goods} onChange={set('goods')} placeholder="ELECTRONIC PARTS AND ACCESSORIES"
              className="w-full h-16 px-3 py-2 border border-[var(--border)] rounded-lg text-[13px] bg-[var(--surface2)] resize-none outline-none focus:border-blue-400" />
          </div>
          <div className="grid grid-cols-3 gap-2">
            {[['컨테이너', ['20GP','40GP','40HC']], ['중량 (KG)', null], ['수량', null]].map(([label, opts]) => (
              <div key={label as string}>
                <label className="text-[11px] font-semibold text-[var(--fg2)] uppercase tracking-wide mb-1 block">{label as string}</label>
                {opts ? (
                  <select className="w-full px-2 py-2 border border-[var(--border)] rounded-lg text-[12px] bg-[var(--surface2)] outline-none">
                    {(opts as string[]).map(o => <option key={o}>{o}</option>)}
                  </select>
                ) : (
                  <input type="number" className="w-full px-2 py-2 border border-[var(--border)] rounded-lg text-[12px] bg-[var(--surface2)] outline-none" />
                )}
              </div>
            ))}
          </div>
          <button onClick={() => setResult(form)} className="w-full bg-[var(--accent)] text-white rounded-lg py-2 text-[13px] font-semibold mt-1 hover:brightness-110 transition">
            BL 초안 생성
          </button>
        </div>
      </div>

      {/* Result */}
      {result ? (
        <div className="bg-white border border-[var(--border)] rounded-2xl">
          <div className="px-4 py-3 border-b border-[var(--border)] flex items-center justify-between">
            <span className="text-[13px] font-bold">📄 생성된 BL 초안</span>
            <div className="flex gap-2">
              <button className="px-3 py-1.5 bg-[var(--surface2)] border border-[var(--border)] rounded-lg text-[12px] font-medium hover:border-blue-400 transition-colors">복사</button>
              <button className="px-3 py-1.5 bg-[var(--accent)] text-white rounded-lg text-[12px] font-semibold hover:brightness-110 transition">PDF 출력</button>
            </div>
          </div>
          <div className="p-4 flex flex-col divide-y divide-[var(--border)]">
            {[
              ['B/L No.', result.bl || '—'],
              ['Shipper', result.shipper || '—'],
              ['Consignee', result.consignee || '—'],
              ['Notify Party', result.notify || result.consignee || '—'],
              ['Vessel / Voyage', result.vessel || '—'],
              ['Description of Goods', result.goods || '—'],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between py-2.5 text-[13px]">
                <span className="text-[var(--fg2)] font-medium">{k}</span>
                <span className="font-semibold text-right max-w-[60%]">{v}</span>
              </div>
            ))}
          </div>
          <div className="px-4 pb-4">
            <div className="bg-blue-50 rounded-xl px-4 py-3 text-[12px] text-blue-600">
              ✅ BL 초안 생성 완료 — PDF 출력 버튼으로 저장하세요
            </div>
          </div>
        </div>
      ) : (
        <div className="text-center py-24 text-[var(--fg3)]">
          <div className="text-5xl mb-3">📋</div>
          <div className="text-[14px] font-semibold text-[var(--fg2)]">BL 정보를 입력하고 생성하세요</div>
          <div className="text-[12px] mt-1">SAVIS 양식 기준으로 BL 초안이 자동 작성됩니다</div>
        </div>
      )}
    </div>
  )
}
