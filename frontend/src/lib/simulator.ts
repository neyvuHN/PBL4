import { NETWORK_DEFAULTS } from './constants';

export interface NetworkMetric {
  timestamp: string;
  actualBandwidth: number; // Mbps
  predictedBandwidth: number; // Mbps at T+5s
  latency: number; // ms
  packetLoss: number; // %
  pathLoad: number; // %
  primaryPathLoad?: number; // legacy compat
  backupPathLoad?: number; // legacy compat
  isReal?: boolean;
}

export interface LogEntry {
  id: string;
  timestamp: string;
  type: 'INFO' | 'WARNING' | 'ORCHESTRATE' | 'SUCCESS';
  message: string;
  details?: string;
}

export interface PathInfo {
  path_id: string;
  label: string;
  sublabel?: string;
  capacity_mbps: number;
  base_delay_ms: number;
  ospf_cost: number;
}

export type RoutingPath = 'PRIMARY' | 'BACKUP' | string;
export type PolicyMode = 'AUTO_AI' | 'MANUAL';
export type ActivePolicy = 'NORMAL' | 'REROUTE' | 'QOS_SCALE';
export type NetworkDataSource = 'LIVE_SDN' | 'BACKEND_NO_CONTROLLER' | 'OFFLINE_FALLBACK';

/**
 * NetworkTelemetryStore (trước đây là NetworkSimulator)
 * Tuân thủ nghiêm ngặt Principle II và Principle VIII của Constitution:
 * - Không sinh số ngẫu nhiên hoặc hàm toán học giả lập (No Math.sin / Math.random mock metrics).
 * - Không silent fallback khi offline (minh bạch trạng thái OFFLINE / DISCONNECTED).
 * - Không hardcode năng lực thiết bị hoặc đường truyền topo cũ (S1->S3).
 */
class NetworkTelemetryStore {
  private history: NetworkMetric[] = [];
  private logs: LogEntry[] = [];
  private isSpikeActive: boolean = false;
  private activePath: RoutingPath = 'PRIMARY';
  private activePathId: string = 'DEFAULT';
  private routingState: 'DEFAULT' | 'STEERED' | 'IDLE' | string = 'DEFAULT';
  private availablePaths: PathInfo[] = [];
  private activePathCapacity: number = NETWORK_DEFAULTS.DEFAULT_CAPACITY_MBPS;
  private mode: PolicyMode = 'AUTO_AI';
  private activePolicy: ActivePolicy = 'NORMAL';
  private primaryCapacity: number = NETWORK_DEFAULTS.PRIMARY_CAPACITY_MBPS; // 50M (WAN2 s16)
  private backupCapacity: number = NETWORK_DEFAULTS.BACKUP_CAPACITY_MBPS;   // 10M (WAN3 s17)
  private surgeThresholdRatio: number = NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO; // 0.85
  private congestionThresholdMbps: number = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS; // 42.5M
  private isRealMode: boolean = false;
  private lastRealTime: number = 0;
  private backendConnected: boolean = false;
  private controllerConnected: boolean = false;
  private activeSwitches: number = 0;
  private hasAiCheckpoint: boolean = false;
  private dataSource: NetworkDataSource = 'OFFLINE_FALLBACK';
  private statusMessage: string = 'Đang khởi tạo kết nối tới Backend Python (FastAPI cổng 8000)...';

  constructor() {
    this.addLog('INFO', 'Hệ thống quản lý trạng thái Telemetry SDN & AI đã khởi tạo.');
  }

  public tick(): NetworkMetric | null {
    if (this.isRealMode && Date.now() - this.lastRealTime > 5000) {
      this.isRealMode = false;
      this.notifyBackendOffline('Hết thời gian chờ dữ liệu từ Backend Python (> 5s).');
    }
    return this.history[this.history.length - 1] || null;
  }

  public executePolicy(policy: ActivePolicy, reason?: string, targetPathId?: string) {
    this.activePolicy = policy;
    if (policy === 'REROUTE') {
      this.activePath = 'BACKUP';
      this.routingState = 'STEERED';
      if (targetPathId) this.activePathId = targetPathId;
      this.addLog(
        'ORCHESTRATE',
        'ĐIỀU PHỐI BẺ TUYẾN (REROUTE)',
        reason || `Đã chuyển luồng dữ liệu sang tuyến thay thế [${this.activePathId}].`
      );
    } else if (policy === 'QOS_SCALE') {
      this.activePath = 'PRIMARY';
      this.addLog(
        'ORCHESTRATE',
        'ĐIỀU PHỐI QoS (BANDWIDTH SHAPING)',
        reason || 'Đã áp dụng chính sách điều tiết QoS hàng đợi trên tuyến mạng.'
      );
    } else {
      this.activePath = 'PRIMARY';
      this.routingState = 'DEFAULT';
      if (targetPathId) this.activePathId = targetPathId;
      this.addLog(
        'INFO',
        'KHÔI PHỤC TUYẾN MẶC ĐỊNH (RESTORE)',
        reason || `Khôi phục luồng dữ liệu về tuyến mặc định [${this.activePathId}].`
      );
    }
  }

