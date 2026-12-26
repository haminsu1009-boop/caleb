import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'LogiDesk',
  description: '물류 포워더 올인원 도구',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  )
}
