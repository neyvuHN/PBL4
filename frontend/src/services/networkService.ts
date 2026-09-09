/**
 * Frontend Service: Network API & WebSocket Client
 * Phân hệ Frontend: Kết nối RESTful API và WebSocket tới Backend FastAPI (http://localhost:8000).
 */

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const WS_BASE_URL = process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000';

export interface NetworkStatus {
  status: string;
  current_bandwidth: number;
  predicted_bandwidth: number;
  latency_ms: number;
  packet_loss: number;
  active_path: string;
  mode: string;
  surge_active: boolean;
}

export interface ControlPayload {
  action?: string;
  value?: boolean;
  mode?: string;
  policy?: string;
}

export const networkService = {
  /**
   * Lấy trạng thái tổng quan mạng từ Backend AI
   */
  async getStatus(): Promise<NetworkStatus> {
    const res = await fetch(`${API_BASE_URL}/api/network/status`);
    if (!res.ok) {
      throw new Error(`Failed to fetch network status: ${res.statusText}`);
    }
    return res.json();
  },

  /**
   * Gửi lệnh điều khiển thủ công tới Backend AI
   */
  async sendControl(payload: ControlPayload) {
    const res = await fetch(`${API_BASE_URL}/api/network/control`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error(`Failed to send control command: ${res.statusText}`);
    }
    return res.json();
  },

  /**
   * Kết nối WebSocket nhận luồng Telemetry thời gian thực
   */
  connectWebSocket(onMessage: (data: NetworkStatus) => void, onError?: (err: Event) => void): WebSocket {
    const ws = new WebSocket(`${WS_BASE_URL}/ws/telemetry`);
    
    ws.onmessage = (event) => {
      try {
        const parsed: NetworkStatus = JSON.parse(event.data);
        onMessage(parsed);
      } catch (err) {
        console.error('Error parsing WebSocket telemetry data:', err);
      }
    };

    if (onError) {
      ws.onerror = onError;
    }

    return ws;
  }
};
