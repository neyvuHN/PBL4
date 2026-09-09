import { NextResponse } from 'next/server';
import { simulator } from '@/lib/simulator';

export async function GET() {
  const state = simulator.getState();
  return NextResponse.json(state);
}

export async function POST(request: Request) {
  try {
    const body = await request.json();
    const { action, value, policy, mode } = body;

    if (action === 'toggle_spike') {
      simulator.setSpike(Boolean(value));
    } else if (action === 'set_mode') {
      if (mode === 'AUTO_AI' || mode === 'MANUAL') {
        simulator.setMode(mode);
      }
    } else if (action === 'execute_policy') {
      if (policy === 'REROUTE' || policy === 'QOS_SCALE' || policy === 'NORMAL') {
        simulator.executePolicy(policy, 'Thao tác thủ công từ người dùng trên Web Control Center.');
      }
    }

    return NextResponse.json({ success: true, state: simulator.getState() });
  } catch (error) {
    return NextResponse.json({ success: false, error: (error as Error).message }, { status: 400 });
  }
}
