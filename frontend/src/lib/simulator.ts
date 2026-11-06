export interface NetworkMetric {
  timestamp: string;
  actualBandwidth: number; // Mbps
  predictedBandwidth: number; // Mbps at T+5s
  latency: number; // ms
  packetLoss: number; // %
  primaryPathLoad: number; // %
  backupPathLoad: number; // %
}

export interface LogEntry {
  id: string;
  timestamp: string;
  type: 'INFO' | 'WARNING' | 'ORCHESTRATE' | 'SUCCESS';
  message: string;
  details?: string;
}

export type RoutingPath = 'PRIMARY' | 'BACKUP';
export type PolicyMode = 'AUTO_AI' | 'MANUAL';
export type ActivePolicy = 'NORMAL' | 'REROUTE' | 'QOS_SCALE';

class NetworkSimulator {
  private history: NetworkMetric[] = [];
  private logs: LogEntry[] = [];
  private isSpikeActive: boolean = false;
  private spikeMagnitude: number = 95; // Mbps
  private activePath: RoutingPath = 'PRIMARY';
  private mode: PolicyMode = 'AUTO_AI';
  private activePolicy: ActivePolicy = 'NORMAL';
  private primaryCapacity: number = 100; // Mbps
  private backupCapacity: number = 100; // Mbps
  private normalCountAfterSpike: number = 0;
  private isRealMode: boolean = false;
  private lastRealTime: number = 0;

  constructor() {
    this.initHistory();
    this.addLog('INFO', 'Hệ thống giám sát SDN & AI Predictor đã khởi tạo thành công.');
  }

  private initHistory() {
    const now = Date.now();
    for (let i = 25; i >= 0; i--) {
      const time = new Date(now - i * 1000).toLocaleTimeString();
      this.history.push({
        timestamp: time,
        actualBandwidth: 0.0,
        predictedBandwidth: 0.0,
        latency: 0,
        packetLoss: 0,
        primaryPathLoad: 0,
        backupPathLoad: 0,
      });
    }
  }

  public tick(): NetworkMetric {
    if (this.isRealMode) {
      // Dữ liệu thời gian thực được đẩy trực tiếp từ Python Backend & Ryu Controller
      if (Date.now() - this.lastRealTime > 5000) {
        this.isRealMode = false; // Ngắt kết nối nếu quá 5s không nhận được tín hiệu
      } else {
        return this.history[this.history.length - 1];
      }
    }

    const now = new Date().toLocaleTimeString();

    // CHẾ ĐỘ DỮ LIỆU THẬT (PURE REAL-DATA MODE):
    // Khi Backend / Ryu Controller chưa gửi telemetry, hiển thị đúng 0 Mbps, không tự sinh số ảo Math.sin
    const metric: NetworkMetric = {
      timestamp: now,
      actualBandwidth: 0.0,
      predictedBandwidth: 0.0,
      latency: 0,
      packetLoss: 0,
      primaryPathLoad: 0,
      backupPathLoad: 0,
    };

    this.history.push(metric);
    if (this.history.length > 30) {
      this.history.shift();
    }

    return metric;
  }

  public executePolicy(policy: ActivePolicy, reason?: string) {
    this.activePolicy = policy;
    if (policy === 'REROUTE') {
      this.activePath = 'BACKUP';
      this.addLog(
        'ORCHESTRATE',
        'TỰ ĐỘNG ĐIỀU PHỐI (AUTO-REROUTE)',
        reason || 'Đã chuyển luồng dữ liệu sang tuyến dự phòng Backup Path (S1 -> S3 -> Server H3).'
      );
    } else if (policy === 'QOS_SCALE') {
      this.activePath = 'PRIMARY';
      this.addLog(
        'ORCHESTRATE',
        'TỰ ĐỘNG ĐIỀU PHỐI (QoS BANDWIDTH SCALING)',
        reason || 'Đã nâng hạn ngạch băng thông tuyến Primary từ 100Mbps lên 150Mbps.'
      );
    } else {
      this.activePath = 'PRIMARY';
      this.addLog('INFO', 'KHÔI PHỤC TRẠNG THÁI', reason || 'Khôi phục chính sách mặc định (Normal Mode).');
    }
  }

