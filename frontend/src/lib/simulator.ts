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
  private primaryCapacity: number = 80; // Mbps
  private backupCapacity: number = 80; // Mbps
  private normalCountAfterSpike: number = 0;

  constructor() {
    this.initHistory();
    this.addLog('INFO', 'Hệ thống giám sát SDN & AI Predictor đã khởi tạo thành công.');
  }

  private initHistory() {
    const now = Date.now();
    for (let i = 25; i >= 0; i--) {
      const time = new Date(now - i * 1000).toLocaleTimeString();
      const base = 20 + Math.sin(i / 3) * 5 + (Math.random() * 4 - 2);
      this.history.push({
        timestamp: time,
        actualBandwidth: Math.max(5, Number(base.toFixed(1))),
        predictedBandwidth: Math.max(5, Number((base + 2).toFixed(1))),
        latency: 12 + Math.floor(Math.random() * 3),
        packetLoss: 0.1,
        primaryPathLoad: Number(((base / this.primaryCapacity) * 100).toFixed(1)),
        backupPathLoad: 0,
      });
    }
  }

  public tick(): NetworkMetric {
    const now = new Date().toLocaleTimeString();
    const lastMetric = this.history[this.history.length - 1] || { actualBandwidth: 25 };

    // 1. Compute Actual Traffic
    let noise = (Math.random() * 6 - 3);
    let targetTraffic = 25 + noise;

    if (this.isSpikeActive) {
      targetTraffic = this.spikeMagnitude + (Math.random() * 15 - 7.5);
    }

    // Smooth transition
    const actualBandwidth = Number(
      (lastMetric.actualBandwidth * 0.4 + targetTraffic * 0.6).toFixed(1)
    );

    // 2. AI Time-Series Predictor (Holt-Winters / Trend extrapolation)
    const recentWindow = this.history.slice(-5).map(h => h.actualBandwidth);
    const trend = recentWindow.length >= 2 
      ? (recentWindow[recentWindow.length - 1] - recentWindow[0]) / recentWindow.length 
      : 0;
    
    // AI predicts T+5s ahead
    let predicted = actualBandwidth + (trend * 3.5);
    if (this.isSpikeActive && actualBandwidth > 50) {
      predicted += 15; // AI anticipates peak surge
    }
    const predictedBandwidth = Number(Math.max(5, predicted).toFixed(1));

    // 3. Compute Latency & Packet Loss based on active path capacity
    let activeCap = this.activePath === 'PRIMARY' ? this.primaryCapacity : this.backupCapacity;
    if (this.activePolicy === 'QOS_SCALE' && this.activePath === 'PRIMARY') {
      activeCap = 150; // Dynamic QoS scaling
    }

    let loadRatio = actualBandwidth / activeCap;
    let latency = Math.round(10 + Math.pow(loadRatio, 2.5) * 45);
    let packetLoss = loadRatio > 1.0 ? Number(((loadRatio - 0.95) * 12).toFixed(1)) : 0.1;

    // 4. Auto-Orchestration Logic
    const CONGESTION_THRESHOLD = 75; // Mbps

    if (this.mode === 'AUTO_AI') {
      // Trigger condition: AI predicts traffic > threshold in near future OR actual load > 90%
      if ((predictedBandwidth > CONGESTION_THRESHOLD || actualBandwidth > CONGESTION_THRESHOLD) && this.activePolicy === 'NORMAL') {
        this.executePolicy('REROUTE', 'AI Predictor phát hiện nguy cơ nghẽn tải (Tải dự báo > 75 Mbps).');
      }

      // Auto normalization: If traffic is normal for > 8 ticks after spike disabled, revert to primary
      if (!this.isSpikeActive && this.activePolicy !== 'NORMAL') {
        this.normalCountAfterSpike++;
        if (this.normalCountAfterSpike >= 8) {
          this.executePolicy('NORMAL', 'Lưu lượng mạng đã ổn định. Khôi phục về tuyến chính Primary Path.');
          this.normalCountAfterSpike = 0;
        }
      } else {
        this.normalCountAfterSpike = 0;
      }
    }

    // 5. Update Path Loads
    let primaryLoad = 0;
    let backupLoad = 0;
    if (this.activePath === 'PRIMARY') {
      primaryLoad = Number(Math.min(100, (actualBandwidth / activeCap) * 100).toFixed(1));
      backupLoad = 5;
    } else {
      backupLoad = Number(Math.min(100, (actualBandwidth / this.backupCapacity) * 100).toFixed(1));
      primaryLoad = 5;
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
        reason || 'Đã nâng hạn ngạch băng thông tuyến Primary từ 80Mbps lên 150Mbps.'
      );
    } else {
      this.activePath = 'PRIMARY';
      this.addLog('INFO', 'KHÔI PHỤC TRẠNG THÁI', reason || 'Khôi phục chính sách mặc định (Normal Mode).');
    }
  }

  public setSpike(active: boolean) {
    this.isSpikeActive = active;
    if (active) {
      this.addLog('WARNING', 'CẢNH BÁO LƯU LƯỢNG TĂNG ĐỘT BIẾN', 'Đã kích hoạt giả lập sinh lưu lượng tải cao (Traffic Surge/Spike ~100 Mbps).');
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

  public getState() {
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
  // Tick every second
  setInterval(() => {
    globalStore.simulator?.tick();
  }, 1000);
}

export const simulator = globalStore.simulator;
