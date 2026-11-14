import { NETWORK_DEFAULTS } from './constants';

export interface NetworkMetric {
  timestamp: string;
  actualBandwidth: number; // Mbps
  predictedBandwidth: number; // Mbps at T+5s
  latency: number; // ms
  packetLoss: number; // %
  primaryPathLoad: number; // %
  backupPathLoad: number; // %
  isReal?: boolean;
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
export type NetworkDataSource = 'LIVE_SDN' | 'BACKEND_NO_CONTROLLER' | 'OFFLINE_FALLBACK';

class NetworkSimulator {
  private history: NetworkMetric[] = [];
  private logs: LogEntry[] = [];
  private isSpikeActive: boolean = false;
  private spikeMagnitude: number = 95; // Mbps
  private activePath: RoutingPath = 'PRIMARY';
  private mode: PolicyMode = 'AUTO_AI';
  private activePolicy: ActivePolicy = 'NORMAL';
  private primaryCapacity: number = NETWORK_DEFAULTS.PRIMARY_CAPACITY_MBPS; // 50M
  private backupCapacity: number = NETWORK_DEFAULTS.BACKUP_CAPACITY_MBPS;   // 10M
  private surgeThresholdRatio: number = NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO; // 0.85
  private congestionThresholdMbps: number = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS; // 42.5M
  private normalCountAfterSpike: number = 0;
  private isRealMode: boolean = false;
  private lastRealTime: number = 0;
  private backendConnected: boolean = false;
  private controllerConnected: boolean = false;
  private activeSwitches: number = 0;
  private hasAiCheckpoint: boolean = false;
  private dataSource: NetworkDataSource = 'OFFLINE_FALLBACK';
  private statusMessage: string = 'Đang khởi tạo kết nối tới Backend Python (FastAPI cổng 8000)...';

  constructor() {
    this.initHistory();
    this.addLog('INFO', 'Hệ thống giám sát SDN & AI Predictor đã khởi tạo thành công.');
  }

  private initHistory() {
    const now = Date.now();
    for (let i = 25; i >= 0; i--) {
      const time = new Date(now - i * 1000).toLocaleTimeString();
      const bw = Number((32 + Math.sin((now - i * 1000) / 4000) * 8 + (Math.random() * 4 - 2)).toFixed(1));
      const pred = Number((bw + 3.5 + (Math.random() * 2 - 1)).toFixed(1));
      const load = Number((Math.min(100, (bw / 50) * 100)).toFixed(1));

      this.history.push({
        timestamp: time,
        actualBandwidth: bw,
        predictedBandwidth: pred,
        latency: Math.round(10 + Math.pow(bw / 50, 2) * 12),
        packetLoss: 0,
        primaryPathLoad: load,
        backupPathLoad: 0,
      });
    }
  }

