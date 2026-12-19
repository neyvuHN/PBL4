import { NextResponse } from 'next/server';
import { getBackendUrl } from '@/lib/config';

export const dynamic = 'force-dynamic';

/**
 * Pure stateless proxy to GET /api/network/topology on FastAPI Backend.
 * Zero silent fallback (Principle VIII).
 */
export async function GET() {
  let backendUrl: string;
  try {
    backendUrl = getBackendUrl();
  } catch (cfgErr) {
    const message = cfgErr instanceof Error ? cfgErr.message : 'Invalid BACKEND_URL configuration';
    console.error(`[API Topology Proxy CONFIG ERROR] ${message}`);
    return NextResponse.json({ error: message }, { status: 500 });
  }

  try {
    const res = await fetch(`${backendUrl}/api/network/topology`, {
      cache: 'no-store',
      headers: { Accept: 'application/json' },
      signal: AbortSignal.timeout(2000),
    });

    if (res.ok) {
      const data = await res.json();
      return NextResponse.json(data);
    }

    const errText = await res.text();
    return NextResponse.json(
      { error: `Backend topology service returned status ${res.status}: ${errText || res.statusText}` },
      { status: res.status }
    );
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Backend topology service unavailable';
    console.error(`[API Topology Proxy ERROR] Failed to reach ${backendUrl}/api/network/topology:`, err);
    return NextResponse.json(
      { error: `Backend topology service unavailable (${backendUrl}): ${message}` },
      { status: 503 }
    );
  }
}
