#!/usr/bin/env bash
# ==============================================================================
# BỘ KỊCH BẢN THỬ NGHIỆM CHUYÊN SÂU MẠNG MININET (17 SWITCHES) - DỰ ÁN PBL4
# Autonomous Multi-Agent RL for SDN Congestion Mitigation & Traffic Engineering
# ==============================================================================

export LC_ALL=C.UTF-8

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PCAP_FILE="$ROOT_DIR/data/processed/mawi_replay.pcap"

print_header() {
    echo ""
    echo "======================================================================"
    echo "   🚀 BỘ KỊCH BẢN THỬ NGHIỆM CHUYÊN SÂU MẠNG SDN MININET (PBL4)"
    echo "======================================================================"
    echo " Topology: 17 Switches | Multi-site (Site A, Site B, Main, Data Center)"
    echo " WAN Path A: 20 Mbps (20ms) | WAN Path B: 50 Mbps (10ms) | Backup: 10M"
    echo " AI Engine : Agent 1 (4 QoS Classes) + Agent 2 (6 Compound Actions)"
    echo "======================================================================"
    echo ""
}

ensure_servers() {
    echo "[+] Kiểm tra và kích hoạt dịch vụ lắng nghe (iPerf3 Daemons trên Data Center)..."
    # Khởi động listener nếu đang chạy trong namespace mạng hoặc từ root
    pgrep -f "iperf3 -s" >/dev/null 2>&1
    if [ $? -ne 0 ]; then
        iperf3 -s -D >/dev/null 2>&1 || true
    fi
}

