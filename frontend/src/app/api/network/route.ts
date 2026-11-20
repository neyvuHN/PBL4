import { NextResponse } from 'next/server';
import { simulator } from '@/lib/simulator';
import { getDefaultTopology, TopologyData } from '@/lib/defaultTopology';

export const dynamic = 'force-dynamic';

export async function GET() {
  let topologyData: TopologyData | null = null;

  try {
    const [statusRes, topoRes] = await Promise.all([
      fetch('http://localhost:8000/api/network/status', {
        cache: 'no-store',
        signal: AbortSignal.timeout(1500),
      }),
      fetch('http://localhost:8000/api/network/topology', {
        cache: 'no-store',
        signal: AbortSignal.timeout(1500),
      }),
    ]);

    if (statusRes.ok) {
      const data = await statusRes.json();
      simulator.pushRealMetric(data);
    } else {
      simulator.notifyBackendOffline(`Backend HTTP ${statusRes.status}: ${statusRes.statusText}`);
    }

    if (topoRes.ok) {
      topologyData = await topoRes.json();
    }
  } catch (err) {
    // Nếu Python Backend offline, thông báo rõ ràng cho Simulator để chuyển sang trạng thái cảnh báo công khai
    simulator.notifyBackendOffline(err instanceof Error ? err.message : 'Backend unreachable (:8000)');
  }

  const state = simulator.getState();
  if (!topologyData) {
    console.warn('[API Network Route Warning] Không nhận được dynamic topology từ FastAPI. Sử dụng fallback topology tĩnh (topo_v1).');
  }
  const finalTopology = topologyData || getDefaultTopology(state.activePathId);

  return NextResponse.json({
    ...state,
    topology: finalTopology,
  });
}

export async function POST(request: Request) {
  try {
    const body = await request.json();
    const { action, value, policy, mode, ratio } = body;

    // Gửi lệnh tương ứng sang Python FastAPI backend
    if (action === 'set_threshold') {
      const numRatio = Number(ratio);
      simulator.setThresholdRatio(numRatio);
      fetch('http://localhost:8000/api/network/control', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'SET_THRESHOLD', surge_threshold_ratio: numRatio })
      }).catch((err: unknown) => {
        console.error('[API Network Control Error] Lỗi gửi SET_THRESHOLD tới backend:', err);
      });
    } else if (action === 'toggle_spike') {
      simulator.setSpike(Boolean(value));
      fetch('http://localhost:8000/api/network/control', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: 'TOGGLE_SURGE', value: Boolean(value) })
      }).catch((err: unknown) => {
        console.error('[API Network Control Error] Lỗi gửi TOGGLE_SURGE tới backend:', err);
      });
    } else if (action === 'set_mode') {
      if (mode === 'AUTO_AI' || mode === 'MANUAL') {
        simulator.setMode(mode);
        fetch('http://localhost:8000/api/network/control', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ mode })
        }).catch((err: unknown) => {
          console.error('[API Network Control Error] Lỗi gửi set_mode tới backend:', err);
        });
      }
    } else if (action === 'execute_policy') {
      const targetPathId = body.target_path_id;
      if (policy === 'REROUTE' || policy === 'NORMAL' || policy === 'RESTORE') {
        simulator.executePolicy(policy, 'Thao tác thủ công từ người dùng trên Web Control Center.', targetPathId);
        fetch('http://localhost:8000/api/network/control', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            action: policy === 'REROUTE' ? 'REROUTE' : 'RESTORE',
            target_path_id: targetPathId
          })
        }).catch((err: unknown) => {
          console.error('[API Network Control Error] Lỗi gửi execute_policy tới backend:', err);
        });
      }
    }

    return NextResponse.json({ success: true, state: simulator.getState() });
  } catch (error) {
    return NextResponse.json({ success: false, error: (error as Error).message }, { status: 400 });
  }
}

