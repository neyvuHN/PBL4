/**
 * Frontend Service: Network API & WebSocket Client
 * Pure client for FastAPI Backend (Principle VIII: no silent fallback, explicit errors).
 */

import { NetworkStatusPayload, TopologyData } from '@/types/network';
import { getPublicApiUrl, getPublicWsUrl } from '@/lib/config';

export interface ControlPayload {
  action?: 'REROUTE' | 'RESTORE' | 'TOGGLE_SURGE' | 'SET_THRESHOLD';
  target_path_id?: string;
  value?: boolean;
  mode?: 'AUTO_AI' | 'MANUAL';
  surge_threshold_ratio?: number;
  match_fields?: Record<string, unknown>;
}

export const networkService = {
  async getStatus(): Promise<NetworkStatusPayload> {
    const apiBaseUrl = getPublicApiUrl();
    const res = await fetch(`${apiBaseUrl}/api/network/status`, { cache: 'no-store' });
    if (!res.ok) {
      const detail = await res.text();
      throw new Error(`Failed to fetch network status (${res.status}): ${detail || res.statusText}`);
    }
    return res.json();
  },

  async getTopology(): Promise<TopologyData> {
    const apiBaseUrl = getPublicApiUrl();
    const res = await fetch(`${apiBaseUrl}/api/network/topology`, { cache: 'no-store' });
    if (!res.ok) {
      const detail = await res.text();
      throw new Error(`Failed to fetch topology (${res.status}): ${detail || res.statusText}`);
    }
    return res.json();
  },

  async sendControl(payload: ControlPayload) {
    const apiBaseUrl = getPublicApiUrl();
    const res = await fetch(`${apiBaseUrl}/api/network/control`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const detail = await res.text();
      throw new Error(`Control request failed (${res.status}): ${detail || res.statusText}`);
    }
    return res.json();
  },

  connectWebSocket(
    onMessage: (data: NetworkStatusPayload) => void,
    onError?: (err: Event) => void
  ): WebSocket {
    const wsBaseUrl = getPublicWsUrl();
    const ws = new WebSocket(`${wsBaseUrl}/ws/telemetry`);

    ws.onmessage = (event) => {
      try {
        const parsed: NetworkStatusPayload = JSON.parse(event.data);
        onMessage(parsed);
      } catch (err) {
        console.error('Error parsing WebSocket telemetry data:', err);
      }
    };

    if (onError) {
      ws.onerror = onError;
    }

    return ws;
  },
};
