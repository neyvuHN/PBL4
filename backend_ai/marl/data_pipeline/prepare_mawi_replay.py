"""
Prepare MAWI Real PCAP for Mininet Replay
Trích xuất và điều chỉnh địa chỉ (L2 MAC & L3 IP) của tập dữ liệu MAWI WIDE Project
để tương thích 100% với Topo Mininet PBL4 (Host h_traf_a -> h_fileser).
"""

import os
import sys
import zlib
import struct

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')


def checksum(data: bytes) -> int:
    """Tính toán IP Header Checksum theo chuẩn RFC 1071."""
    if len(data) % 2 == 1:
        data += b'\x00'
    s = sum(struct.unpack(f">{len(data)//2}H", data))
    while s > 0xffff:
        s = (s & 0xffff) + (s >> 16)
    return (~s) & 0xffff


def generate_mawi_replay_pcap(
    raw_gz_path: str = "data/raw/mawi_sample.dump.gz",
    output_pcap: str = "data/processed/mawi_replay.pcap",
    max_packets: int = 60000
):
    print("=" * 70)
    print("BẮT ĐẦU CHUẨN BỊ FILE PCAP MAWI THỰC TẾ CHO MININET REPLAY")
    print("=" * 70)

    if not os.path.exists(raw_gz_path):
        print(f"[!] Không tìm thấy file: {raw_gz_path}")
        return False

    os.makedirs(os.path.dirname(output_pcap), exist_ok=True)

    print(f"[1/3] Đang giải nén file MAWI: {raw_gz_path}...")
    with open(raw_gz_path, "rb") as f:
        compressed_bytes = f.read()

    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        decompressed_data = decompressor.decompress(compressed_bytes)
    except Exception:
        decompressed_data = decompressor.unconsumed_tail

    total_len = len(decompressed_data)
    print(f"[+] Đã giải nén {total_len / (1024*1024):.2f} MB dữ liệu nhị phân PCAP.")

    if total_len < 24:
        print("[!] Lỗi: Dữ liệu quá ngắn.")
        return False

    # Đọc PCAP Global Header
    magic, ver_maj, ver_min, zone, sig, snaplen, network = struct.unpack("<IHHiIII", decompressed_data[:24])
    endian = "<"
    if magic != 0xa1b2c3d4:
        magic, ver_maj, ver_min, zone, sig, snaplen, network = struct.unpack(">IHHiIII", decompressed_data[:24])
        endian = ">"

    print(f"[+] PCAP Global Header: network={network} (Ethernet), snaplen={snaplen}")

    # Chuẩn bị địa chỉ mạng cho Mininet PBL4
    # Nguồn: h_traf_a (10.0.5.30, 00:00:00:00:05:30)
    # Đích:  h_fileser (10.0.4.23, 00:00:00:00:04:23)
    src_mac = bytes.fromhex("000000000530")
    dst_mac = bytes.fromhex("000000000423")
    src_ip = struct.pack("!BBBB", 10, 0, 5, 30)
    dst_ip = struct.pack("!BBBB", 10, 0, 4, 23)

    offset = 24
    packet_count = 0

    print(f"[2/3] Đang điều chỉnh {max_packets:,} gói tin thực sang topology PBL4...")

    with open(output_pcap, "wb") as out_f:
        # Ghi Global Header mới
        out_f.write(struct.pack(f"{endian}IHHiIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1))

        first_ts = None

        while offset + 16 <= total_len and packet_count < max_packets:
            ts_sec, ts_usec, incl_len, orig_len = struct.unpack(f"{endian}IIII", decompressed_data[offset:offset+16])
            offset += 16

            if offset + incl_len > total_len:
                break

            raw_pkt = bytearray(decompressed_data[offset:offset+incl_len])
            offset += incl_len

            # Chuẩn hóa timestamp tương đối
            current_ts = ts_sec + ts_usec * 1e-6
            if first_ts is None:
                first_ts = current_ts
            rel_ts = current_ts - first_ts
            out_sec = int(rel_ts)
            out_usec = int((rel_ts - out_sec) * 1e6)

            # Chỉ giữ các gói tin IPv4 hợp lệ (ít nhất 34 bytes gồm Ethernet 14B + IPv4 20B)
            if len(raw_pkt) < 34:
                continue

            eth_type = struct.unpack("!H", raw_pkt[12:14])[0]
            if eth_type != 0x0800:
                continue

            # Ghi đè MAC đích & MAC nguồn
            raw_pkt[0:6] = dst_mac
            raw_pkt[6:12] = src_mac

            # Ghi đè IP nguồn và đích
            raw_pkt[26:30] = src_ip
            raw_pkt[30:34] = dst_ip

            ihl = (raw_pkt[14] & 0x0F) * 4
            proto = raw_pkt[23]

            # Đảm bảo chiều dài tối thiểu đạt chuẩn Ethernet (ít nhất 64 bytes)
            min_len = 14 + ihl
            if proto == 6:    # TCP
                min_len += 20
            elif proto == 17:  # UDP
                min_len += 8
            elif proto == 1:   # ICMP
                min_len += 8
            min_len = max(min_len, 64)

            if len(raw_pkt) < min_len:
                raw_pkt += b'\x00' * (min_len - len(raw_pkt))

            # Cập nhật trường IP Total Length
            ip_total_len = len(raw_pkt) - 14
            raw_pkt[16:18] = struct.pack("!H", ip_total_len)

            # Xử lý UDP Length & Checksum nếu là gói UDP
            if proto == 17 and len(raw_pkt) >= 14 + ihl + 8:
                udp_len = len(raw_pkt) - (14 + ihl)
                raw_pkt[14+ihl+4 : 14+ihl+6] = struct.pack("!H", udp_len)
                raw_pkt[14+ihl+6 : 14+ihl+8] = b'\x00\x00'

            # Tính lại IP Checksum
            if len(raw_pkt) >= 14 + ihl:
                raw_pkt[24:26] = b'\x00\x00'
                ip_hdr = bytes(raw_pkt[14:14+ihl])
                new_csum = checksum(ip_hdr)
                raw_pkt[24:26] = struct.pack(">H", new_csum)

            # Ghi packet header và payload
            out_f.write(struct.pack(f"{endian}IIII", out_sec, out_usec, len(raw_pkt), len(raw_pkt)))
            out_f.write(raw_pkt)
            packet_count += 1

    file_size_mb = os.path.getsize(output_pcap) / (1024 * 1024)
    print(f"\n[3/3] HOÀN TẤT CHUẨN BỊ KỊCH BẢN 5 (MAWI REPLAY)!")
    print(f"• File PCAP đầu ra: {output_pcap}")
    print(f"• Tổng số gói tin : {packet_count:,} gói tin thực tế")
    print(f"• Dung lượng file : {file_size_mb:.2f} MB")
    print(f"• Địa chỉ nguồn   : h_traf_a (10.0.5.30, 00:00:00:00:05:30)")
    print(f"• Địa chỉ đích    : h_fileser (10.0.4.23, 00:00:00:00:04:23)")
    print("=" * 70)
    return True


if __name__ == "__main__":
    generate_mawi_replay_pcap()
