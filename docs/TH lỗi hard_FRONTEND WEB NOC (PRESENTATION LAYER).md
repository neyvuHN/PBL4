# BÁO CÁO RÀ SOÁT TẦNG 3: FRONTEND WEB NOC (PRESENTATION LAYER)
## PHÂN TÍCH CHI TIẾT VI PHẠM NGUYÊN TẮC CONSTITUTION II & VIII (NHÓM 3.1: MOCK SIMULATOR & DỮ LIỆU TĨNH FALLBACK)

---

### TỔNG QUAN TẦNG 3 & DANH MỤC TẬP TRUNG
Căn cứ theo [data_flow_review_inventory.md](file:///home/pbl4/PBL4/docs/data_flow_review_inventory.md#L75-L88) và Hiến pháp dự án [constitution.md](file:///home/pbl4/PBL4/.specify/memory/constitution.md#L23-L117), Tầng 3 (Frontend Web NOC) chịu trách nhiệm hiển thị trực quan dữ liệu telemetry, trạng thái điều phối và đồ thị mạng cho người vận hành.

Trong giai đoạn chuẩn bị báo cáo ý tưởng (Proof-of-Concept ban đầu), hệ thống đã cài cắm các hàm toán học sinh sóng sin, số ngẫu nhiên, các tệp đồ thị tĩnh và các hằng số mặc định để "làm đẹp giao diện" và chạy demo độc lập khi chưa có Ryu Controller / Mininet. Tuy nhiên, theo **Hiến pháp PBL4 v1.1.0**, các thành phần này cấu thành các vi phạm nghiêm trọng và có tính hệ thống đối với:
* **Principle II (Topology Truthfulness & Device Capability Discipline):** Tính chân thực của Topology mạng và Kỷ luật năng lực thiết bị OpenFlow.
* **Principle VIII (Absolute Prohibition of Hardcoding, Silent Fallbacks & Mock Data - NON-NEGOTIABLE):** Cấm tuyệt đối Hardcoding, Nuốt lỗi/Fallback ngầm và Dữ liệu giả lập (Mock).

Nhóm **3.1. Mock Simulator & Dữ Liệu Tĩnh Fallback** gồm 3 tệp trung tâm:
1. [frontend/src/lib/simulator.ts](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts)
2. [frontend/src/lib/defaultTopology.ts](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts)
3. [frontend/src/lib/constants.ts](file:///home/pbl4/PBL4/frontend/src/lib/constants.ts)

---

### MA TRẬN TỔNG HỢP VI PHẠM NHÓM 3.1

```
+-------------------------------------------------------------------------------------------------------------------------------+
|                                                NHÓM 3.1: MOCK & FALLBACK MATRIX                                               |
+----------------------+----------------------------------------------------+---------------------------------------------------+
| Tệp nguồn            | Vi phạm Principle VIII (Hardcoding/Fallback/Mock)  | Vi phạm Principle II (Topology/Device Capability) |
+----------------------+----------------------------------------------------+---------------------------------------------------+
| simulator.ts         | - VIII.3: Tạo 26 metric ảo trong initHistory()     | - Log sai lệch mô hình toy topology S1->S3        |
|                      | - VIII.3: Sinh sóng sin Math.sin/random trong tick | - Giả định thiết bị tự scale QoS 150M phi lý      |
|                      | - VIII.3: Background interval 1s tự bơm mock       | - Thu hẹp mạng 6 zones thành 1 luồng nhị phân     |
|                      | - VIII.2/6: Tự chuyển sang mock khi backend timeout|                                                   |
|                      | - VIII.6: Tự bơm 26 mock nếu history rỗng          |                                                   |
|                      | - VIII.1: Hardcode spikeMagnitude 95M, chia cứng 50|                                                   |
|                      | - VIII.4: Không có warning annotation              |                                                   |
+----------------------+----------------------------------------------------+---------------------------------------------------+
| defaultTopology.ts   | - VIII.1: Hardcode 17 IP, 17 MAC, 17 DPID switch   | - Gán nhãn sai lệch: s3 (Firewall), s5 (LB),      |
|                      | - VIII.1: Hardcode 64 liên kết và dung lượng link  |   s2 (Edge Router) dù chỉ là OVS L2/L3 thông thường|
|                      | - VIII.3: Hardcode load_percent (8%-65%) cho 34 nút| - Che giấu trạng thái đứt link, switch offline    |
|                      | - VIII.3: Hardcode status='online' cho cả 34 nút   |   thực tế từ LLDP/ARP discovery                   |
|                      | - VIII.2/6: Cung cấp fallback tĩnh để UI vẽ đẹp    |                                                   |
|                      | - VIII.4: Không có warning annotation              |                                                   |
+----------------------+----------------------------------------------------+---------------------------------------------------+
| constants.ts         | - VIII.1: Hardcode PRIMARY_CAPACITY_MBPS = 50.0    | - Thu hẹp góc nhìn mạng về 2 tuyến WAN2/WAN3,     |
|                      | - VIII.1: Hardcode BACKUP_CAPACITY_MBPS = 10.0     |   phớt lờ WAN1 (20M) và các bottleneck Core 1Gbps,|
|                      | - VIII.1: Hardcode tỷ lệ 85%, 60% và ngưỡng 42.5M  |   DMZ 100Mbps                                     |
|                      | - VIII.1: Lây lan hardcode sang 8 component UI     |                                                   |
|                      | - VIII.4: Không có warning annotation              |                                                   |
+----------------------+----------------------------------------------------+---------------------------------------------------+
```

---

### PHẦN 1: RÀ SOÁT CHI TIẾT TỆP 1 - `frontend/src/lib/simulator.ts`

#### I. Phân tích vi phạm Principle VIII: Cấm Hardcoding, Silent Fallbacks & Mock Data

##### 1. Vi phạm Điều 3: Cấm tạo dữ liệu giả lập (No Mock Data)
* **Khởi tạo dữ liệu giả lập trong constructor ([simulator.ts#L54-L72](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L54-L72)):**
  Khi `NetworkSimulator` được instantiate, `constructor()` tự động gọi `this.initHistory()`. Hàm này tạo sẵn 26 mẫu telemetry ảo bằng các hàm toán học:
  ```typescript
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
  ```
  *Hậu quả:* Sinh ra toàn bộ lịch sử lưu lượng ảo, dự báo AI ảo, độ trễ và tải ảo mà không hề có bất kỳ gói tin thực tế nào từ SDN Ryu / Mininet.

* **Tự tính toán và bịa số liệu quan trắc mạng trong `tick()` ([simulator.ts#L95-L128](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L95-L128)):**
  Khi không ở chế độ `isRealMode`, hàm `tick()` tự động bịa ra toàn bộ chỉ số mạng:
  ```typescript
  // 1. Sinh băng thông thực tế giả lập
  let targetTraffic = 30;
  if (this.isSpikeActive) {
    targetTraffic = this.spikeMagnitude + (Math.random() * 12 - 6);
  } else {
    const timeFactor = Math.sin(Date.now() / 3500) * 8;
    targetTraffic = 34 + timeFactor + (Math.random() * 6 - 3);
  }
  const actualBandwidth = Number((lastMetric.actualBandwidth * 0.4 + targetTraffic * 0.6).toFixed(1));

  // 2. Tự bịa thuật toán dự báo AI (không dùng GRU/LSTM từ backend)
  let predicted = actualBandwidth + (trend * 3.5);
  if (this.isSpikeActive && actualBandwidth > 50) predicted += 15;
  const predictedBandwidth = Number(Math.max(0, predicted).toFixed(1));

  // 3. Tự bịa độ trễ và tỷ lệ rớt gói bằng công thức nội suy tùy tiện
  let latency = Math.round(10 + Math.pow(loadRatio, 2.5) * 45);
  let packetLoss = loadRatio > 1.0 ? Number(((loadRatio - 0.95) * 12).toFixed(1)) : 0.0;
  ```

* **Tiến trình sinh Mock tự động chạy ngầm vĩnh viễn ([simulator.ts#L348-L355](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L348-L355)):**
  File tự đăng ký một interval chạy ngầm mỗi 1 giây:
  ```typescript
  const globalStore = global as unknown as { simulator?: NetworkSimulator };
  if (!globalStore.simulator) {
    globalStore.simulator = new NetworkSimulator();
    setInterval(() => {
      globalStore.simulator?.tick();
    }, 1000);
  }
  ```
  Interval này liên tục bơm số liệu giả vào bộ nhớ server Next.js ngay cả khi Ryu Controller và Mininet chưa từng được bật.

---

##### 2. Vi phạm Điều 2 & Điều 6: Cấm Silent Fallback & Từ chối Fallback "làm đẹp giao diện"
* **Âm thầm quay về giả lập khi Backend mất kết nối quá 5 giây ([simulator.ts#L77-L89](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L77-L89)):**
  ```typescript
  if (this.isRealMode) {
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
  ```
  Khi mất kết nối telemetry thực tế từ backend, hệ thống không báo lỗi đứt kết nối mà âm thầm hạ cờ `isRealMode = false` để chạy code sinh dữ liệu giả. Ngoài ra, nếu lịch sử rỗng, hàm này âm thầm trả về một đối tượng mặc định tĩnh (`actualBandwidth: 30, predictedBandwidth: 33.5`).

* **Cơ chế `notifyBackendOffline` chuyển sang chế độ mô phỏng dự phòng ([simulator.ts#L231-L241](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L231-L241)):**
  ```typescript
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
  ```
  Khi API router bắt gặp backend offline, nó gọi `notifyBackendOffline()`, chuyển `dataSource = 'OFFLINE_FALLBACK'` nhưng vẫn giữ cho simulator tiếp tục `tick()` sinh số liệu để giao diện người dùng trông như đang hoạt động bình thường. Vi phạm trực tiếp Khoản 6: *"Never fail silently or substitute fake defaults to 'keep the UI pretty' or 'avoid showing empty states'"*.

* **Tự động bơm Mock khi mảng dữ liệu rỗng ([simulator.ts#L323-L325](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L323-L325)):**
  ```typescript
  public getState() {
    if (this.history.length === 0) {
      this.initHistory();
    }
    ...
  }
  ```
  Khi mạng nhàn rỗi hoặc chưa có metric thực, thay vì giữ mảng rỗng `[]` phản ánh đúng thực tế theo Khoản 6 (*"When the network is idle and has no active flows, services MUST return an empty flow list (`[]`), faithfully reflecting ground truth"*), nó lại tự động gọi `initHistory()` để tạo ra 26 mẫu giả lập.

---

##### 3. Vi phạm Điều 1: Cấm Hardcoding
* **Hardcode các ngưỡng và thông số lưu lượng giả:**
  - [simulator.ts#L31](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L31): `spikeMagnitude: number = 95; // Mbps`
  - [simulator.ts#L60](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L60), [simulator.ts#L66](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L66): Hardcode chia tĩnh cho `50` (`bw / 50`) để tính tải và độ trễ.
  - [simulator.ts#L96](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L96), [simulator.ts#L102](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L102), [simulator.ts#L136](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L136): Hardcode băng thông baseline `30`, `34` Mbps và ngưỡng phục hồi `actualBandwidth < 30`.
* **Thiếu cảnh báo bắt buộc theo Điều 4:** Không có bất kỳ chú thích `# WARNING: HARDCODED / MOCK / FALLBACK - [REASON]` nào tại các vị trí sinh mock hay fallback.

---

#### II. Phân tích vi phạm Principle II: Tính chân thực của Topology & Kỷ luật năng lực thiết bị

##### 1. Mô tả đường định tuyến sai lệch hoàn toàn với `network/topo_v1.py` ([simulator.ts#L182](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L182))
```typescript
public executePolicy(policy: ActivePolicy, reason?: string) {
  this.activePolicy = policy;
  if (policy === 'REROUTE') {
    this.activePath = 'BACKUP';
    this.addLog(
      'ORCHESTRATE',
      'TỰ ĐỘNG ĐIỀU PHỐI (AUTO-REROUTE)',
      reason || 'Đã chuyển luồng dữ liệu sang tuyến dự phòng Backup Path (S1 -> S3 -> Server H3).'
    );
  ...
```
* **Thực tế:** Topology chuẩn doanh nghiệp trong [topo_v1.py](file:///home/pbl4/PBL4/network/topo_v1.py) gồm 17 Switch (`s1` đến `s17`) và 17 Host (`h1` đến `h17`). Các switch tuyến WAN là `s14`, `s15`, `s16` (WAN2 Primary), `s17` (WAN3 Backup).
* Tuyến dữ liệu `S1 -> S3 -> Server H3` là **tàn dư của topology đồ chơi 3 nút (toy 3-switch)** từ giai đoạn demo sơ khai, hoàn toàn không phản ánh đúng cấu trúc mạng 34 nút của hệ thống.

##### 2. Giả định năng lực thiết bị viển vông (Device Capability Discipline) ([simulator.ts#L121-L123](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L121-L123), [L188-L190](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L188-L190), [L334](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L334))
```typescript
if (this.activePolicy === 'QOS_SCALE' && this.activePath === 'PRIMARY') {
  activeCap = 150;
}
...
} else if (policy === 'QOS_SCALE') {
  this.activePath = 'PRIMARY';
  this.addLog(
    'ORCHESTRATE',
    'TỰ ĐỘNG ĐIỀU PHỐI (QoS BANDWIDTH SCALING)',
    reason || 'Đã nâng hạn ngạch băng thông tuyến Primary từ 100Mbps lên 150Mbps.'
  );
...
primaryCapacity: this.activePolicy === 'QOS_SCALE' ? 150 : this.primaryCapacity,
```
* **Thực tế:** Trong [topo_v1.py](file:///home/pbl4/PBL4/network/topo_v1.py), đường WAN2 Primary chỉ có băng thông vật lý 50 Mbps. Link vật lý không thể tự nâng hạn ngạch lên 150 Mbps mà không có cấu hình Linux TC HTB rate-limiting hay hàng đợi OpenFlow thực tế hỗ trợ tại controller. Simulator đang tự gán cho thiết bị OpenFlow năng lực QoS giả tưởng.

##### 3. Bỏ qua cấu trúc 6 phân vùng mạng
Simulator đơn giản hóa toàn bộ mạng thành 1 luồng duy nhất (`primaryPathLoad` và `backupPathLoad`), bỏ qua phân vùng DMZ, HQ Core, DC, Branch A, Branch B đã quy định trong Principle II và Principle VI.


#### II. Các điểm còn tồn đọng vi phạm hoặc tiềm ẩn rủi ro trong `simulator.ts` hiện tại

Mặc dù các vi phạm lớn đã được dọn sạch, qua rà soát sâu từng dòng code hiện tại, trong [simulator.ts](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts) vẫn còn 3 điểm vi phạm / rủi ro theo Hiến pháp:

##### 1. Vi phạm Principle VIII.1 & VIII.4: Khởi tạo giá trị tĩnh và thiếu Annotation Tagging bắt buộc
* **Vị trí code:** [simulator.ts:L41-L44](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L41-L44)
  ```typescript
  private primaryCapacity: number = NETWORK_DEFAULTS.PRIMARY_CAPACITY_MBPS; // 50M (WAN2 s16)
  private backupCapacity: number = NETWORK_DEFAULTS.BACKUP_CAPACITY_MBPS;   // 10M (WAN3 s17)
  private surgeThresholdRatio: number = NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO; // 0.85
  private congestionThresholdMbps: number = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS; // 42.5M
  ```
* **Phân tích vi phạm:**
  * Các biến này nhận giá trị hardcoded từ `constants.ts`. Dù trong quá trình chạy, hàm `pushRealMetric()` sẽ ghi đè giá trị động nhận từ Backend (`real.primary_capacity_mbps`), nhưng ở trạng thái khởi tạo ban đầu (bootstrap), các giá trị này vẫn là hardcoded.
  * Theo **Principle VIII.4 (Mandatory Notification & Code Tagging)**: Mọi giá trị hardcoded hoặc fallback tạm thời bắt buộc phải có chú thích: `// WARNING: HARDCODED / MOCK / FALLBACK - [REASON]`. Hiện tại ở các dòng 41-44 chưa có chú thích này, vi phạm quy định về Annotation Tagging của Hiến pháp.

##### 2. Tiềm ẩn vi phạm Principle II: Kỷ luật năng lực thiết bị (Device Capability Discipline) với `QOS_SCALE`
* **Vị trí code:** [simulator.ts:L75-L81](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L75-L81)
  ```typescript
  } else if (policy === 'QOS_SCALE') {
    this.activePath = 'PRIMARY';
    this.addLog(
      'ORCHESTRATE',
      'ĐIỀU PHỐI QoS (BANDWIDTH SHAPING)',
      reason || 'Đã áp dụng chính sách điều tiết QoS hàng đợi trên tuyến WAN2 s16.'
    );
  }
  ```
* **Phân tích vi phạm:**
  * Principle II quy định: *"Scenarios MUST NOT assume logical labels ('Firewall', 'Load Balancer', 'Edge Router') perform packet filtering or load balancing unless actually implemented in the SDN/OpenFlow layer, and each scenario MUST document assumed versus active device behavior."*
  * Khi người dùng nhấn nút `QOS_SCALE` trên Web Control Panel, `simulator.ts` ghi log *"Đã áp dụng chính sách điều tiết QoS hàng đợi trên tuyến WAN2 s16"*, nhưng API backend [route.ts:L76-L84](file:///home/pbl4/PBL4/frontend/src/app/api/network/route.ts#L76-L84) chỉ hỗ trợ chuyển đổi giữa `REROUTE` và `RESTORE`, không hề gửi lệnh cấu hình Meter QoS OpenFlow xuống switch.
  * Việc này tạo ra ảo giác điều phối giả (Phantom Orchestration), vi phạm Principle II vì chức năng điều tiết QoS chưa thực sự được liên kết kích hoạt ở tầng điều khiển OpenFlow. Cần bổ sung cảnh báo `# WARNING: FALLBACK - [QOS_POLICY_UNVERIFIED_IN_OPENFLOW]` hoặc ghi chú rõ trong log là chính sách thử nghiệm giao diện.

##### 3. Tiềm ẩn vi phạm Principle II & VI: Đơn giản hóa tải thành nhị phân trong `pushRealMetric`
* **Vị trí code:** [simulator.ts:L201-L202](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L201-L202)
  ```typescript
  primaryPathLoad: this.activePath === 'PRIMARY' ? load : 0,
  backupPathLoad: this.activePath === 'BACKUP' ? load : 0,
  ```
* **Phân tích vi phạm:**
  * Khi luồng đi trên tuyến chính (`PRIMARY`), tải của tuyến dự phòng `backupPathLoad` bị gán cứng bằng `0`. Ngược lại, khi luồng đi trên `BACKUP`, `primaryPathLoad` bị gán cứng bằng `0`.
  * Thực tế trong mạng SDN, tuyến không tải luồng chính (inactive path) vẫn có thể có lưu lượng nền (ARP, LLDP, ICMP ping). Lý do tệp phải viết như vậy là vì API `/api/network/status` của Backend hiện chỉ trả về 1 chỉ số băng thông tổng thể `current_bandwidth` cho tuyến đang active, chưa phân tách Port Stats chi tiết của từng switch port s16/s17.
  * Việc gán số `0` mà không có chú thích giải trình vi phạm Principle VIII.4: Cần gắn nhãn cảnh báo `# WARNING: FALLBACK - [UNMEASURED_INACTIVE_PATH_ZEROED]` để làm rõ đây là giới hạn của API contract hiện tại, tránh gây hiểu lầm rằng cổng switch s17 hoàn toàn có 0 bps lưu lượng.



---

### PHẦN 2: RÀ SOÁT CHI TIẾT TỆP 2 - `frontend/src/lib/defaultTopology.ts`

#### I. Phân tích vi phạm Principle VIII: Cấm Hardcoding, Silent Fallbacks & Mock Data

##### 1. Vi phạm Điều 1: Cấm Hardcoding (No Hardcoding)
* **Hardcode toàn bộ 17 Host IPs và MAC addresses ([defaultTopology.ts#L89-L134](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts#L89-L134)):**
  ```typescript
  { id: 'ext_usr', label: 'External User', sublabel: 'Internet Client', type: 'host', zone: 'DMZ', ip: '10.0.1.10', mac: '00:00:00:00:01:10', status: 'online', load_percent: 15, is_unconfigured: false },
  { id: 'ext_traf', label: 'Ext Traffic Gen', sublabel: 'Surge Src', type: 'host', zone: 'DMZ', ip: '10.0.1.20', mac: '00:00:00:00:01:20', status: 'online', load_percent: 25, is_unconfigured: false },
  { id: 'h_a1', label: 'Employee A1', sublabel: 'Branch Site A', type: 'host', zone: 'REMOTE_A', ip: '10.0.5.10', mac: '00:00:00:00:05:10', status: 'online', load_percent: 10, is_unconfigured: false },
  { id: 'h_b1', label: 'Employee B1', sublabel: 'Branch Site B', type: 'host', zone: 'REMOTE_B', ip: '10.0.6.10', mac: '00:00:00:00:06:10', status: 'online', load_percent: 8, is_unconfigured: false },
  { id: 'h_web1', label: 'Web Server 1', sublabel: 'Public HTTP', type: 'server', zone: 'DATA_CENTER', ip: '10.0.4.11', mac: '00:00:00:00:04:11', status: 'online', load_percent: 45, is_unconfigured: false },
  ```
  Tất cả 17 host IP và MAC bị gán tĩnh trong mã nguồn thay vì đọc từ `network/topo_v1.py` hoặc bảng ARP dynamic discovery của Ryu Controller.

* **Hardcode toàn bộ 17 Switch DPIDs ([defaultTopology.ts#L92-L127](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts#L92-L127)):**
  ```typescript
  { id: 's1', dpid: '0000000000000001', label: 'ISP / Internet GW', ... },
  { id: 's7', dpid: '0000000000000007', label: 'Core SDN SW1', ... },
  { id: 's12', dpid: '000000000000000c', label: 'Edge SW A', ... },
  { id: 's16', dpid: '0000000000000010', label: 'WAN2 (Path B)', ... },
  { id: 's17', dpid: '0000000000000011', label: 'WAN3 (Backup)', ... },
  ```

* **Hardcode toàn bộ 64 liên kết mạng và dung lượng link ([defaultTopology.ts#L136-L201](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts#L136-L201)):**
  ```typescript
  export const DEFAULT_LINKS: TopologyLink[] = [
    { id: 'link_ext_usr_s1', source: 'ext_usr', target: 's1', capacity: '100M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'ACCESS' },
    { id: 'link_s1_s2', source: 's1', target: 's2', capacity: '1000M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'CORE' },
    { id: 'link_s12_s16', source: 's12', target: 's16', capacity: '50M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_PRIMARY_B' },
    { id: 'link_s12_s17', source: 's12', target: 's17', capacity: '10M', current_traffic_mbps: 0.0, is_congested: false, is_bidirectional: true, role: 'WAN_BACKUP' },
    ... // 64 links tĩnh
  ];
  ```
  *Quy định Hiến pháp VIII.1:* Cấm hardcode topology, liên kết và dung lượng link trong application logic. Tất cả phải được backend discovery và cung cấp qua API `/api/network/topology`.

---

##### 2. Vi phạm Điều 3: Cấm tạo dữ liệu giả lập (No Mock Data)
* **Gán sẵn mức tải giả tạo (`load_percent`) cho từng nút ([defaultTopology.ts#L89-L133](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts#L89-L133)):**
  Mỗi thiết bị trong mảng tĩnh đều được gán một số phần trăm tải ngẫu tạo:
  - `s12 (Edge SW A): load_percent: 45`
  - `s16 (WAN2): load_percent: 65`
  - `s7 (Core SDN SW1): load_percent: 55`
  - `s9 (DC SDN SW1): load_percent: 50`
  - `h_app (App Server): load_percent: 55`
  - `h_web1 (Web Server 1): load_percent: 45`
  *Hậu quả:* Khi frontend fallback về tệp này, các component Heatmap (`DeviceHeatmap.tsx`) và Bảng sử dụng thiết bị (`DeviceUtilizationTable.tsx`) sẽ hiển thị các thanh đo phần trăm tải và màu sắc cảnh báo y như đang có luồng giao thông thật đi qua mạng. Đây là Mock Data 100%.

* **Gán cứng trạng thái `status: 'online'` cho tất cả 34 nút ([defaultTopology.ts#L89-L133](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts#L89-L133)):**
  Dù Ryu Controller và Mininet chưa khởi chạy hoặc đã bị tắt (`Ctrl+C`), toàn bộ 17 switch và 17 host vẫn hiển thị chấm xanh `online`.

---

##### 3. Vi phạm Điều 2 & Điều 6: Cấm Silent Fallback & Rejection of "Safe Fallbacks"
* **Được tạo ra với mục đích duy nhất là làm "tấm nệm fallback" ([defaultTopology.ts#L2-L5](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts#L2-L5), [L208-L218](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts#L208-L218)):**
  ```typescript
  /**
   * Default Enterprise Topology Specification (topo_v1)
   * Cung cấp dữ liệu Topo chuẩn 34 thiết bị (17 Switch + 17 Host) và cấu hình 6 Zones
   * Dùng làm fallback khi Python FastAPI hoặc Ryu Controller chưa khởi động.
   */
  export function getDefaultTopology(activePath: 'PRIMARY' | 'BACKUP' = 'PRIMARY'): TopologyData {
    return {
      timestamp: Date.now() / 1000,
      is_live_connected: false,
      zones: DEFAULT_ZONES,
      warnings: [],
      nodes: DEFAULT_NODES,
      links: DEFAULT_LINKS,
      active_flow_paths: getDefaultActiveFlowPaths(activePath),
    };
  }
  ```
* **Tiêu thụ bởi các API Handlers có cơ chế nuốt lỗi:**
  Tại [frontend/src/app/api/network/topology/route.ts#L24-L28](file:///home/pbl4/PBL4/frontend/src/app/api/network/topology/route.ts#L24-L28):
  ```typescript
  } catch (err) {
    // Backend FastAPI hoặc Ryu offline -> Trả về default fallback topology
  }
  return NextResponse.json(getDefaultTopology('PRIMARY'));
  ```
  Và tại [frontend/src/app/api/network/route.ts#L38](file:///home/pbl4/PBL4/frontend/src/app/api/network/route.ts#L38):
  ```typescript
  const finalTopology = topologyData || getDefaultTopology(state.activePath);
  ```
  *Hậu quả:* Vi phạm trực tiếp Điều 6: *"Never fail silently or substitute fake defaults to 'keep the UI pretty' or 'avoid showing empty states'"*. Khi backend chết, thay vì trả lỗi `503` hoặc báo lỗi mất kết nối, hệ thống âm thầm đắp đồ thị tĩnh vào, đánh lừa người kiểm thử rằng mạng vẫn đang trực quan hóa bình thường.

* **Vi phạm Điều 4 (Thiếu Annotation Tagging):** Tệp không hề có comment `# WARNING: HARDCODED / MOCK / FALLBACK - [REASON]`.

---

#### II. Phân tích vi phạm Principle II: Tính chân thực của Topology & Kỷ luật năng lực thiết bị

##### 1. Giả định sai lệch về năng lực thiết bị (Device Capability Discipline) ([defaultTopology.ts#L93-L96](file:///home/pbl4/PBL4/frontend/src/lib/defaultTopology.ts#L93-L96))
```typescript
{ id: 's2', dpid: '0000000000000002', label: 'Edge Router', sublabel: 'Gateway S2', type: 'switch', zone: 'DMZ', status: 'online', load_percent: 25, is_unconfigured: false },
{ id: 's3', dpid: '0000000000000003', label: 'Firewall Gateway', sublabel: 'Security S3', type: 'firewall', zone: 'DMZ', status: 'online', load_percent: 30, is_unconfigured: false },
{ id: 's5', dpid: '0000000000000005', label: 'Load Balancer', sublabel: 'Reverse Proxy S5', type: 'lb', zone: 'DMZ', status: 'online', load_percent: 28, is_unconfigured: false },
```
* *Quy định Hiến pháp Principle II:* *"Scenarios MUST NOT assume logical labels ('Firewall', 'Load Balancer', 'Edge Router') perform packet filtering or load balancing unless actually implemented in the SDN/OpenFlow layer, and each scenario MUST document assumed versus active device behavior."*
* *Thực tế:* Switch `s3` không hề có iptables/stateful firewall engine trong Ryu Controller; `s5` không hề có reverse proxy / round-robin engine nào trong OpenFlow. Chúng chỉ là các switch OpenFlow thuần túy chuyển tiếp gói tin theo bảng Flow Table. Việc gán type `firewall` và `lb` làm người dùng ngộ nhận hệ thống có chức năng bảo mật và cân bằng tải.

##### 2. Che giấu sự cố đứt link và sai lệch trạng thái học Topology
Vì `DEFAULT_LINKS` chứa sẵn 64 link ở trạng thái hoàn hảo, nếu Ryu gặp sự cố mất gói LLDP hoặc cổng switch bị tắt (`link s12 s16 down`), việc fallback về đồ thị tĩnh này sẽ che giấu hoàn toàn sự cố vật lý, khiến người vận hành không phát hiện được lỗi mạng thực tế.

---

### PHẦN 3: RÀ SOÁT CHI TIẾT TỆP 3 - `frontend/src/lib/constants.ts`

#### I. Phân tích vi phạm Principle VIII: Cấm Hardcoding (Khoản 1 & Khoản 4)

##### 1. Hardcode toàn bộ hằng số mạng cốt lõi ([constants.ts#L7-L32](file:///home/pbl4/PBL4/frontend/src/lib/constants.ts#L7-L32))
```typescript
export const NETWORK_DEFAULTS = {
  // Băng thông các tuyến WAN chuẩn
  PRIMARY_CAPACITY_MBPS: 50.0, // Tuyến chính WAN2 s16
  BACKUP_CAPACITY_MBPS: 10.0,  // Tuyến dự phòng WAN3 s17
  
  // Tỷ lệ ngưỡng kích hoạt và phục hồi
  SURGE_THRESHOLD_RATIO: 0.85, // 85%
  RESTORE_RATIO: 0.60,         // 60%

  // Tính toán ngưỡng tự động (không hardcode số trần)
  get SURGE_THRESHOLD_MBPS(): number {
    return Number((this.PRIMARY_CAPACITY_MBPS * this.SURGE_THRESHOLD_RATIO).toFixed(1)); // 42.5
  },
  get RESTORE_THRESHOLD_MBPS(): number {
    return Number((this.PRIMARY_CAPACITY_MBPS * this.RESTORE_RATIO).toFixed(1)); // 30.0
  },
} as const;

export const THRESHOLD_SLIDER_CONFIG = {
  MIN_PERCENT: 50,  // Ngưỡng tối thiểu hợp lý (50%)
  MAX_PERCENT: 95,  // Ngưỡng tối đa an toàn (95%)
  STEP: 1,          // Bước nhảy 1%
} as const;
```
* *Quy định Hiến pháp VIII.1:* *"IP/MAC addresses, DPIDs, switch ports, link capacities, network topologies, thresholds, and flow paths MUST NOT be hardcoded in application logic, services, or controllers. All values must be dynamically discovered or read directly from the authoritative configuration files (`network/topo_v1.py`, `backend_ai/config/topology_metadata.json`, `network/config.py`)."*
* Dù phần comment có ghi *"Tính toán ngưỡng tự động (không hardcode số trần)"*, về bản chất đây vẫn là việc **hardcode công thức từ các con số cứng 50.0 và 0.85** mà không hề đọc từ tệp cấu hình thẩm quyền hay API backend.

---

##### 2. Rủi ro lây lan Hardcoding sang toàn bộ hệ thống (Propagation Chain)
Việc khai báo hằng số tĩnh ở `constants.ts` đã biến tệp này thành nguồn lây lan hardcoding sang **8 tệp khác** trong Frontend:

1. **[frontend/src/lib/simulator.ts:L45-L48](file:///home/pbl4/PBL4/frontend/src/lib/simulator.ts#L45-L48):**
   ```typescript
   private primaryCapacity: number = NETWORK_DEFAULTS.PRIMARY_CAPACITY_MBPS; // 50M
   private backupCapacity: number = NETWORK_DEFAULTS.BACKUP_CAPACITY_MBPS;   // 10M
   private surgeThresholdRatio: number = NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO; // 0.85
   private congestionThresholdMbps: number = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS; // 42.5M
   ```
   Simulator lấy trực tiếp các hằng số này để làm giá trị khởi tạo, khiến bản thân nó cũng bị hardcode theo.

2. **[frontend/src/components/MetricsCards.tsx:L17](file:///home/pbl4/PBL4/frontend/src/components/MetricsCards.tsx#L17):**
   ```typescript
   export const MetricsCards: React.FC<MetricsCardsProps> = ({
     currentMetric,
     capacity,
     threshold = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS // Hardcode fallback 42.5
   }) => {
   ```

3. **[frontend/src/components/TrafficChart.tsx:L38](file:///home/pbl4/PBL4/frontend/src/components/TrafficChart.tsx#L38):**
   ```typescript
   export const TrafficChart: React.FC<TrafficChartProps> = ({
     history,
     threshold = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS // Hardcode fallback 42.5
   }) => {
   ```

4. **[frontend/src/components/AiPredictionView.tsx:L20-L21](file:///home/pbl4/PBL4/frontend/src/components/AiPredictionView.tsx#L20-L21):**
   ```typescript
   export const AiPredictionView: React.FC<AiPredictionViewProps> = ({
     currentMetric,
     history,
     threshold = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS,     // 42.5
     thresholdRatio = NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO, // 0.85
   }) => {
   ```

5. **[frontend/src/components/SettingsModal.tsx](file:///home/pbl4/PBL4/frontend/src/components/SettingsModal.tsx) & [frontend/src/components/SettingsView.tsx](file:///home/pbl4/PBL4/frontend/src/components/SettingsView.tsx):**
   Dùng `THRESHOLD_SLIDER_CONFIG` để kẹp cứng giới hạn thanh trượt từ 50% đến 95%.

6. **[frontend/src/app/page.tsx:L183](file:///home/pbl4/PBL4/frontend/src/app/page.tsx#L183):**
   Fallback về `NETWORK_DEFAULTS.SURGE_THRESHOLD_RATIO` khi prop rỗng.

* **Hậu quả vận hành:** Khi quản trị viên điều chỉnh cấu hình ngưỡng ở Backend (ví dụ thay đổi `surge_threshold_ratio` qua API hoặc thử nghiệm với topology có link WAN 100M), các component này nếu xảy ra trường hợp prop bị `undefined` sẽ âm thầm lấy giá trị tĩnh 42.5 Mbps để vẽ vạch ngưỡng màu đỏ trên biểu đồ, gây sai lệch nghiêm trọng với quyết định thực tế của AI Policy Engine.
* **Vi phạm Điều 4 (Thiếu Annotation Tagging):** Không có chú thích bắt buộc `# WARNING: HARDCODED / FALLBACK - [REASON]`.

---

#### II. Phân tích vi phạm Principle II: Kỷ luật đo lường thắt cổ chai (Principle II & VI)
* Chú thích trong [constants.ts#L9-L10](file:///home/pbl4/PBL4/frontend/src/lib/constants.ts#L9-L10) khẳng định:
  - `PRIMARY_CAPACITY_MBPS: 50.0 // Tuyến chính WAN2 s16`
  - `BACKUP_CAPACITY_MBPS: 10.0 // Tuyến dự phòng WAN3 s17`
* Việc chỉ khai báo 2 hằng số này đã **áp đặt một mô hình nhị phân hạn hẹp lên toàn bộ Frontend**, phớt lờ hoàn toàn tuyến WAN1 (Path A - `s15: 20M`), tuyến Core 1Gbps, và tuyến DMZ 100Mbps. Điều này vi phạm Principle VI (*Scoped Bottleneck Measurement*): Quy định việc giám sát và đánh giá chính sách phải căn cứ theo dung lượng link mục tiêu cụ thể, không được dùng một ngưỡng WAN toàn cục (42.5 Mbps) để áp cho toàn mạng.

---

### PHẦN 4: SƠ ĐỒ CHUỖI RỦI RO LAN TRUYỀN (PROPAGATION FLOW)

```mermaid
flowchart TD
    Constants["constants.ts<br/>(Hardcode 50M, 10M, 42.5M)"]
    Simulator["simulator.ts<br/>(Hardcode capacity, sinh sin/random)"]
    DefaultTopo["defaultTopology.ts<br/>(34 node tĩnh, load ảo 8%-65%, status online)"]
    
    APIRoute["/api/network & /api/network/topology<br/>(Nuốt lỗi catch, trả fallback)"]
    
    UIComponents["UI Components:<br/>MetricsCards, TrafficChart, AiPredictionView,<br/>DeviceHeatmap, DeviceUtilizationTable"]
    
    User["Người kiểm thử / Ban giám khảo NOC"]

    Constants -->|"Lây hardcode khởi tạo"| Simulator
    Constants -->|"Lây default props threshold 42.5M"| UIComponents
    DefaultTopo -->|"Bơm đồ thị tĩnh khi backend chết"| APIRoute
    Simulator -->|"Bơm metric giả khi backend timeout"| APIRoute
    APIRoute -->|"Dữ liệu giả lập hoàn chỉnh"| UIComponents
    UIComponents -->|"Hiển thị sóng nhấp nhô, node online đẹp mắt"| User

    classDef danger fill:#fee2e2,stroke:#ef4444,stroke-width:2px;
    class Constants,Simulator,DefaultTopo,APIRoute danger;
```

**Nhận định tổng quan:** Nhóm 3.1 tạo thành một chiếc "mặt nạ hoàn hảo". Dù hạ tầng mạng SDN bên dưới tắt ngúm hoặc gặp sự cố, Frontend vẫn tự vẽ ra một thế giới mạng hoạt động nhộn nhịp, trực tiếp vi phạm tinh thần trung thực khoa học của Hiến pháp PBL4.

---

### PHẦN 5: LỘ TRÌNH TÁI CẤU TRÚC CHUẨN HIẾN PHÁP (ACTION PLAN)

#### 1. Tệp `simulator.ts` (Đã xử lý ở Bước 1):
* Đổi tên và chuyển đổi bản chất thành `NetworkTelemetryStore` (State Cache thuần túy).
* Đã xóa sạch `initHistory()`, xóa bỏ `setInterval(..., 1000)` ngầm.
* Đã xóa sạch các công thức toán học `Math.sin`, `Math.random`.
* Đã chuẩn hóa log định tuyến về đúng tuyến WAN2 (`s16`) và WAN3 (`s17`) theo `topo_v1.py`.
* Giữ nguyên mảng rỗng `history: []` khi mạng nhàn rỗi hoặc mất kết nối.

#### 2. Tệp `defaultTopology.ts`:
* **Bổ sung chú thích bắt buộc Điều 4:** Thêm `# WARNING: HARDCODED / MOCK / FALLBACK - [FRONTEND_OFFLINE_TOPOLOGY]` ở đầu tệp.
* **Xóa bỏ toàn bộ Mock Load:** Đặt toàn bộ `load_percent: 0` (hoặc `null`) trong `DEFAULT_NODES`. Tuyệt đối không để số liệu tải giả 45%, 65%...
* **Chuyển đổi trạng thái kết nối trung thực:** Chuyển `status` từ `'online'` sang `'unverified'` hoặc `'offline'` cho toàn bộ 34 nút khi ở chế độ fallback.
* **Chuẩn hóa nhãn thiết bị theo Principle II:** Sửa `s3` từ `Firewall Gateway` thành `Security Switch S3`, sửa `s5` từ `Load Balancer` thành `Proxy Switch S5` để phản ánh đúng năng lực OpenFlow.
* **Hiển thị cảnh báo trực quan trên Canvas:** Khi phải hiển thị topo tĩnh, Canvas phải gắn watermark hoặc banner: `"CHẾ ĐỘ NGOẠI TUYẾN - TOPOLOGY CHƯA ĐƯỢC XÁC THỰC QUA LLDP"`.

#### 3. Tệp `constants.ts`:
* **Bổ sung chú thích bắt buộc Điều 4:** Thêm `# WARNING: HARDCODED / FALLBACK - [FRONTEND_BOOTSTRAP_DEFAULTS]` ở đầu tệp.
* **Định nghĩa lại vai trò:** Đổi tên `NETWORK_DEFAULTS` thành `BOOTSTRAP_CONSTRAINTS`, ghi rõ đây chỉ là giá trị tạm thời trong vài mili-giây đầu tải trang trước khi nhận dữ liệu từ `/api/network/status`.
* **Chuyển đổi các Component sang đọc dữ liệu động 100%:** Xóa các fallback `threshold = NETWORK_DEFAULTS.SURGE_THRESHOLD_MBPS` trong các component con; bắt buộc component cha (`page.tsx`) truyền giá trị nhận được từ Backend. Nếu Backend chưa có số liệu, hiển thị trạng thái `N/A` hoặc `0.0`.

#### 4. API Routes (`route.ts` & `topology/route.ts`):
* Xóa bỏ các khối bắt lỗi rỗng `.catch(() => {})` và `catch (err) {}`.
* Khi Backend FastAPI offline, trả về HTTP status `503 Service Unavailable` hoặc trả kèm cờ rõ ràng `is_fallback: true` để Frontend hiển thị Banner cảnh báo màu đỏ/vàng cho người vận hành.

#### 5. Điều Khiển Thủ Công (`ManualOrchestrationView.tsx` / `ControlPanel.tsx` & `POST /api/network/control`):
* Backend đã loại bỏ fallback `get_emergency_transport_fallback_match()` theo Principle VIII: khi người dùng bấm nút **Reroute thủ công** lúc mạng đang `IDLE` (`top_flows` rỗng) và chưa chọn cặp `src/dst` (`match_fields`), API `POST /api/network/control` sẽ trả về **`HTTP 400 Bad Request`** kèm thông báo chi tiết.
* **Yêu cầu Frontend:** Bắt buộc bắt HTTP `400` từ `/api/network/control` và hiển thị thông báo rõ ràng trên UI (toast/banner/EventConsole) thay vì nuốt lỗi; đồng thời cung cấp bộ chọn cặp endpoint (`src_ip -> dst_ip` / `match_fields`) hoặc vô hiệu hóa kèm tooltip giải thích khi mạng đang `IDLE` (`top_flows` rỗng).

---

### PHẦN 6: TRẠNG THÁI KHẮC PHỤC & TÁI XÂY DỰNG HOÀN CHỈNH (`001-noc-frontend-rebuild` — 2026-12-19)

Toàn bộ các vi phạm Principle II và Principles VIII–XIII ở Tầng 3 (`frontend/`) đã được **xóa bỏ triệt để và tái xây dựng mới hoàn toàn** theo quy trình Spec-Kit (`specs/001-noc-frontend-rebuild/`):

1. **Xóa sạch mã vi phạm & mã chết (Principle VIII & XII)**:
   - Đã xóa hoàn toàn `simulator.ts`, `defaultTopology.ts`, `constants.ts` cùng toàn bộ các component giao diện cũ (`TopologyCanvas.tsx`, `canvasRenderer.ts`, `NodeTooltip.tsx`, `TopologyLegend.tsx`, `ControlPanel.tsx`, `SdnControlView.tsx`, v.v.).
2. **Đọc cấu hình & Telemetry trung thực 100% (Principle VIII & X)**:
   - `frontend/src/lib/config.ts` fail-fast khi thiếu `BACKEND_URL`, `NEXT_PUBLIC_API_URL`, hoặc `NEXT_PUBLIC_WS_URL` (không fallback `localhost`).
   - `useNocTelemetry.ts` kết hợp `WS /ws/telemetry` và poll `/api/network/topology` theo 5 trạng thái (`BACKEND_CONFIG_ERROR`, `BACKEND_OFFLINE`, `CONTROLLER_OFFLINE`, `LIVE_IDLE`, `LIVE_ACTIVE`). Khi mất kết nối Backend, `MetricsCards` hiển thị `N/A`, `TopologyMap` hiển thị trạng thái ngắt kết nối tường minh và `TrafficChart` đóng băng chuỗi lịch sử với disconnection marker (không bịa số).
3. **Trực quan hóa Topology phi cấu trúc & trung thực năng lực (Principle II & XI)**:
   - `TopologyMap` (`@xyflow/react`) sử dụng card bo góc (`DeviceNode`) phân icon theo `node.type`, chỉ đổi màu viền theo trạng thái thiết bị (`Online` / `Offline` / `Unconfigured`), tách riêng cảnh báo nghẽn lên `TrafficEdge` qua cờ `link.is_congested`, hiển thị **Peak Port Load** kèm danh sách liên kết kề trong `NodeInspectorDrawer`, công bố rõ `firewall`/`lb` là OpenFlow Forwarding Switch, và hỗ trợ Dark/Light Mode với token riêng.
4. **Điều phối AI / Thủ công & Kiểm soát lỗi tường minh (`FR-010`–`FR-012`)**:
   - `AiTrafficControlView` khóa `REROUTE`/`RESTORE` thủ công khi `AUTO_AI` đang bật (`"Switch to MANUAL mode to perform manual steering."`), hỗ trợ chọn `top_flows` hoặc nhập `Custom 5-Tuple` khi `IDLE`, đồng thời hiển thị nguyên văn lỗi HTTP `400`/`500`/`503` lên banner và `EventConsole` hợp nhất.
