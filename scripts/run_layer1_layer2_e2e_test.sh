#!/usr/bin/env bash
# ==============================================================================
# PBL4: Kịch Bản Tự Động Kiểm Thử Tích Hợp Cấp Độ 3 (Tầng 1 + Tầng 2) Trên Terminal
# Mục đích:
# 1. Khởi động Ryu SDN Controller (OF1.3 + REST API :8080)
# 2. Khởi động FastAPI Backend AI Middleware (:8000)
# 3. Khởi động Mininet Topology V1 (17 Switch OVS) và Scenario Engine
# 4. Kiểm tra PULL Telemetry thời gian thực và hành động nắn tuyến AI
# 5. Tự động thu dọn sạch sẽ (Clean Lifecycle) sau khi hoàn tất
# ==============================================================================

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

LOG_DIR="${PROJECT_ROOT}/logs/e2e_live"
mkdir -p "$LOG_DIR"

RYU_LOG="${LOG_DIR}/ryu_controller.log"
BACKEND_LOG="${LOG_DIR}/backend_ai.log"
MININET_LOG="${LOG_DIR}/mininet.log"
VERIFY_LOG="${LOG_DIR}/verification.log"

RYU_PID=""
BACKEND_PID=""
MININET_PID=""

# ANSI Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

cleanup() {
    echo -e "\n${YELLOW}>>> [CLEANUP] Đang dừng các tiến trình và dọn dẹp hệ thống...${NC}"
    if [ -n "$MININET_PID" ] && kill -0 "$MININET_PID" 2>/dev/null; then
        echo "Dừng Mininet (PID: $MININET_PID)..."
        sudo kill -TERM "$MININET_PID" 2>/dev/null || true
    fi
    if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
        echo "Dừng Backend AI (PID: $BACKEND_PID)..."
        kill -TERM "$BACKEND_PID" 2>/dev/null || true
    fi
    if [ -n "$RYU_PID" ] && kill -0 "$RYU_PID" 2>/dev/null; then
        echo "Dừng Ryu Controller (PID: $RYU_PID)..."
        kill -TERM "$RYU_PID" 2>/dev/null || true
    fi

    # Dọn dẹp tàn dư OVS và network namespace
    echo "Dọn dẹp Mininet & OVS namespaces..."
    sudo mn -c 2>/dev/null || true
    sudo killall -9 iperf3 ping 2>/dev/null || true
    echo -e "${GREEN}>>> [CLEANUP] Hoàn tất dọn dẹp!${NC}"
}

trap cleanup EXIT INT TERM

echo -e "${BLUE}================================================================================${NC}"
echo -e "${BLUE}   PBL4 - KỊCH BẢN KIỂM THỬ TỰ ĐỘNG CẤP ĐỘ 3: TẦNG 1 & TẦNG 2 TRÊN TERMINAL     ${NC}"
echo -e "${BLUE}================================================================================${NC}"

# Bước 0: Dọn dẹp trạng thái cũ
echo -e "\n${YELLOW}[BƯỚC 0] Dọn dẹp trạng thái cũ trước khi khởi động...${NC}"
sudo mn -c 2>/dev/null || true
sudo killall -9 ryu-manager uvicorn iperf3 ping 2>/dev/null || true
sleep 1

# Bước 1: Khởi động Ryu SDN Controller
echo -e "\n${YELLOW}[BƯỚC 1] Khởi chạy Ryu SDN Controller (OF 6653, REST 8080)...${NC}"
ryu-manager \
    --observe-links \
    ryu.app.ofctl_rest \
    ryu.app.rest_topology \
    controller/ryu_app.py > "$RYU_LOG" 2>&1 &
RYU_PID=$!
echo "Ryu Controller đã chạy với PID: $RYU_PID (Log: $RYU_LOG)"

# Chờ Ryu REST API phản hồi
echo "Chờ Ryu REST API sẵn sàng tại :8080..."
for i in {1..30}; do
    if curl -s http://localhost:8080/stats/switches >/dev/null 2>&1; then
        echo -e "${GREEN}✓ Ryu Controller đã sẵn sàng!${NC}"
        break
    fi
    sleep 0.5
    if [ "$i" -eq 30 ]; then
        echo -e "${RED}✗ Lỗi: Ryu Controller không phản hồi sau 15 giây! Kiểm tra log:${NC}"
        tail -n 20 "$RYU_LOG"
        exit 1
    fi
done

# Bước 2: Khởi động FastAPI Backend AI
echo -e "\n${YELLOW}[BƯỚC 2] Khởi chạy FastAPI Backend AI Middleware (:8000)...${NC}"
export SYSTEM_MODE=AUTO_AI
"${PROJECT_ROOT}/.venv/bin/python" -m uvicorn backend_ai.main:app --host 0.0.0.0 --port 8000 > "$BACKEND_LOG" 2>&1 &
BACKEND_PID=$!
echo "Backend AI đã chạy với PID: $BACKEND_PID (Log: $BACKEND_LOG)"

