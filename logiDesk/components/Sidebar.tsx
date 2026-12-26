'use client'
import type { PageId } from '@/app/page'

type NavItem = { id: PageId; icon: string; label: string; badge?: string; soon?: boolean }
const sections: { title: string; items: NavItem[] }[] = [
  {
    title: '대시보드',
    items: [
      { id: 'home', icon: '🏠', label: '홈' },
      { id: 'shipper', icon: '📍', label: '화주 대시보드' },
    ],
  },
  {
    title: '통관 · 화물',
    items: [
      { id: 'unipass', icon: '🚢', label: '유니패스 알림', badge: 'LIVE' },
      { id: 'savis', icon: '📋', label: 'SAVIS BL 입력' },
    ],
  },
  {
    title: '운임 · 스케줄',
    items: [
      { id: 'schedule', icon: '🗓️', label: 'FCL 선사 스케줄' },
      { id: 'freight', icon: '💰', label: '구간별 운임 조회' },
      { id: 'vessel-alert', icon: '🔔', label: '모선 스케줄 알림' },
    ],
  },
  {
    title: '계산 도구',
    items: [
      { id: 'warehouse', icon: '🏭', label: '창고료 계산기' },
      { id: 'cbm', icon: '📦', label: 'CBM 계산기' },
    ],
  },
]

export default function Sidebar({ current, onNavigate }: { current: PageId; onNavigate: (p: PageId) => void }) {
  return (
    <nav className="w-[220px] min-w-[220px] bg-nav flex flex-col overflow-hidden">
      {/* Brand */}
      <div className="px-4 py-4 border-b border-white/[0.07]">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-[9px] bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center flex-shrink-0">
            <svg width="16" height="16" fill="none" viewBox="0 0 24 24">
              <path d="M3 17l4-8 4 4 4-6 4 10" stroke="#fff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          </div>
          <span className="font-display font-bold text-[17px] text-white tracking-tight">
            Logi<span className="text-blue-400">Desk</span>
          </span>
        </div>
      </div>

      {/* Nav items */}
      <div className="flex-1 overflow-y-auto px-2.5 py-2 flex flex-col gap-px">
        {sections.map((s) => (
          <div key={s.title}>
            <div className="text-[10px] font-semibold text-white/40 uppercase tracking-widest px-2 py-2 mt-1">
              {s.title}
            </div>
            {s.items.map((item) => {
              const active = current === item.id
              return (
                <button
                  key={item.id}
                  onClick={() => onNavigate(item.id)}
                  className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-[9px] text-[13px] font-medium transition-all relative
                    ${active
                      ? 'bg-gradient-to-r from-blue-500/40 to-purple-600/20 text-white font-semibold'
                      : 'text-[#8B9CB6] hover:bg-white/[0.07] hover:text-white'
                    }`}
                >
                  {active && (
                    <span className="absolute left-0 top-1 bottom-1 w-[3px] rounded-r bg-blue-500" />
                  )}
                  <span className={`w-7 h-7 rounded-[7px] flex items-center justify-center text-[15px] flex-shrink-0 ${active ? 'bg-blue-500/40' : ''}`}>
                    {item.icon}
                  </span>
                  <span className="flex-1 text-left">{item.label}</span>
                  {item.badge && (
                    <span className="text-[9px] font-bold bg-green-500 text-white px-1.5 py-0.5 rounded-full">
                      {item.badge}
                    </span>
                  )}
                </button>
              )
            })}
          </div>
        ))}
      </div>

      {/* User */}
      <div className="p-2.5 border-t border-white/[0.07]">
        <div className="flex items-center gap-2.5 px-2.5 py-2 rounded-[9px] hover:bg-white/[0.07] cursor-pointer">
          <div className="w-8 h-8 rounded-full bg-gradient-to-br from-blue-500 to-purple-600 flex items-center justify-center text-sm flex-shrink-0">
            👤
          </div>
          <div>
            <div className="text-xs font-semibold text-white">내 계정</div>
            <div className="text-[10px] text-[#8B9CB6]">개인 포워더</div>
          </div>
        </div>
      </div>
    </nav>
  )
}
