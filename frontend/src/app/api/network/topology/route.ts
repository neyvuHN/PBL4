import { NextResponse } from 'next/server';
import { getDefaultTopology } from '@/lib/defaultTopology';

export const dynamic = 'force-dynamic';

/**
 * API Route: GET /api/network/topology
 * Chuyển tiếp (proxy) dữ liệu đồ thị động từ Backend FastAPI (cổng 8000).
 * Nếu FastAPI offline hoặc đang khởi động, tự động fallback về Topology chuẩn (topo_v1).
 */
export async function GET() {
  try {
    const res = await fetch('http://localhost:8000/api/network/topology', {
      cache: 'no-store',
      headers: { 'Accept': 'application/json' },
      // Timeout 2s để tránh blocking giao diện nếu Python backend bị treo
      signal: AbortSignal.timeout(2000),
    });

    if (res.ok) {
      const data = await res.json();
      return NextResponse.json(data);
    }
  } catch (err) {
    console.error('[API Topology Proxy Error] Không thể kết nối tới Backend FastAPI (:8000/api/network/topology):', err);
  }

  console.warn('[API Topology Proxy Warning] Đang kích hoạt fallback về đồ thị tĩnh (topo_v1).');
  const fallbackTopo = getDefaultTopology('PRIMARY');
  return NextResponse.json(fallbackTopo, {
    headers: { 'X-Data-Source': 'OFFLINE_FALLBACK' }
  });
}
