'use client'
import type { PageId } from '@/app/page'

const tools = [
  { id: 'unipass' as PageId, icon: '🚢', name: '유니패스 통관 알림', desc: 'BL 상태 변경 시 텔레그램·디스코드 자동 알림', badge: 'LIVE', badgeColor: 'bg-green-100 text-green-700' },
  { id: 'schedule' as PageId, icon: '🗓️', name: 'FCL 선사 스케줄', desc: '선사별 출항 스케줄, 운임 비교 조회', badge: 'NEW', badgeColor: 'bg-blue-100 text-blue-700' },
  { id: 'freight' as PageId, icon: '💰', name: '구간별 운임 조회', desc: '엑셀 연동, 최신 선사별 운임 비교', badge: 'NEW', badgeColor: 'bg-blue-100 text-blue-700' },
  { id: 'savis' as PageId, icon: '📋', name: 'SAVIS BL 입력', desc: 'BL 초안 입력, 자동 양식 생성', badge: 'NEW', badgeColor: 'bg-blue-100 text-blue-700' },
  { id: 'vessel-alert' as PageId, icon: '🔔', name: '모선 스케줄 알림', desc: 'ETA 변동 알림 + 화주 메시지 자동 생성', badge: 'NEW', badgeColor: 'bg-blue-100 text-blue-700' },
  { id: 'shipper' as PageId, icon: '📍', name: '화주 대시보드', desc: '화주 전용 화물 현황 및 위치 대시보드', badge: 'NEW', badgeColor: 'bg-blue-100 text-blue-700' },
  { id: 'warehouse' as PageId, icon: '🏭', name: '창고료 계산기', desc: '보관 일수 × 단가, 무료 기간 차감', badge: 'LIVE', badgeColor: 'bg-green-100 text-green-700' },
  { id: 'cbm' as PageId, icon: '📦', name: 'CBM 계산기', desc: 'CBM·용적중량·항공적용중량 자동계산', badge: 'LIVE', badgeColor: 'bg-green-100 text-green-700' },
]

const stats = [
  { label: '추적 중 BL', value: '26', sub: '🟢 정상 모니터링' },
  { label: '오늘 상태 변경', value: '3', sub: '수입신고수리 2 · 반출 1' },
  { label: '스케줄 변동 알림', value: '2', sub: '🔴 오늘 ETA 변경' },
  { label: '이번달 완료', value: '41', sub: '자동 삭제됨' },
]

export default function HomePage({ onNavigate }: { onNavigate: (p: PageId) => void }) {
  return (
    <div>
      {/* Stats */}
      <div className="grid grid-cols-4 gap-3 mb-5">
        {stats.map((s) => (
          <div key={s.label} className="bg-white border border-[var(--border)] rounded-2xl p-4">
            <div className="text-[11px] font-semibold text-[var(--fg3)] uppercase tracking-wide mb-1">{s.label}</div>
            <div className="text-[26px] font-bold font-display text-[var(--fg)] mb-0.5">{s.value}</div>
            <div className="text-[11px] text-[var(--fg2)]">{s.sub}</div>
          </div>
        ))}
      </div>

      {/* Tools */}
      <div className="text-[13px] font-bold text-[var(--fg)] mb-3">도구 모음</div>
      <div className="grid grid-cols-4 gap-3">
        {tools.map((t) => (
          <button
            key={t.id}
            onClick={() => onNavigate(t.id)}
            className="bg-white border border-[var(--border)] rounded-2xl p-4 text-left hover:border-blue-400 hover:shadow-lg hover:shadow-blue-100 hover:-translate-y-0.5 transition-all"
          >
            <div className="text-[26px] mb-2.5">{t.icon}</div>
            <div className="text-[13px] font-semibold text-[var(--fg)] mb-1">{t.name}</div>
            <div className="text-[11px] text-[var(--fg2)] leading-relaxed mb-2">{t.desc}</div>
            <span className={`text-[9px] font-bold px-2 py-0.5 rounded-full ${t.badgeColor}`}>{t.badge}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