  public setSpike(active: boolean) {
    this.isSpikeActive = active;
    if (active) {
      this.addLog('WARNING', 'CẢNH BÁO LƯU LƯỢNG TĂNG ĐỘT BIẾN', 'Đã kích hoạt chế độ kiểm thử luồng tải cao (Surge Traffic Test).');
    } else {
      this.addLog('INFO', 'DỪNG TẢI ĐỘT BIẾN', 'Lưu lượng thử nghiệm đột biến đã dừng.');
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
    if (this.isRealMode || this.backendConnected) {
      this.addLog('WARNING', 'MẤT KẾT NỐI BACKEND', `Backend Python không phản hồi: ${errorMsg || 'Connection Refused'}.`);
    }
    this.isRealMode = false;
    this.backendConnected = false;
    this.controllerConnected = false;
    this.activeSwitches = 0;
    this.dataSource = 'OFFLINE_FALLBACK';
    this.statusMessage = errorMsg || 'Không kết nối được Backend Python (:8000). Vui lòng kiểm tra dịch vụ backend.';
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
    active_path_id?: string;
    routing_state?: 'DEFAULT' | 'STEERED' | 'IDLE' | string;
    available_paths?: PathInfo[];
    active_path_capacity_mbps?: number;
    active_path?: 'PRIMARY' | 'BACKUP' | string;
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

    if (real.available_paths && Array.isArray(real.available_paths)) {
      this.availablePaths = real.available_paths;
    }

    if (real.active_path_id) {
      this.activePathId = real.active_path_id;
    }
    if (real.routing_state) {
      this.routingState = real.routing_state;
    } else if (real.active_path === 'BACKUP') {
      this.routingState = 'STEERED';
    } else {
      this.routingState = 'DEFAULT';
    }

    this.activePath = this.routingState === 'STEERED' ? 'BACKUP' : 'PRIMARY';
    this.isSpikeActive = Boolean(real.surge_active);
    if (real.mode === 'AUTO_AI' || real.mode === 'MANUAL') {
      this.mode = real.mode;
    }
    if (typeof real.active_path_capacity_mbps === 'number' && real.active_path_capacity_mbps > 0) {
      this.activePathCapacity = real.active_path_capacity_mbps;
      this.primaryCapacity = real.active_path_capacity_mbps;
    } else if (typeof real.primary_capacity_mbps === 'number' && real.primary_capacity_mbps > 0) {
      this.primaryCapacity = real.primary_capacity_mbps;
      this.activePathCapacity = real.primary_capacity_mbps;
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
    if (this.routingState === 'STEERED') {
      this.activePolicy = 'REROUTE';
    } else {
      this.activePolicy = 'NORMAL';
    }

    const cap = this.activePathCapacity > 0 ? this.activePathCapacity : (this.activePath === 'PRIMARY' ? this.primaryCapacity : this.backupCapacity);
    const load = cap > 0 ? Number(Math.min(100, (real.current_bandwidth / cap) * 100).toFixed(1)) : 0;
    const now = new Date().toLocaleTimeString();

    const metric: NetworkMetric = {
      timestamp: now,
      actualBandwidth: Number(real.current_bandwidth.toFixed(1)),
      predictedBandwidth: Number(real.predicted_bandwidth.toFixed(1)),
      latency: Math.round(real.latency_ms),
      packetLoss: Number(real.packet_loss.toFixed(1)),
      pathLoad: load,
      primaryPathLoad: this.routingState === 'STEERED' ? 0 : load,
      backupPathLoad: this.routingState === 'STEERED' ? load : 0,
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
    return {
      history: this.history,
      logs: this.logs,
      isSpikeActive: this.isSpikeActive,
      activePath: this.activePath,
      activePathId: this.activePathId,
      routingState: this.routingState,
      availablePaths: this.availablePaths,
      activePathCapacity: this.activePathCapacity,
      capacity: this.activePathCapacity,
      mode: this.mode,
      activePolicy: this.activePolicy,
      primaryCapacity: this.primaryCapacity,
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

// Global singleton instance for network state telemetry store
const globalStore = global as unknown as { simulator?: NetworkTelemetryStore };
if (!globalStore.simulator) {
  globalStore.simulator = new NetworkTelemetryStore();
}

export const simulator = globalStore.simulator;