case "$1" in
    1|burst|spike)
        print_header
        echo "🎯 KỊCH BẢN 1: SỐC TẢI XUNG NHỊP ĐỘT BIẾN (PULSE WAVE & MICRO-BURST)"
        echo "• Mục đích: Kiểm tra phản xạ tức thì và tính ổn định (không dao động bẻ tuyến nhầm)."
        echo "• Tiến trình:"
        echo "  - Pha 1 (15s): Tải nền bình thường 15 Mbps (Trong ngưỡng Path A 20M)."
        echo "  - Pha 2 (15s): Xung nhịp đột biến vọt lên 65 Mbps (Quá tải Path A -> Bẻ sang Path B)."
        echo "  - Pha 3 (10s): Hạ nhiệt về 10 Mbps (Đánh giá khả năng hồi phục của Agent 2)."
        echo "  - Pha 4 (15s): Đợt bão thứ hai 90 Mbps (Đánh giá giới hạn chịu tải)."
        echo "======================================================================"
        ensure_servers

        echo "`date +'%T'` [Pha 1/4] Bơm tải bình thường 15 Mbps trong 15s..."
        iperf3 -c 10.0.4.23 -u -b 15M -t 15

        echo "`date +'%T'` [Pha 2/4] 🔥 KÍCH HOẠT XUNG NHỊP QUÁ TẢI 65 Mbps trong 15s..."
        iperf3 -c 10.0.4.23 -u -b 65M -t 15

        echo "`date +'%T'` [Pha 3/4] Hạ tải về 10 Mbps trong 10s (Hồi phục)..."
        iperf3 -c 10.0.4.23 -u -b 10M -t 10

        echo "`date +'%T'` [Pha 4/4] 🔥 BÃO LƯU LƯỢNG ĐỢT 2: 90 Mbps trong 15s..."
        iperf3 -c 10.0.4.23 -u -b 90M -t 15

        echo "`date +'%T'` [✓] Hoàn thành Kịch bản 1! Xem báo cáo tại docs/MARL_EVALUATION_REPORT.md"
        ;;

    2|multisite|contention)
        print_header
        echo "🎯 KỊCH BẢN 2: CẠNH TRANH LUỒNG ĐỒNG THỜI ĐA CHI NHÁNH (MULTI-SITE CONTENTION)"
        echo "• Mục đích: Giả lập lưu lượng đồng thời từ 3 văn phòng khác nhau đổ về Data Center:"
        echo "  - Luồng 1 (Site A): 30 Mbps truyền tệp lớn tới File Server (10.0.4.23)"
        echo "  - Luồng 2 (Site B): 25 Mbps truy vấn Cơ sở dữ liệu (10.0.4.21)"
        echo "  - Luồng 3 (Main Site): 15 Mbps giao dịch ERP/Web (10.0.4.11)"
        echo "• Tổng tải: 70 Mbps dồn lên Core WAN (Vượt xa dung lượng 20 Mbps của Path A)."
        echo "• Kỳ vọng MARL: Agent 2 bẻ tuyến luồng Site A sang Path B (50M) để tránh nghẽn toàn mạng."
        echo "======================================================================"
        ensure_servers

        echo "`date +'%T'` [Bắt đầu] Đang kích hoạt đồng thời 3 luồng dữ liệu song song (30s)..."
        iperf3 -c 10.0.4.23 -u -b 30M -t 30 &
        PID1=$!
        iperf3 -c 10.0.4.21 -u -b 25M -t 30 &
        PID2=$!
        iperf3 -c 10.0.4.11 -u -b 15M -t 30 &
        PID3=$!

        echo "[+] Đang chạy 3 luồng nền (PIDs: $PID1, $PID2, $PID3)... Quan sát Dashboard Web!"
        wait $PID1 $PID2 $PID3
        echo "`date +'%T'` [✓] Hoàn thành Kịch bản 2! Cả 3 chi nhánh đã hoàn tất truyền tải."
        ;;

    3|qos|degradation)
        print_header
        echo "🎯 KỊCH BẢN 3: KIỂM THỬ 4 LỚP SUY HAO QoS (AGENT 1 CLASSIFIER MATRIX)"
        echo "• Mục đích: Kiểm thử trực tiếp 4 trạng thái theo bài báo nghiên cứu:"
        echo "  1. Efficient       : Băng thông mượt mà (10M, Delay < 30ms, Loss < 1%)"
        echo "  2. Delay-degraded  : Tải gói tin kích thước lớn dồn dập gây tăng độ trễ buffer"
        echo "  3. Loss-degraded   : Bơm UDP cực nhanh gây rớt gói ngẫu nhiên"
        echo "  4. Congested       : Vừa rớt gói cao vừa trễ lớn (Bão tải 100M)"
        echo "======================================================================"
        ensure_servers

        echo "`date +'%T'` [Pha 1/4 - Efficient] Bơm 10 Mbps tải chuẩn trong 15s..."
        iperf3 -c 10.0.4.23 -u -b 10M -l 1024 -t 15

        echo "`date +'%T'` [Pha 2/4 - Delay Stress] Bơm gói tin lớn 1400B với tốc độ 20M trong 15s..."
        iperf3 -c 10.0.4.23 -b 20M -l 1400 -t 15

        echo "`date +'%T'` [Pha 3/4 - Loss Stress] Bơm UDP dồn dập 40M gói nhỏ 256B gây drop hàng đợi..."
        iperf3 -c 10.0.4.23 -u -b 40M -l 256 -t 15

        echo "`date +'%T'` [Pha 4/4 - Congested Peak] Bão nghẽn toàn diện 80 Mbps trong 15s..."
        iperf3 -c 10.0.4.23 -u -b 80M -t 15

        echo "`date +'%T'` [✓] Hoàn thành Kịch bản 3! Agent 1 đã trải qua đủ 4 phân lớp QoS."
        ;;

    4|mawi|real)
        print_header
        echo "🎯 KỊCH BẢN 4: PHÁT LẠI LƯU LƯỢNG THỰC TẾ MAWI WIDE PROJECT (DYNAMIC SPEEDS)"
        echo "• File PCAP: $PCAP_FILE (60,000 gói tin thực, kích thước & inter-arrival time thật)"
        echo "• Tiến trình:"
        echo "  - Đợt 1 (15s): Tốc độ 15 Mbps (Lưu lượng mạng bình thường ngoài đời thực)"
        echo "  - Đợt 2 (20s): Đột biến tăng vọt lên 45 Mbps (Kích hoạt MARL Reroute)"
        echo "  - Đợt 3 (10s): Bão tốc độ cực đại 70 Mbps"
        echo "======================================================================"
        if [ ! -f "$PCAP_FILE" ]; then
            echo "[!] Không tìm thấy $PCAP_FILE! Vui lòng chạy: python backend_ai/marl/prepare_mawi_replay.py"
            exit 1
        fi

        INTF="${2:-h_traf_a-eth0}"
        if ! ip link show "$INTF" >/dev/null 2>&1; then
            AUTO_INTF=$(ip -o link show | awk -F': ' '{print $2}' | grep -v '^lo$' | head -n1)
            INTF="${AUTO_INTF:-h_traf_a-eth0}"
        fi

        echo "`date +'%T'` [Đợt 1] Phát 15 Mbps vết MAWI thực tế (5 vòng lặp)..."
        tcpreplay --intf1="$INTF" --mbps=15 --loop=5 "$PCAP_FILE"

        echo "`date +'%T'` [Đợt 2] 🔥 TĂNG TỐC ĐỘ MAWI LÊN 45 Mbps (10 vòng lặp - Gây nghẽn)..."
        tcpreplay --intf1="$INTF" --mbps=45 --loop=10 "$PCAP_FILE"

        echo "`date +'%T'` [Đợt 3] 🔥 BÃO TẢI MAWI 70 Mbps (5 vòng lặp)..."
        tcpreplay --intf1="$INTF" --mbps=70 --loop=5 "$PCAP_FILE"

        echo "`date +'%T'` [✓] Hoàn tất Kịch bản 4! Kiểm tra đồ thị dạng sóng MAWI trên Dashboard."
        ;;

    5|full|pipeline)
        print_header
        echo "🎯 KỊCH BẢN 5: CHU TRÌNH ĐO KIỂM TỔNG HỢP TOÀN DIỆN (FULL 120-SECOND SUITE)"
        echo "• Kịch bản tổng hợp tự động chạy liên tục qua 5 giai đoạn liên hoàn:"
        echo "  1. [00-20s] Baseline Normal : Tải nền ổn định 10 Mbps (Path A)."
        echo "  2. [20-50s] Sudden Surge    : Đột biến sốc tải 65 Mbps (Bẻ sang Path B)."
        echo "  3. [50-75s] Multi-Site Load : Kéo tải song song 2 chi nhánh Site A + Site B."
        echo "  4. [75-100s] Real MAWI PCAP : Bắn vết lưu lượng thực tế MAWI 40 Mbps."
        echo "  5. [100-120s] Recovery Cool : Hạ nhiệt về 5 Mbps để hệ thống thu hồi tuyến."
        echo "======================================================================"
        ensure_servers

        echo "`date +'%T'` [Giai đoạn 1/5: 00-20s] Khởi động tải nền chuẩn 10 Mbps..."
        iperf3 -c 10.0.4.23 -u -b 10M -t 20

        echo "`date +'%T'` [Giai đoạn 2/5: 20-50s] 🔥 SỐC TẢI 65 Mbps (Kích hoạt MARL Action A4/A6)..."
        iperf3 -c 10.0.4.23 -u -b 65M -t 30

        echo "`date +'%T'` [Giai đoạn 3/5: 50-75s] ⚡ CẠNH TRANH ĐA LUỒNG SONG SONG (Site A 35M + Site B 25M)..."
        iperf3 -c 10.0.4.23 -u -b 35M -t 25 &
        P1=$!
        iperf3 -c 10.0.4.21 -u -b 25M -t 25 &
        P2=$!
        wait $P1 $P2

        echo "`date +'%T'` [Giai đoạn 4/5: 75-100s] 🌐 PHÁT LƯU LƯỢNG THỰC TẾ MAWI WIDE PROJECT (40 Mbps)..."
        INTF="h_traf_a-eth0"
        if ! ip link show "$INTF" >/dev/null 2>&1; then
            INTF=$(ip -o link show | awk -F': ' '{print $2}' | grep -v '^lo$' | head -n1)
        fi
        if [ -f "$PCAP_FILE" ]; then
            tcpreplay --intf1="$INTF" --mbps=40 --loop=8 "$PCAP_FILE"
        else
            iperf3 -c 10.0.4.23 -u -b 40M -t 25
        fi

        echo "`date +'%T'` [Giai đoạn 5/5: 100-120s] Hạ nhiệt & Phục hồi về tải thấp 5 Mbps..."
        iperf3 -c 10.0.4.23 -u -b 5M -t 20

        echo "`date +'%T'` [✓] HOÀN TẤT CHU TRÌNH ĐO KIỂM 120 GIÂY!"
        echo "    Toàn bộ số liệu và biểu đồ đã được tự động lưu trữ và xuất báo cáo."
        ;;

    *)
        print_header
        echo "CÁCH SỬ DỤNG TRONG MININET CLI (Terminal 2):"
        echo "----------------------------------------------------------------------"
        echo "  mininet> h_traf_a bash network/scenario_runner.sh 1    # Kịch bản 1: Sốc tải xung nhịp (Spike/Burst)"
        echo "  mininet> h_traf_a bash network/scenario_runner.sh 2    # Kịch bản 2: Cạnh tranh đa chi nhánh (Site A + B)"
        echo "  mininet> h_traf_a bash network/scenario_runner.sh 3    # Kịch bản 3: Thử thách 4 phân lớp QoS (Delay, Loss)"
        echo "  mininet> h_traf_a bash network/scenario_runner.sh 4    # Kịch bản 4: Vết lưu lượng thực tế MAWI Replay"
        echo "  mininet> h_traf_a bash network/scenario_runner.sh 5    # Kịch bản 5: Chu trình đo kiểm 120s toàn diện (Full)"
        echo "----------------------------------------------------------------------"
        echo "Hoặc gõ tên kịch bản: 'burst', 'multisite', 'qos', 'mawi', 'full'."
        echo ""
        ;;
esac
