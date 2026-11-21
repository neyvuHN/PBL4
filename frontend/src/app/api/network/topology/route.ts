import { NextResponse } from 'next/server';

export const dynamic = 'force-dynamic';

/**
 * API Route: GET /api/network/topology
 * Chuyển tiếp (proxy) dữ liệu đồ thị động từ Backend FastAPI (cổng 8000).
 * Tuân thủ Principle VIII: Tuyệt đối không âm thầm fallback về dữ liệu giả định/mock data.
 * Khi Backend FastAPI offline, trả về lỗi HTTP 503 để Client nhận biết rõ ràng.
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

    return NextResponse.json(
      { error: `Backend topology service returned status ${res.status}` },
      { status: res.status }
    );
  } catch (err) {
    console.error('[API Topology Proxy Error] Không thể kết nối tới Backend FastAPI (:8000/api/network/topology):', err);
    return NextResponse.json(
      { error: 'Backend topology service unavailable (:8000/api/network/topology)' },
      { status: 503 }
    );
  }
}

