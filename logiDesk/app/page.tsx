'use client'
import { useState } from 'react'
import Sidebar from '@/components/Sidebar'
import HomePage from '@/components/pages/HomePage'
import UnipassPage from '@/components/pages/UnipassPage'
import SchedulePage from '@/components/pages/SchedulePage'
import FreightPage from '@/components/pages/FreightPage'
import SavisPage from '@/components/pages/SavisPage'
import VesselAlertPage from '@/components/pages/VesselAlertPage'
import ShipperDashboard from '@/components/pages/ShipperDashboard'
import WarehousePage from '@/components/pages/WarehousePage'
import CbmPage from '@/components/pages/CbmPage'

export type PageId = 'home' | 'unipass' | 'schedule' | 'freight' | 'savis' | 'vessel-alert' | 'shipper' | 'warehouse' | 'cbm'

const pageTitles: Record<PageId, string> = {
  home: '홈',
  unipass: '🚢 유니패스 통관 알림',
  schedule: '🗓️ FCL 선사 스케줄',
  freight: '💰 구간별 운임 조회',
  savis: '📋 SAVIS BL 입력',
  'vessel-alert': '🔔 모선 스케줄 알림',
  shipper: '📍 화주 대시보드',
  warehouse: '🏭 창고료 계산기',
  cbm: '📦 CBM 계산기',
}

export default function App() {
  const [page, setPage] = useState<PageId>('home')

  const renderPage = () => {
    switch (page) {
      case 'home': return <HomePage onNavigate={setPage} />
      case 'unipass': return <UnipassPage />
      case 'schedule': return <SchedulePage />
      case 'freight': return <FreightPage onGoSchedule={() => setPage('schedule')} />
      case 'savis': return <SavisPage />
      case 'vessel-alert': return <VesselAlertPage />
      case 'shipper': return <ShipperDashboard />
      case 'warehouse': return <WarehousePage />
      case 'cbm': return <CbmPage />
    }
  }

  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar current={page} onNavigate={setPage} />
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Topbar */}
        <div className="h-14 bg-white border-b border-[var(--border)] flex items-center px-5 gap-3 flex-shrink-0">
          <span className="font-display font-bold text-[15px] text-[var(--fg)]">
            {pageTitles[page]}
          </span>
          <div className="ml-auto flex gap-2">
            <button
              onClick={() => setPage('schedule')}
              className="px-3 py-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface2)] text-[var(--fg2)] text-xs font-medium hover:border-[var(--accent)] hover:text-[var(--accent)] transition-colors"
            >
              🗓 스케줄 조회
            </button>
            <button
              onClick={() => setPage('unipass')}
              className="px-3 py-1.5 rounded-lg bg-[var(--accent)] text-white text-xs font-semibold hover:brightness-110 transition"
            >
              + BL 추가
            </button>
          </div>
        </div>
        {/* Content */}
        <div className="flex-1 overflow-y-auto p-5">
          {renderPage()}
        </div>
      </div>
    </div>
  )
}
