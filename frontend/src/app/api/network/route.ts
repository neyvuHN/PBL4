import { NextResponse } from 'next/server';
import { simulator } from '@/lib/simulator';

export async function GET() {
  try {
    const res = await fetch('http://localhost:8000/api/network/status', { cache: 'no-store' });
    if (res.ok) {
      const data = await res.json();
      simulator.pushRealMetric(data);
    }
  } catch (err) {
    // Nếu Python Backend offline, tự động fallback về simulator local
  }
  return NextResponse.json(simulator.getState());
}

export async function POST(request: Request) {
  try {
    const body = await request.json();
    const { action, value, policy, mode } = body;

    // Gửi lệnh tương ứng sang Python FastAPI backend
    if (action === 'toggle_spike') {
      simulator.setSpike(Boolean(value));
      fetch('http://localhost:8000/api/network/control', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'TOGGLE_SURGE', value: Boolean(value) })
      }).catch(() => {});
    } else if (action === 'set_mode') {
      if (mode === 'AUTO_AI' || mode === 'MANUAL') {
        simulator.setMode(mode);
        fetch('http://localhost:8000/api/network/control', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mode })
        }).catch(() => {});
      }
    } else if (action === 'execute_policy') {
      if (policy === 'REROUTE' || policy === 'NORMAL') {
        simulator.executePolicy(policy, 'Thao tác thủ công từ người dùng trên Web Control Center.');
        fetch('http://localhost:8000/api/network/control', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action: policy === 'REROUTE' ? 'REROUTE' : 'RESTORE' })
        }).catch(() => {});
      }
    }

    return NextResponse.json({ success: true, state: simulator.getState() });
  } catch (error) {
    return NextResponse.json({ success: false, error: (error as Error).message }, { status: 400 });
  }
}

