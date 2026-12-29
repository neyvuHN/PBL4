"""
================================================================================
Multi-Objective Cost Mathematics (Core Math SSOT)
================================================================================
Module toán học dùng chung duy nhất (Single Source of Truth - SSOT) tính toán
hàm chi phí liên hợp đa mục tiêu cho bài toán điều phối lưu lượng SDN-AI:
    Cost(p) = alpha * U_p + beta * D_p + gamma * L_p

Tuân thủ nghiêm ngặt:
- Chuẩn ITU-T G.114 về ngân sách độ trễ mạng (D_SLA nạp từ topology metadata).
- Hiến pháp dự án (.specify/memory/constitution.md):
  + Principle VIII: Tuyệt đối không hardcode hệ số phạt, không silent fallback, không mock data.
  + Principle X: Single Source of Truth (SSOT) - Không gán default lấp liếm cấu hình mạng.
================================================================================
"""


def compute_multi_objective_cost(
    utilization: float,
    delay_ms: float,
    loss_ratio: float,
    alpha: float,
    beta: float,
    gamma: float,
    sla_max_delay_ms: float,
) -> float:
    """
    Tính hàm chi phí liên hợp Cost(p) = alpha * U_p + beta * D_p + gamma * L_p
    theo đúng chuẩn đặc tả ITU-T G.114.

    Args:
        utilization: Mức sử dụng băng thông tại liên kết thắt cổ chai lớn nhất (U_p).
        delay_ms: Tổng độ trễ tích lũy toàn tuyến (Delay_total(p) tính bằng ms).
        loss_ratio: Tỷ lệ rớt gói tích lũy toàn tuyến (L_p trong khoảng [0.0, 1.0]).
        alpha: Trọng số băng thông (alpha >= 0).
        beta: Trọng số độ trễ (beta >= 0).
        gamma: Trọng số tỷ lệ rớt gói (gamma >= 0).
        sla_max_delay_ms: Ngân sách độ trễ SLA tối đa (Bắt buộc nạp từ topology metadata SSOT).

    Returns:
        float: Giá trị Cost(p) làm tròn 4 chữ số thập phân.
    """
    if sla_max_delay_ms is None or float(sla_max_delay_ms) <= 0:
        raise ValueError(
            f"[CostMath ERROR] sla_max_delay_ms bắt buộc phải > 0 (nạp từ metadata SSOT), nhận được: {sla_max_delay_ms}"
        )

    # 1. Thành phần Tải U_p (Bottleneck Utilization)
    norm_u = max(0.0, float(utilization))

    # 2. Thành phần Trễ D_p (SLA-Normalized Delay) theo chuẩn ITU-T G.114:
    # D_p = min(1.0, Delay_total(p) / D_SLA)
    norm_d = min(1.0, max(0.0, float(delay_ms) / float(sla_max_delay_ms)))

    # 3. Thành phần Mất gói L_p (Accumulated Packet Loss Rate):
    # L_p nằm trong khoảng [0.0, 1.0]
    norm_l = min(1.0, max(0.0, float(loss_ratio)))

    # Tổng chi phí liên hợp
    cost = (float(alpha) * norm_u) + (float(beta) * norm_d) + (float(gamma) * norm_l)
    return round(cost, 4)