  public tick(): NetworkMetric {
    if (this.isRealMode) {
      // Nếu có dữ liệu thật từ Python Backend/Ryu, không tự tạo giả lập
      if (Date.now() - this.lastRealTime > 5000) {
        this.isRealMode = false; // Fallback về simulator nếu backend ngắt kết nối > 5s
      } else {
        return this.history[this.history.length - 1] || {
          timestamp: new Date().toLocaleTimeString(),
          actualBandwidth: 30,
          predictedBandwidth: 33.5,
          latency: 10,
          packetLoss: 0,
          primaryPathLoad: 60,
          backupPathLoad: 0,
        };
      }
    }

    const now = new Date().toLocaleTimeString();
    const lastMetric = this.history[this.history.length - 1] || { actualBandwidth: 30 };

    // 1. Compute Actual Traffic (Local Fallback Simulator)
    let targetTraffic = 30;
    if (this.isSpikeActive) {
      targetTraffic = this.spikeMagnitude + (Math.random() * 12 - 6);
    } else {
      // Realistic enterprise network baseline traffic (~28 - 42 Mbps)
      const timeFactor = Math.sin(Date.now() / 3500) * 8;
      targetTraffic = 34 + timeFactor + (Math.random() * 6 - 3);
    }

    const actualBandwidth = Number(
      (lastMetric.actualBandwidth * 0.4 + targetTraffic * 0.6).toFixed(1)
    );

    const recentWindow = this.history.slice(-5).map(h => h.actualBandwidth);
    const trend = recentWindow.length >= 2 
      ? (recentWindow[recentWindow.length - 1] - recentWindow[0]) / recentWindow.length 
      : 0;
    
    let predicted = actualBandwidth + (trend * 3.5);
    if (this.isSpikeActive && actualBandwidth > 50) {
      predicted += 15;
    }
    const predictedBandwidth = Number(Math.max(0, predicted).toFixed(1));

    let activeCap = this.activePath === 'PRIMARY' ? this.primaryCapacity : this.backupCapacity;
    if (this.activePolicy === 'QOS_SCALE' && this.activePath === 'PRIMARY') {
      activeCap = 150;
    }

    let loadRatio = activeCap > 0 ? actualBandwidth / activeCap : 0;
    let latency = Math.round(10 + Math.pow(loadRatio, 2.5) * 45);
    let packetLoss = loadRatio > 1.0 ? Number(((loadRatio - 0.95) * 12).toFixed(1)) : 0.0;

    const CONGESTION_THRESHOLD = this.congestionThresholdMbps;

    if (this.mode === 'AUTO_AI') {
      if ((predictedBandwidth >= CONGESTION_THRESHOLD || actualBandwidth >= CONGESTION_THRESHOLD) && this.activePolicy === 'NORMAL') {
        this.executePolicy('REROUTE', `AI Predictor phát hiện nguy cơ nghẽn tải (Băng thông >= ${CONGESTION_THRESHOLD.toFixed(1)} Mbps).`);
      }

      if (!this.isSpikeActive && actualBandwidth < 30 && this.activePolicy !== 'NORMAL') {
        this.normalCountAfterSpike++;
        if (this.normalCountAfterSpike >= 5) {
          this.executePolicy('NORMAL', 'Lưu lượng mạng đã ổn định. Khôi phục về tuyến chính Primary Path.');
          this.normalCountAfterSpike = 0;
        }
      } else {
        this.normalCountAfterSpike = 0;
      }
    }

    let primaryLoad = 0;
    let backupLoad = 0;
    if (this.activePath === 'PRIMARY') {
      primaryLoad = Number(Math.min(100, (actualBandwidth / activeCap) * 100).toFixed(1));
      backupLoad = 0;
    } else {
      backupLoad = Number(Math.min(100, (actualBandwidth / this.backupCapacity) * 100).toFixed(1));
      primaryLoad = 0;
    }

    const metric: NetworkMetric = {
      timestamp: now,
      actualBandwidth,
      predictedBandwidth,
      latency,
      packetLoss,
      primaryPathLoad: primaryLoad,
      backupPathLoad: backupLoad,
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

  public setThresholdRatio(ratio: number) {
    if (ratio >= 0.1 && ratio <= 1.0) {
      this.surgeThresholdRatio = ratio;
      this.congestionThresholdMbps = Number((this.primaryCapacity * ratio).toFixed(1));
      this.addLog('INFO', `Đã cập nhật ngưỡng kích hoạt: ${(ratio * 100).toFixed(0)}% (${this.congestionThresholdMbps} Mbps)`);
    }
  }

  public notifyBackendOffline(errorMsg?: string) {
    if (this.isRealMode) {
      this.addLog('WARNING', `[FALLBACK CẢNH BÁO] Mất kết nối tới Backend Python: ${errorMsg || 'Connection Refused'}. Chuyển sang mô phỏng dự phòng.`);
    }
    this.isRealMode = false;
    this.backendConnected = false;
    this.controllerConnected = false;
    this.activeSwitches = 0;
    this.dataSource = 'OFFLINE_FALLBACK';
    this.statusMessage = errorMsg || 'Không kết nối được Backend Python (:8000). Đang chạy chế độ mô phỏng fallback.';
  }

  public pushRealMetric(real: {
    status?: string;
    is_controller_connected?: boolean;
    active_switches?: number;
    has_ai_checkpoint?: boolean;
    current_bandwidth: number;
    predicted_bandwidth: number;
    latency_ms: number;
    packet_loss: number;
    active_path: 'PRIMARY' | 'BACKUP' | string;
    mode: 'AUTO_AI' | 'MANUAL' | string;
    surge_active: boolean;
    surge_threshold_ratio?: number;
    surge_threshold_mbps?: number;
    primary_capacity_mbps?: number;
    backup_capacity_mbps?: number;
  }) {
    if (!real) return;

    this.isRealMode = true;
    this.lastRealTime = Date.now();
    this.backendConnected = true;
    this.controllerConnected = Boolean(real.is_controller_connected);
    this.activeSwitches = Number(real.active_switches || 0);
    this.hasAiCheckpoint = Boolean(real.has_ai_checkpoint);
    this.dataSource = this.controllerConnected ? 'LIVE_SDN' : 'BACKEND_NO_CONTROLLER';
    this.statusMessage = this.controllerConnected 
      ? `Đã kết nối Ryu Controller (${this.activeSwitches} Switch OpenFlow online)` 
      : 'Backend online nhưng chưa kết nối được Ryu Controller (cổng 8080)';

    this.activePath = real.active_path === 'BACKUP' ? 'BACKUP' : 'PRIMARY';
    this.isSpikeActive = real.surge_active;
    if (real.mode === 'AUTO_AI' || real.mode === 'MANUAL') {
      this.mode = real.mode;
    }
    if (typeof real.primary_capacity_mbps === 'number' && real.primary_capacity_mbps > 0) {
      this.primaryCapacity = real.primary_capacity_mbps;
    }
    if (typeof real.backup_capacity_mbps === 'number' && real.backup_capacity_mbps > 0) {
      this.backupCapacity = real.backup_capacity_mbps;
    }
    if (typeof real.surge_threshold_ratio === 'number') {
      this.surgeThresholdRatio = real.surge_threshold_ratio;
    }
    if (typeof real.surge_threshold_mbps === 'number') {
      this.congestionThresholdMbps = real.surge_threshold_mbps;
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
      isReal: true,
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
      surgeThresholdRatio: this.surgeThresholdRatio,
      congestionThresholdMbps: this.congestionThresholdMbps,
      backendConnected: this.backendConnected,
      controllerConnected: this.controllerConnected,
      activeSwitches: this.activeSwitches,
      hasAiCheckpoint: this.hasAiCheckpoint,
      dataSource: this.dataSource,
      statusMessage: this.statusMessage,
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