  public setSpike(active: boolean) {
    this.isSpikeActive = active;
    if (active) {
      this.addLog('WARNING', 'CẢNH BÁO LƯU LƯỢNG TĂNG ĐỘT BIẾN', 'Đã kích hoạt sinh lưu lượng tải cao (Traffic Surge/Spike ~100 Mbps).');
    } else {
      this.addLog('INFO', 'TẮT TẢI ĐỘT BIẾN', 'Lưu lượng sinh đột biến đã dừng.');
    }
  }

  public setMode(mode: PolicyMode) {
    this.mode = mode;
    this.addLog('INFO', 'THAY ĐỔI CHẾ ĐỘ VẬN HÀNH', `Đã chuyển sang chế độ: ${mode === 'AUTO_AI' ? 'Tự động bằng AI (Auto-AI)' : 'Thủ công (Manual)'}`);
  }

  public addLog(type: LogEntry['type'], message: string, details?: string) {
    const entry: LogEntry = {
      id: Math.random().toString(36).substring(2, 9),
      timestamp: new Date().toLocaleTimeString(),
      type,
      message,
      details,
    };
    this.logs.unshift(entry);
    if (this.logs.length > 50) this.logs.pop();
  }

  public pushRealMetric(real: {
    current_bandwidth: number;
    predicted_bandwidth: number;
    latency_ms: number;
    packet_loss: number;
    active_path: 'PRIMARY' | 'BACKUP' | string;
    mode: 'AUTO_AI' | 'MANUAL' | string;
    surge_active: boolean;
  }) {
    if (!real) return;

    this.isRealMode = true;
    this.lastRealTime = Date.now();
    this.activePath = real.active_path === 'BACKUP' ? 'BACKUP' : 'PRIMARY';
    this.isSpikeActive = real.surge_active;
    if (real.mode === 'AUTO_AI' || real.mode === 'MANUAL') {
      this.mode = real.mode;
    }
    if (this.activePath === 'BACKUP') {
      this.activePolicy = 'REROUTE';
    } else {
      this.activePolicy = 'NORMAL';
    }

    const cap = this.activePath === 'PRIMARY' ? this.primaryCapacity : this.backupCapacity;
    const load = Number(Math.min(100, (real.current_bandwidth / cap) * 100).toFixed(1));
    const now = new Date().toLocaleTimeString();

    const metric: NetworkMetric = {
      timestamp: now,
      actualBandwidth: Number(real.current_bandwidth.toFixed(1)),
      predictedBandwidth: Number(real.predicted_bandwidth.toFixed(1)),
      latency: Math.round(real.latency_ms),
      packetLoss: Number(real.packet_loss.toFixed(1)),
      primaryPathLoad: this.activePath === 'PRIMARY' ? load : 0,
      backupPathLoad: this.activePath === 'BACKUP' ? load : 0,
    };

    const last = this.history[this.history.length - 1];
    if (!last || last.timestamp !== now) {
      this.history.push(metric);
      if (this.history.length > 30) {
        this.history.shift();
      }
    } else {
      this.history[this.history.length - 1] = metric;
    }
  }

  public getState() {
    if (this.history.length === 0) {
      this.initHistory();
    }

    return {
      history: this.history,
      logs: this.logs,
      isSpikeActive: this.isSpikeActive,
      activePath: this.activePath,
      mode: this.mode,
      activePolicy: this.activePolicy,
      primaryCapacity: this.activePolicy === 'QOS_SCALE' ? 150 : this.primaryCapacity,
      backupCapacity: this.backupCapacity,
    };
  }
}

// Global singleton instance for simulation state
const globalStore = global as unknown as { simulator?: NetworkSimulator };
if (!globalStore.simulator) {
  globalStore.simulator = new NetworkSimulator();
  setInterval(() => {
    globalStore.simulator?.tick();
  }, 1000);
}

export const simulator = globalStore.simulator;

