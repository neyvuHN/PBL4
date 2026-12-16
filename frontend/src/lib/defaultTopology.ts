// WARNING: HARDCODED / MOCK / FALLBACK - [FRONTEND_OFFLINE_TOPOLOGY]
/**
 * Default Enterprise Topology Specification (topo_v1)
 * Cung cấp dữ liệu Topo chuẩn 34 thiết bị (17 Switch + 17 Host) và cấu hình 6 Zones
 * Dùng làm fallback khi Python FastAPI hoặc Ryu Controller chưa khởi động.
 */

export interface TopologyZone {
  id: string;
  name: string;
  order: number;
  color: string;
  color_hex?: string;
  description?: string;
}

export interface TopologyNode {
  id: string;
  dpid?: string | null;
  label: string;
  sublabel?: string | null;
  type: 'host' | 'switch' | 'core' | 'firewall' | 'lb' | 'server' | 'wan' | string;
  zone: string;
  ip?: string | null;
  mac?: string | null;
  status: 'online' | 'offline' | 'unverified';
  load_percent: number;
  is_unconfigured: boolean;
  warning_message?: string | null;
  color_hex?: string | null;
  x?: number;
  y?: number;
}

export interface TopologyLink {
  id: string;
  source: string;
  target: string;
  src_port?: number | null;
  dst_port?: number | null;
  capacity?: string | null;
  delay?: string | null;
  rtt_ms?: number | null;
  loss_pct?: number | null;
  current_traffic_mbps: number;
  is_congested: boolean;
  is_bidirectional: boolean;
  role?: string | null;
  status?: 'up' | 'down' | string;
  is_down?: boolean;
  discovery_status?: 'DISCOVERED' | 'EXPECTED' | 'DOWN' | 'FALLBACK_DEFAULT' | string;
  is_stale?: boolean;
  predicted_risk?: boolean;
  is_unconfigured?: boolean;
  warning_message?: string;
}

export interface ActiveFlowLink {
  from: string;
  to: string;
}

export interface ActiveFlowPath {
  flow_id: string;
  source: string;
  target: string;
  links: ActiveFlowLink[];
  routing_state?: 'DEFAULT' | 'STEERED' | 'IDLE' | string;
  active_path_id?: string;
  path_nodes?: string[];
  state: 'DEFAULT_PATH' | 'STEERED_PATH' | 'CONGESTED' | string;
  highlight_color: string;
  used_flow_rules?: boolean;
}

export interface TopologyData {
  timestamp: number;
  is_live_connected: boolean;
  is_fallback?: boolean;
  is_stale?: boolean;
  zones: TopologyZone[];
  warnings: string[];
  nodes: TopologyNode[];
  links: TopologyLink[];
  active_flow_paths: ActiveFlowPath[];
}

export const DEFAULT_ZONES: TopologyZone[] = [
  { id: 'DMZ', name: 'DMZ / Internet Edge', order: 1, color: 'blue', color_hex: '#06b6d4' },
  { id: 'REMOTE_A', name: 'Remote Branch Site A', order: 2, color: 'emerald', color_hex: '#10b981' },
  { id: 'REMOTE_B', name: 'Remote Branch Site B', order: 2, color: 'purple', color_hex: '#a855f7' },
  { id: 'WAN', name: 'SDN Multipath WAN', order: 3, color: 'amber', color_hex: '#f59e0b' },
  { id: 'MAIN_OFFICE', name: 'Main Site Core LAN', order: 4, color: 'indigo', color_hex: '#6366f1' },
  { id: 'DATA_CENTER', name: 'Enterprise Data Center', order: 5, color: 'cyan', color_hex: '#3b82f6' },
  { id: 'UNASSIGNED', name: 'Discovered / Unassigned Zone', order: 6, color: 'gray', color_hex: '#64748b' },
];

