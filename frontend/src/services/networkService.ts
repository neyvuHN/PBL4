/**
 * Frontend Service: Pure REST & WebSocket client for FastAPI Backend.
 * Enforces Principle VIII: zero silent fallbacks, explicit HTTP 400/500/503 error extraction.
 */

import {
  ActiveProbeReport,
  ControlMatchFields,
  ControlResponse,
  LinkStatusResponse,
  NetworkStatusPayload,
  PolicyMode,
  PortStatusEvent,
  ScenarioActionResponse,
  ScenarioCatalogResponse,
  TopologyData,
} from '@/types/network';
import { getPublicApiUrl, getPublicWsUrl } from '@/lib/config';

export interface ControlPayload {
  action?: 'REROUTE' | 'RESTORE' | 'TOGGLE_SURGE' | 'SET_THRESHOLD' | 'SET_SCALING_COSTS';
  target_path_id?: string;
  value?: boolean;
  mode?: PolicyMode;
  surge_threshold_ratio?: number;
  scaling_costs?: Record<string, number>;
  match_fields?: ControlMatchFields | Record<string, unknown>;
}

export class ApiRequestError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string, prefix: string) {
    super(`${prefix} (${status}): ${detail}`);
    this.name = 'ApiRequestError';
    this.status = status;
    this.detail = detail;
  }
}

async function extractErrorDetail(res: Response): Promise<string> {
  let rawText = '';
  try {
    rawText = await res.text();
  } catch (readErr) {
    console.error('[networkService] Failed to read error response body:', readErr);
    return res.statusText || 'Unknown error';
  }

  if (!rawText) {
    return res.statusText || 'Empty error response';
  }

  try {
    const parsed = JSON.parse(rawText) as { detail?: unknown; error?: unknown; message?: unknown };
    if (typeof parsed.detail === 'string' && parsed.detail.trim()) {
      return parsed.detail;
    }
    if (typeof parsed.error === 'string' && parsed.error.trim()) {
      return parsed.error;
    }
    if (typeof parsed.message === 'string' && parsed.message.trim()) {
      return parsed.message;
    }
  } catch (parseErr) {
    console.warn('[networkService] Error response body is plain text rather than JSON:', parseErr);
  }

  return rawText;
}

async function fetchJsonStrict<T>(url: string, errorPrefix: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    cache: 'no-store',
    ...init,
  });

  if (!res.ok) {
    const detail = await extractErrorDetail(res);
    throw new ApiRequestError(res.status, detail, errorPrefix);
  }

  return res.json() as Promise<T>;
}

export const TELEMETRY_WS_HEARTBEAT_MS = 15000;
export const TELEMETRY_RECONNECT_BACKOFF_MS = [1000, 2000, 5000] as const;

export interface TelemetrySocketCallbacks {
  onOpen?: () => void;
  onMessage: (data: NetworkStatusPayload) => void;
  onError?: (reason: string) => void;
  onClose?: (event: CloseEvent) => void;
}

export const networkService = {
  async getStatus(): Promise<NetworkStatusPayload> {
    const apiBaseUrl = getPublicApiUrl();
    return fetchJsonStrict<NetworkStatusPayload>(
      `${apiBaseUrl}/api/network/status`,
      'Failed to fetch network status'
    );
  },

  async getTopology(): Promise<TopologyData> {
    const apiBaseUrl = getPublicApiUrl();
    return fetchJsonStrict<TopologyData>(
      `${apiBaseUrl}/api/network/topology`,
      'Failed to fetch topology'
    );
  },

  async getPortEvents(): Promise<PortStatusEvent[]> {
    const apiBaseUrl = getPublicApiUrl();
    return fetchJsonStrict<PortStatusEvent[]>(
      `${apiBaseUrl}/api/network/port-events`,
      'Failed to fetch port events'
    );
  },

  async getProbeMetrics(): Promise<ActiveProbeReport> {
    const apiBaseUrl = getPublicApiUrl();
    return fetchJsonStrict<ActiveProbeReport>(
      `${apiBaseUrl}/api/network/probe/metrics`,
      'Failed to fetch probe metrics'
    );
  },

  async sendControl(payload: ControlPayload): Promise<ControlResponse> {
    const apiBaseUrl = getPublicApiUrl();
    return fetchJsonStrict<ControlResponse>(`${apiBaseUrl}/api/network/control`, 'Control request failed', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  },

  async getScenarios(): Promise<ScenarioCatalogResponse> {
    const apiBaseUrl = getPublicApiUrl();
    return fetchJsonStrict<ScenarioCatalogResponse>(
      `${apiBaseUrl}/api/network/scenarios`,
      'Failed to fetch scenarios'
    );
  },

  async runScenario(scenarioFile: string, seed?: number): Promise<ScenarioActionResponse> {
    const apiBaseUrl = getPublicApiUrl();
    return fetchJsonStrict<ScenarioActionResponse>(
      `${apiBaseUrl}/api/network/scenarios/run`,
      'Failed to start scenario',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          scenario_file: scenarioFile,
          ...(seed !== undefined ? { seed } : {}),
        }),
      }
    );
  },

  async stopScenario(): Promise<ScenarioActionResponse> {
    const apiBaseUrl = getPublicApiUrl();
    return fetchJsonStrict<ScenarioActionResponse>(
      `${apiBaseUrl}/api/network/scenarios/stop`,
      'Failed to stop scenario',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      }
    );
  },

  async setLinkStatus(
    node1: string,
    node2: string,
    action: 'down' | 'up'
  ): Promise<LinkStatusResponse> {
    const apiBaseUrl = getPublicApiUrl();
    return fetchJsonStrict<LinkStatusResponse>(
      `${apiBaseUrl}/api/network/links/status`,
      'Failed to update physical link status',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ node1, node2, action }),
      }
    );
  },

  connectTelemetrySocket(callbacks: TelemetrySocketCallbacks): { close: () => void } {
    const wsBaseUrl = getPublicWsUrl();
    const ws = new WebSocket(`${wsBaseUrl}/ws/telemetry`);
    let heartbeatTimer: ReturnType<typeof setInterval> | null = null;

    const clearHeartbeat = () => {
      if (heartbeatTimer !== null) {
        clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
    };

    ws.onopen = () => {
      callbacks.onOpen?.();
      heartbeatTimer = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          try {
            ws.send('ping');
          } catch (sendErr) {
            console.error('[networkService] WebSocket heartbeat ping failed:', sendErr);
          }
        }
      }, TELEMETRY_WS_HEARTBEAT_MS);
    };

    ws.onmessage = (event) => {
      if (event.data === 'pong') {
        return;
      }
      try {
        const parsed = JSON.parse(String(event.data)) as NetworkStatusPayload;
        callbacks.onMessage(parsed);
      } catch (parseErr) {
        const msg = parseErr instanceof Error ? parseErr.message : 'Invalid telemetry WebSocket JSON';
        console.error('[networkService] Error parsing WebSocket telemetry snapshot:', parseErr);
        callbacks.onError?.(msg);
      }
    };

    ws.onerror = (errEvent) => {
      console.error('[networkService] WebSocket transport error:', errEvent);
      callbacks.onError?.('WebSocket telemetry connection error');
    };

    ws.onclose = (closeEvent) => {
      clearHeartbeat();
      callbacks.onClose?.(closeEvent);
    };

    return {
      close: () => {
        clearHeartbeat();
        if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
          ws.close();
        }
      },
    };
  },
};
