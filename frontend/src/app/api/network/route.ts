import { NextResponse } from 'next/server';
import { getBackendUrl } from '@/lib/config';

export const dynamic = 'force-dynamic';

/**
 * Pure stateless proxy to FastAPI Backend (/api/network/status & /api/network/topology).
 * Zero fallback, zero mock state, explicit HTTP error propagation (Principle VIII).
 */
export async function GET() {
  let backendUrl: string;
  try {
    backendUrl = getBackendUrl();
  } catch (cfgErr) {
    const message = cfgErr instanceof Error ? cfgErr.message : 'Invalid BACKEND_URL configuration';
    console.error(`[API Network Proxy CONFIG ERROR] ${message}`);
    return NextResponse.json({ error: message }, { status: 500 });
  }

  try {
    const [statusRes, topoRes] = await Promise.all([
      fetch(`${backendUrl}/api/network/status`, {
        cache: 'no-store',
        signal: AbortSignal.timeout(2000),
      }),
      fetch(`${backendUrl}/api/network/topology`, {
        cache: 'no-store',
        signal: AbortSignal.timeout(2000),
      }),
    ]);

    if (!statusRes.ok) {
      const errText = await statusRes.text();
      return NextResponse.json(
        { error: `Backend status error (${statusRes.status}): ${errText || statusRes.statusText}` },
        { status: statusRes.status }
      );
    }

    const status = await statusRes.json();
    let topology = null;
    let topologyError: string | null = null;

    if (topoRes.ok) {
      topology = await topoRes.json();
    } else {
      const topoErrText = await topoRes.text();
      topologyError = `Backend topology error (${topoRes.status}): ${topoErrText || topoRes.statusText}`;
      console.error(`[API Network Proxy] ${topologyError}`);
    }

    return NextResponse.json({
      status,
      topology,
      topologyError,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Backend unreachable';
    console.error(`[API Network Proxy ERROR] Failed to reach ${backendUrl}: ${message}`);
    return NextResponse.json(
      { error: `Backend unreachable (${backendUrl}): ${message}` },
      { status: 503 }
    );
  }
}

export async function POST(request: Request) {
  let backendUrl: string;
  try {
    backendUrl = getBackendUrl();
  } catch (cfgErr) {
    const message = cfgErr instanceof Error ? cfgErr.message : 'Invalid BACKEND_URL configuration';
    console.error(`[API Network Control Proxy CONFIG ERROR] ${message}`);
    return NextResponse.json({ error: message }, { status: 500 });
  }

  let body: Record<string, unknown>;
  try {
    body = await request.json();
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Invalid JSON payload';
    console.warn(`[API Network Control Proxy] Invalid request JSON: ${message}`);
    return NextResponse.json({ error: message }, { status: 400 });
  }

  try {
    const res = await fetch(`${backendUrl}/api/network/control`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(5000),
    });

    const text = await res.text();
    let payload: unknown;
    try {
      payload = text ? JSON.parse(text) : {};
    } catch (parseErr) {
      console.warn(
        `[API Network Control Proxy] Backend returned non-JSON body (status ${res.status}):`,
        parseErr
      );
      payload = { detail: text };
    }

    return NextResponse.json(payload, { status: res.status });
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Backend control unreachable';
    console.error(`[API Network Control Proxy ERROR] ${message}`);
    return NextResponse.json(
      { error: `Backend control unreachable (${backendUrl}): ${message}` },
      { status: 503 }
    );
  }
}