export const DEFAULT_NODES: TopologyNode[] = [
  // 1. DMZ & Edge (order 1)
  { id: 'ext_usr', label: 'External User', sublabel: 'Internet Client', type: 'host', zone: 'DMZ', ip: '10.0.1.10', mac: '00:00:00:00:01:10', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'ext_traf', label: 'Ext Traffic Gen', sublabel: 'Surge Src', type: 'host', zone: 'DMZ', ip: '10.0.1.20', mac: '00:00:00:00:01:20', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_cloud', label: 'Cloud Service', sublabel: 'Public SaaS / AWS', type: 'cloud', zone: 'DMZ', ip: '10.0.1.30', mac: '00:00:00:00:01:30', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's1', dpid: '0000000000000001', label: 'ISP / Internet GW', sublabel: 'Edge S1', type: 'switch', zone: 'DMZ', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's2', dpid: '0000000000000002', label: 'Edge Router', sublabel: 'Gateway S2', type: 'switch', zone: 'DMZ', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's3', dpid: '0000000000000003', label: 'Firewall Gateway', sublabel: 'Security S3', type: 'firewall', zone: 'DMZ', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's4', dpid: '0000000000000004', label: 'OVS Edge SW', sublabel: 'DMZ Switch S4', type: 'switch', zone: 'DMZ', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's5', dpid: '0000000000000005', label: 'Load Balancer', sublabel: 'Reverse Proxy S5', type: 'lb', zone: 'DMZ', status: 'unverified', load_percent: 0, is_unconfigured: false },

  // 2. REMOTE SITE A (order 2)
  { id: 'h_a1', label: 'Employee A1', sublabel: 'Branch Site A', type: 'host', zone: 'REMOTE_A', ip: '10.0.5.10', mac: '00:00:00:00:05:10', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_a2', label: 'Employee A2', sublabel: 'Branch Site A', type: 'host', zone: 'REMOTE_A', ip: '10.0.5.20', mac: '00:00:00:00:05:20', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_traf_a', label: 'TrafGen A', sublabel: 'Spike Src A', type: 'host', zone: 'REMOTE_A', ip: '10.0.5.30', mac: '00:00:00:00:05:30', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's11', dpid: '000000000000000b', label: 'Access SW A', sublabel: 'Site A S11', type: 'switch', zone: 'REMOTE_A', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's12', dpid: '000000000000000c', label: 'Edge SW A', sublabel: 'WAN Ingress S12', type: 'switch', zone: 'REMOTE_A', status: 'unverified', load_percent: 0, is_unconfigured: false },

  // 3. REMOTE SITE B (order 2)
  { id: 'h_b1', label: 'Employee B1', sublabel: 'Branch Site B', type: 'host', zone: 'REMOTE_B', ip: '10.0.6.10', mac: '00:00:00:00:06:10', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_b2', label: 'Employee B2', sublabel: 'Branch Site B', type: 'host', zone: 'REMOTE_B', ip: '10.0.6.20', mac: '00:00:00:00:06:20', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_traf_b', label: 'TrafGen B', sublabel: 'Spike Src B', type: 'host', zone: 'REMOTE_B', ip: '10.0.6.30', mac: '00:00:00:00:06:30', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's13', dpid: '000000000000000d', label: 'Access SW B', sublabel: 'Site B S13', type: 'switch', zone: 'REMOTE_B', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's14', dpid: '000000000000000e', label: 'Edge SW B', sublabel: 'WAN Ingress S14', type: 'switch', zone: 'REMOTE_B', status: 'unverified', load_percent: 0, is_unconfigured: false },

  // 4. WAN (order 3)
  { id: 's15', dpid: '000000000000000f', label: 'WAN1 (Path A)', sublabel: '20Mbps • 20ms', type: 'wan', zone: 'WAN', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's16', dpid: '0000000000000010', label: 'WAN2 (Path B)', sublabel: '50Mbps • 10ms', type: 'wan', zone: 'WAN', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's17', dpid: '0000000000000011', label: 'WAN3 (Backup)', sublabel: '10Mbps • 30ms', type: 'wan', zone: 'WAN', status: 'unverified', load_percent: 0, is_unconfigured: false },

  // 5. MAIN OFFICE (order 4)
  { id: 'h_hr', label: 'HR Workstation', sublabel: 'Employee LAN', type: 'host', zone: 'MAIN_OFFICE', ip: '10.0.3.10', mac: '00:00:00:00:03:10', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_sales', label: 'Sales Workstation', sublabel: 'Employee LAN', type: 'host', zone: 'MAIN_OFFICE', ip: '10.0.3.20', mac: '00:00:00:00:03:20', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_it', label: 'IT Workstation', sublabel: 'Employee LAN', type: 'host', zone: 'MAIN_OFFICE', ip: '10.0.3.30', mac: '00:00:00:00:03:30', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's6', dpid: '0000000000000006', label: 'Office Access SW', sublabel: 'LAN S6', type: 'switch', zone: 'MAIN_OFFICE', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's7', dpid: '0000000000000007', label: 'Core SDN SW1', sublabel: 'Master Core', type: 'core', zone: 'MAIN_OFFICE', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's8', dpid: '0000000000000008', label: 'Core SDN SW2', sublabel: 'Backup Core', type: 'core', zone: 'MAIN_OFFICE', status: 'unverified', load_percent: 0, is_unconfigured: false },

  // 6. DATA CENTER (order 5)
  { id: 's9', dpid: '0000000000000009', label: 'DC SDN SW1', sublabel: 'Public Services', type: 'core', zone: 'DATA_CENTER', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 's10', dpid: '000000000000000a', label: 'DC SDN SW2', sublabel: 'Internal Services', type: 'core', zone: 'DATA_CENTER', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_web1', label: 'Web Server 1', sublabel: 'Public HTTP', type: 'server', zone: 'DATA_CENTER', ip: '10.0.4.11', mac: '00:00:00:00:04:11', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_web2', label: 'Web Server 2', sublabel: 'Public HTTP', type: 'server', zone: 'DATA_CENTER', ip: '10.0.4.12', mac: '00:00:00:00:04:12', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_app', label: 'App Server', sublabel: 'API Backend', type: 'server', zone: 'DATA_CENTER', ip: '10.0.4.13', mac: '00:00:00:00:04:13', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_db', label: 'Database Server', sublabel: 'PostgreSQL Master', type: 'server', zone: 'DATA_CENTER', ip: '10.0.4.21', mac: '00:00:00:00:04:21', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_erp', label: 'ERP Server', sublabel: 'Internal Core', type: 'server', zone: 'DATA_CENTER', ip: '10.0.4.22', mac: '00:00:00:00:04:22', status: 'unverified', load_percent: 0, is_unconfigured: false },
  { id: 'h_fileser', label: 'File Server', sublabel: 'NFS Storage', type: 'server', zone: 'DATA_CENTER', ip: '10.0.4.23', mac: '00:00:00:00:04:23', status: 'unverified', load_percent: 0, is_unconfigured: false },
];

export const DEFAULT_LINKS: TopologyLink[] = [
  // DMZ & External
  { id: 'link_ext_usr_s1', source: 'ext_usr', target: 's1', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_ext_traf_s1', source: 'ext_traf', target: 's1', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_h_cloud_s1', source: 'h_cloud', target: 's1', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_s1_s2', source: 's1', target: 's2', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s2_s3', source: 's2', target: 's3', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s3_s4', source: 's3', target: 's4', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s4_s5', source: 's4', target: 's5', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s4_s7', source: 's4', target: 's7', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s4_s8', source: 's4', target: 's8', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },

  // Remote Site A
  { id: 'link_h_a1_s11', source: 'h_a1', target: 's11', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_h_a2_s11', source: 'h_a2', target: 's11', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_h_traf_a_s11', source: 'h_traf_a', target: 's11', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_s11_s12', source: 's11', target: 's12', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },

  // Remote Site B
  { id: 'link_h_b1_s13', source: 'h_b1', target: 's13', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_h_b2_s13', source: 'h_b2', target: 's13', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_h_traf_b_s13', source: 'h_traf_b', target: 's13', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_s13_s14', source: 's13', target: 's14', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },

  // Multipath WAN Links from Remote Edge SW A (s12)
  { id: 'link_s12_s15', source: 's12', target: 's15', capacity: '20M', delay: '20ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_PRIMARY_A' },
  { id: 'link_s12_s16', source: 's12', target: 's16', capacity: '50M', delay: '10ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_PRIMARY_B' },
  { id: 'link_s12_s17', source: 's12', target: 's17', capacity: '10M', delay: '30ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_BACKUP' },

  // Multipath WAN Links from Remote Edge SW B (s14)
  { id: 'link_s14_s15', source: 's14', target: 's15', capacity: '20M', delay: '20ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_BRANCH_B_A' },
  { id: 'link_s14_s16', source: 's14', target: 's16', capacity: '50M', delay: '10ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_BRANCH_B_B' },
  { id: 'link_s14_s17', source: 's14', target: 's17', capacity: '10M', delay: '30ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_BRANCH_B_BACKUP' },

  // WAN to Main Site Core
  { id: 'link_s15_s7', source: 's15', target: 's7', capacity: '20M', delay: '20ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_CORE1' },
  { id: 'link_s15_s8', source: 's15', target: 's8', capacity: '20M', delay: '20ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_CORE2' },
  { id: 'link_s16_s7', source: 's16', target: 's7', capacity: '50M', delay: '10ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_CORE1' },
  { id: 'link_s16_s8', source: 's16', target: 's8', capacity: '50M', delay: '10ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_CORE2' },
  { id: 'link_s17_s7', source: 's17', target: 's7', capacity: '10M', delay: '30ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_CORE1' },
  { id: 'link_s17_s8', source: 's17', target: 's8', capacity: '10M', delay: '30ms', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_CORE2' },

  // Main Office LAN
  { id: 'link_h_hr_s6', source: 'h_hr', target: 's6', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_h_sales_s6', source: 'h_sales', target: 's6', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_h_it_s6', source: 'h_it', target: 's6', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
  { id: 'link_s6_s7', source: 's6', target: 's7', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s6_s8', source: 's6', target: 's8', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },

  // Data Center Links
  { id: 'link_s5_s9', source: 's5', target: 's9', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s5_s10', source: 's5', target: 's10', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s7_s9', source: 's7', target: 's9', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s7_s10', source: 's7', target: 's10', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s8_s9', source: 's8', target: 's9', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s8_s10', source: 's8', target: 's10', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s9_s10', source: 's9', target: 's10', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },

  // DC Servers
  { id: 'link_s9_h_web1', source: 's9', target: 'h_web1', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s9_h_web2', source: 's9', target: 'h_web2', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s9_h_app', source: 's9', target: 'h_app', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s10_h_db', source: 's10', target: 'h_db', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s10_h_erp', source: 's10', target: 'h_erp', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
  { id: 'link_s10_h_fileser', source: 's10', target: 'h_fileser', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
];

export function getDefaultActiveFlowPaths(activePathId?: string): ActiveFlowPath[] {
  // Trạng thái tĩnh mặc định khi chưa có kịch bản/lưu lượng hoạt động là danh sách rỗng (Idle Network)
  return [];
}

export function getDefaultTopology(activePathId: string = 'DEFAULT'): TopologyData {
  return {
    timestamp: Date.now() / 1000,
    is_live_connected: false,
    is_fallback: true,
    zones: DEFAULT_ZONES,
    warnings: [
      'CẢNH BÁO NGOẠI TUYẾN: Đang hiển thị Topology tĩnh dự phòng (topo_v1). Chưa kết nối Ryu Controller / Mininet để quét LLDP/ARP.',
    ],
    nodes: DEFAULT_NODES,
    links: DEFAULT_LINKS,
    active_flow_paths: getDefaultActiveFlowPaths(activePathId),
  };
}
