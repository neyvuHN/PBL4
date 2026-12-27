# Hướng Dẫn Kết Nối Các Máy Ảo Qua Mạng Wi-Fi Bằng OVS + VXLAN + Ryu

Tài liệu này hướng dẫn từng bước kết nối nhiều **máy ảo Ubuntu (VMware)** nằm trên cùng một mạng Wi-Fi (hoặc Hotspot 4G) thành một mạng SDN thống nhất (`10.0.0.x/24`) do **Ryu Controller** và **Open vSwitch (OVS)** điều khiển.

---

## Bước 1: Cấu hình mạng Bridged trên VMware cho từng máy ảo

> **Mẹo giữ SSH không bị rớt:** Giữ nguyên Adapter 1 (NAT) và Adapter 2 (Host-only) để SSH; **thêm Adapter 3** ở chế độ **Bridged**.

1. Trên VMware máy thật, mở **Virtual Machine Settings** → **Add...** → **Network Adapter** → **Finish**.
2. Chọn Adapter mới thêm → chọn **Bridged: Connected directly to the physical network** → tick **Replicate physical network connection state** → **OK**.
3. Kiểm tra `VMnet0` đã trỏ đúng card Wi-Fi chưa:
   * Vào **Edit** → **Virtual Network Editor...** → **Change Settings** (quyền Admin).
   * Chọn **`VMnet0`** (nếu chưa có thì nhấn **Add Network...** → chọn `VMnet0`).
   * Chọn **Bridged**, ở mục **Bridged to:** chọn đúng tên **card Wi-Fi** của máy thật → **Apply** → **OK**.

---

## Bước 2: Bật card mạng Bridged và lấy IP Wi-Fi trên từng máy ảo

1. Kiểm tra tên card mạng mới (ví dụ `ens35`):
   ```bash
   ip link show
   ```
2. Bật card mạng và xin IP từ Wi-Fi / Hotspot 4G:
   ```bash
   sudo ip link set ens35 up
   sudo dhclient -v ens35
   ```
3. Kiểm tra IP vừa nhận được (ví dụ Máy trung tâm nhận `192.168.43.20`, Máy 2 nhận `192.168.43.21`, ...):
   ```bash
   ip a show ens35
   ```
4. Thử `ping` giữa các IP `192.168.43.x` của các máy ảo để chắc chắn mạng Wi-Fi đã thông.

---

## Bước 3: Khởi chạy Ryu Controller trên Máy ảo trung tâm

Trên **Máy ảo trung tâm** (ví dụ `192.168.43.20`), mở Terminal 1 và chạy:

```bash
ryu-manager --observe-links controller/ryu_app.py
```

---

## Bước 4: Cấu hình OVS `br0` và VXLAN

### 4.1. Trên Máy ảo trung tâm (`192.168.43.20`)
Mở Terminal 2 và chạy:

```bash
sudo ovs-vsctl --if-exists del-br br0
sudo ovs-vsctl add-br br0
sudo ovs-vsctl set bridge br0 protocols=OpenFlow13
sudo ovs-vsctl set-controller br0 tcp:127.0.0.1:6633

sudo ip addr add 10.0.0.1/24 dev br0
sudo ip link set br0 up

# Thêm cổng VXLAN tới từng máy ảo khác (thay 192.168.43.XX bằng IP Wi-Fi của máy đó)
sudo ovs-vsctl add-port br0 vxlan-m2 -- set interface vxlan-m2 type=vxlan options:remote_ip=192.168.43.XX options:key=100 options:dst_port=4790
# Nếu có Máy 3, Máy 4... thì thêm tiếp vxlan-m3, vxlan-m4 với remote_ip tương ứng

# Cho phép chuyển tiếp gói tin cơ bản (nếu controller chưa đẩy flow mặc định)
sudo ovs-ofctl -O OpenFlow13 add-flow br0 "priority=1,actions=NORMAL"
```

### 4.2. Trên các Máy ảo thành viên (Máy 2, Máy 3, ...)
Trên mỗi máy ảo thành viên, chạy lệnh sau (đổi `10.0.0.2` thành `10.0.0.3`, `10.0.0.4`... tương ứng cho từng máy):

```bash
sudo ovs-vsctl --if-exists del-br br0
sudo ovs-vsctl add-br br0
sudo ovs-vsctl set bridge br0 protocols=OpenFlow13
sudo ovs-vsctl set-controller br0 tcp:192.168.43.20:6633

sudo ip addr add 10.0.0.2/24 dev br0
sudo ip link set br0 up

sudo ovs-vsctl add-port br0 vxlan-center -- set interface vxlan-center type=vxlan options:remote_ip=192.168.43.20 options:key=100 options:dst_port=4790
sudo ovs-ofctl -O OpenFlow13 add-flow br0 "priority=1,actions=NORMAL"
```

---

## Bước 5: Kiểm tra & Chạy Demo

1. Nếu `ping` bị chặn bởi firewall trên Ubuntu, tắt tạm:
   ```bash
   sudo ufw disable
   ```
2. Từ Máy 2 (`10.0.0.2`), kiểm tra thông mạng SDN:
   ```bash
   ping -c 4 10.0.0.1
   ```
3. Kiểm tra trạng thái OVS và flow trên Máy trung tâm:
   ```bash
   sudo ovs-vsctl show
   sudo ovs-ofctl -O OpenFlow13 dump-flows br0
   ```
4. **Chạy Demo truyền file nặng / đo băng thông:**
   * Trên Máy trung tâm (`10.0.0.1`): `iperf3 -s` (hoặc `python3 -m http.server 8000`)
   * Trên Máy 2 (`10.0.0.2`): `iperf3 -c 10.0.0.1 -t 30`

---

## Bước 6: Dọn dẹp sau khi demo

```bash
sudo ovs-vsctl --if-exists del-br br0
```
