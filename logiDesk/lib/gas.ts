// GAS 웹앱 URL — 기존 유니패스 알림 봇
const GAS_URL = process.env.NEXT_PUBLIC_GAS_URL || ''

export async function gasCall(action: string, params: Record<string, string> = {}) {
  const url = new URL(GAS_URL)
  url.searchParams.set('action', action)
  Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, v))
  const res = await fetch(url.toString())
  return res.json()
}

export async function getBLs(userId: string) {
  return gasCall('getBLs', { userId })
}

export async function addBL(userId: string, blNo: string, interval = '10') {
  return gasCall('addBL', { userId, blNo, interval })
}

export async function deleteBL(userId: string, blNo: string) {
  return gasCall('deleteBL', { userId, blNo })
}