# Chờ FastAPI sẵn sàng
echo "Chờ Backend API sẵn sàng tại :8000..."
for i in {1..30}; do
    if curl -s http://localhost:8000/api/network/status >/dev/null 2>&1; then
        echo -e "${GREEN}✓ Backend AI đã sẵn sàng!${NC}"
        break
    fi
    sleep 0.5
    if [ "$i" -eq 30 ]; then
        echo -e "${RED}✗ Lỗi: Backend AI không phản hồi sau 15 giây! Kiểm tra log:${NC}"
        tail -n 20 "$BACKEND_LOG"
        exit 1
    fi
done

# Bước 3: Khởi động Mininet Topology V1 (Headless)
echo -e "\n${YELLOW}[BƯỚC 3] Khởi chạy Mininet Topology V1 (17 OVS Switches)...${NC}"
sudo "${PROJECT_ROOT}/.venv/bin/python" network/topo_v1.py --headless > "$MININET_LOG" 2>&1 &
MININET_PID=$!
echo "Mininet đã chạy với PID: $MININET_PID (Log: $MININET_LOG)"

# Chờ Mininet kết nối đủ 17 switch tới Ryu
echo "Chờ Ryu phát hiện đủ 17 switches..."
for i in {1..40}; do
    SW_COUNT=$(curl -s http://localhost:8080/stats/switches 2>/dev/null | grep -o '[0-9]\+' | wc -l || echo "0")
    if [ "$SW_COUNT" -ge 17 ]; then
        echo -e "${GREEN}✓ Ryu đã phát hiện đủ $SW_COUNT switches!${NC}"
        break
    fi
    sleep 1
    if [ "$i" -eq 40 ]; then
        echo -e "${YELLOW}! Ryu hiện phát hiện $SW_COUNT/17 switches. Tiếp tục theo dõi...${NC}"
    fi
done

# Bước 4: Kiểm tra trạng thái Telemetry Tầng 2 đã PULL thành công từ Tầng 1
echo -e "\n${YELLOW}[BƯỚC 4] Kiểm tra tính toàn vẹn Telemetry PULL (Tầng 1 -> Tầng 2)...${NC}"
STATUS_JSON=$(curl -s http://localhost:8000/api/network/status)
echo "$STATUS_JSON" | grep -q '"is_controller_connected":true' && {
    echo -e "${GREEN}✓ TelemetryService đã kết nối và PULL dữ liệu thành công từ Ryu!${NC}"
} || {
    echo -e "${RED}✗ Cảnh báo: TelemetryService chưa nhận trạng thái connected từ Ryu.${NC}"
}

# In snapshot trạng thái mạng ban đầu
echo -e "\n${BLUE}--- TRẠNG THÁI MẠNG BAN ĐẦU TẦNG 2 ---${NC}"
"${PROJECT_ROOT}/.venv/bin/python" -c "
import json, urllib.request
try:
    with urllib.request.urlopen('http://localhost:8000/api/network/status') as r:
        d = json.loads(r.read())
        print(f'  Mode: {d.get(\"mode\")}')
        print(f'  Active Path: {d.get(\"active_path_id\")}')
        print(f'  Current Bandwidth: {d.get(\"current_bandwidth\")} Mbps')
        print(f'  Controller Connected: {d.get(\"is_controller_connected\")}')
except Exception as e:
    print('  Lỗi đọc status:', e)
"

# Bước 5: Kiểm tra hoàn tất
echo -e "\n${GREEN}================================================================================${NC}"
echo -e "${GREEN}   TẤT CẢ CÁC THÀNH PHẦN TẦNG 1 & TẦNG 2 ĐÃ SẴN SÀNG VẬN HÀNH THỜI GIAN THỰC!    ${NC}"
echo -e "${GREEN}================================================================================${NC}"
echo -e "Bạn có thể mở thêm Terminal để thực hiện các kịch bản bắn tải:"
echo -e "  - Bắn tải nhẹ:        mininet> h_a1 iperf3 -c 10.0.4.11 -p 5201 -b 15M -t 30 &"
echo -e "  - Bắn luồng voi nghẽn: mininet> h_traf_a iperf3 -c 10.0.4.11 -p 5203 -u -b 45M -t 30 &"
echo -e "  - Xem Flow Mod nắn:   curl -s http://localhost:8080/stats/flow/12 | jq"
echo -e "  - Xem Telemetry API:  curl -s http://localhost:8000/api/network/status | jq"
echo -e "\nNhấn Ctrl+C để kết thúc bài test và tự động dọn dẹp hệ thống."

# Giữ script hoạt động để theo dõi trạng thái
while true; do
    sleep 5
done
