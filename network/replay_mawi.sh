#!/usr/bin/env bash
# ==============================================================================
# Kịch bản 5: Bắn lưu lượng thực tế MAWI PCAP Replay trên Mininet (PBL4)
# Tự động phát lại vết lưu lượng chuẩn MAWI WIDE Project đã chuẩn hóa cho topo_v1
# ==============================================================================

PCAP_FILE="data/processed/mawi_replay.pcap"
INTF="${INTF:-h_traf_a-eth0}"

# Tự động phát hiện interface của Host Mininet nếu không phải h_traf_a-eth0
if ! ip link show "$INTF" >/dev/null 2>&1; then
    AUTO_INTF=$(ip -o link show | awk -F': ' '{print $2}' | grep -v '^lo$' | head -n1)
    if [ -n "$AUTO_INTF" ]; then
        INTF="$AUTO_INTF"
    fi
fi

# Tìm file pcap (hỗ trợ cả đường dẫn tương đối và đường dẫn tuyệt đối trong WSL)
if [ ! -f "$PCAP_FILE" ]; then
    if [ -f "/mnt/e/Trinh_KHDL/HockyV/PBL/Source/PBL4/data/processed/mawi_replay.pcap" ]; then
        PCAP_FILE="/mnt/e/Trinh_KHDL/HockyV/PBL/Source/PBL4/data/processed/mawi_replay.pcap"
    fi
fi

if [ ! -f "$PCAP_FILE" ]; then
    echo "[!] Lỗi: Không tìm thấy file PCAP tại: $PCAP_FILE"
    echo "    Vui lòng chạy: python backend_ai/marl/prepare_mawi_replay.py"
    exit 1
fi

MODE="${1:-normal}"

echo "======================================================================"
echo "   KỊCH BẢN 5: MAWI REAL-WORLD TRAFFIC REPLAY (DATA-DRIVEN SDN)"
echo "======================================================================"
echo "• Giao diện nguồn : $INTF (h_traf_a)"
echo "• File PCAP       : $PCAP_FILE"
echo "• Tổng gói tin    : 60,000 gói tin thực tế (MAWI WIDE Project)"
echo "• Đích đến        : 10.0.4.23 (h_fileser)"
echo "======================================================================"

case "$MODE" in
    normal)
        echo "[+] CHẾ ĐỘ 1: TẢI BÌNH THƯỜNG (15 Mbps - Normal Traffic)"
        echo "[+] Lưu lượng nằm trong dung lượng Path A (20 Mbps)."
        echo "[+] Phát lặp lại 5 vòng (khoảng 15-20 giây)..."
        tcpreplay --intf1="$INTF" --mbps=15 --loop=5 "$PCAP_FILE"
        ;;
    overload)
        echo "[+] CHẾ ĐỘ 2: QUÁ TẢI GÂY NGHẼN (40 Mbps - Congestion Trigger)"
        echo "[+] Vượt quá ngưỡng dung lượng Path A (20 Mbps) -> Kích hoạt MARL Reroute sang Path B!"
        echo "[+] Phát lặp lại 10 vòng (khoảng 30 giây)..."
        tcpreplay --intf1="$INTF" --mbps=40 --loop=10 "$PCAP_FILE"
        ;;
    continuous)
        SPEED="${2:-35}"
        echo "[+] CHẾ ĐỘ 3: PHÁT LIÊN TỤC ($SPEED Mbps - Bấm Ctrl+C để dừng)"
        echo "[+] Thích hợp để quay video demo hoặc trình diễn hội đồng!"
        tcpreplay --intf1="$INTF" --mbps="$SPEED" --loop=0 "$PCAP_FILE"
        ;;
    burst)
        echo "[+] CHẾ ĐỘ 4: BÃO LƯU LƯỢNG CỰC ĐẠI (Topspeed Burst)"
        echo "[+] Bắn tốc độ tối đa của card mạng ảo để kiểm tra độ bền hệ thống..."
        tcpreplay --intf1="$INTF" --topspeed --loop=3 "$PCAP_FILE"
        ;;
    custom)
        shift
        echo "[+] CHẾ ĐỘ TÙY CHỌN: tcpreplay --intf1=$INTF $@"
        tcpreplay --intf1="$INTF" "$@" "$PCAP_FILE"
        ;;
    *)
        echo "Cú pháp sử dụng:"
        echo "  mininet> h_traf_a bash network/replay_mawi.sh normal       # Bắn 15 Mbps (5 loops)"
        echo "  mininet> h_traf_a bash network/replay_mawi.sh overload     # Bắn 40 Mbps (10 loops - gây nghẽn)"
        echo "  mininet> h_traf_a bash network/replay_mawi.sh continuous 35 # Bắn 35 Mbps liên tục"
        echo "  mininet> h_traf_a bash network/replay_mawi.sh burst        # Bắn cực đại topspeed"
        ;;
esac
