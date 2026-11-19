"""
================================================================================
Tri-Algorithm Comparative Benchmark: Baseline 0 vs Baseline 1 vs Proposed
================================================================================
Kịch bản thử nghiệm đối đầu 3 thuật toán:
1. Baseline 0: Static OSPF Dijkstra (Cố định, không bẻ tuyến khi nghẽn)
2. Baseline 1: Least-Loaded Dynamic (Chỉ bẻ theo nút thắt min-max util)
3. Proposed Method: Cost-based Orchestration (alpha*U + beta*D + gamma*L & Bẻ luồng voi)
================================================================================
"""

import json
import time
from typing import Dict, Any, List

from controller.baseline_controller import Baseline0DijkstraController
from controller.baseline_least_loaded_controller import Baseline1LeastLoadedController
from controller.routing.cost_based import CostBasedRoutingStrategy
from controller.routing.dijkstra import DijkstraRoutingStrategy
from controller.routing.least_loaded import LeastLoadedRoutingStrategy


def run_tri_algorithm_benchmark():
    print("=" * 80)
    print("BẮT ĐẦU CHẠY BENCHMARK ĐỐI ĐẦU 3 THUẬT TOÁN")
    print("BASELINE 0 (OSPF) vs BASELINE 1 (LEAST-LOADED) vs PROPOSED (COST-BASED ORCHESTRATOR)")
    print("=" * 80)

    # Khởi tạo các controller và routing strategies
    bl0 = Baseline0DijkstraController()
    bl1 = Baseline1LeastLoadedController()
    if not hasattr(bl1, "port_loss_map"):
        bl1.port_loss_map = {}
    if not hasattr(bl1, "link_delays"):
        bl1.link_delays = {
            (12, 16): 10.0, (16, 7): 10.0,
            (12, 15): 20.0, (15, 7): 20.0,
            (12, 17): 30.0, (17, 7): 30.0,
        }
    proposed = CostBasedRoutingStrategy(alpha=0.5, beta=0.3, gamma=0.2)

    scenarios = [
        {
            "id": "SCENARIO_1_IDLE",
            "name": "Kịch bản 1: Mạng rảnh (0% Tải toàn mạng)",
            "wan2_load_mbps": 0.0,
            "wan1_load_mbps": 0.0,
            "wan3_load_mbps": 0.0,
            "wan1_loss_ratio": 0.0,
        },
        {
            "id": "SCENARIO_2_WAN2_SURGE",
            "name": "Kịch bản 2: Tuyến chính WAN2 quá tải 90% (45M/50M)",
            "wan2_load_mbps": 45.0,
            "wan1_load_mbps": 0.0,
            "wan3_load_mbps": 0.0,
            "wan1_loss_ratio": 0.0,
        },
        {
            "id": "SCENARIO_3_WAN1_LOSSY_WAN2_CONGESTED",
            "name": "Kịch bản 3: WAN2 nghẽn 90%, WAN1 rớt gói 15% (Chất lượng suy giảm)",
            "wan2_load_mbps": 45.0,
            "wan1_load_mbps": 5.0,
            "wan3_load_mbps": 0.0,
            "wan1_loss_ratio": 0.15,
        },
        {
            "id": "SCENARIO_4_ALL_ACTIVE_DIFFERENT_DELAYS",
            "name": "Kịch bản 4: Tải phân tán đa dạng (WAN2 85%, WAN1 40%, WAN3 10%)",
            "wan2_load_mbps": 42.5,
            "wan1_load_mbps": 8.0,
            "wan3_load_mbps": 1.0,
            "wan1_loss_ratio": 0.0,
        }
    ]

    results = []

    for sc in scenarios:
        print(f"\n---> {sc['name']}")
        # Đồng bộ trạng thái tải vào bl1 và context của proposed
        bl1.port_bandwidth_map[(12, 3)] = sc["wan2_load_mbps"]
        bl1.port_bandwidth_map[(12, 2)] = sc["wan1_load_mbps"]
        bl1.port_bandwidth_map[(12, 4)] = sc["wan3_load_mbps"]
        bl1.port_loss_map[(12, 2)] = sc["wan1_loss_ratio"]

        # 1. Baseline 0 quyết định
        path_bl0 = bl0.find_path(12, 7)

        # 2. Baseline 1 quyết định
        path_bl1 = bl1.find_path(12, 7)

        # 3. Proposed Method quyết định
        path_proposed = proposed.calculate_path(12, 7, bl1)
        cost_val, u_val, d_val, l_val = proposed.evaluate_path(path_proposed, bl1)

        print(f"  * Baseline 0 (Static OSPF)       : {path_bl0}")
        print(f"  * Baseline 1 (Least-Loaded)      : {path_bl1}")
        print(f"  * Proposed (Cost-Based Smart)    : {path_proposed} | Cost={cost_val:.3f} (U={u_val*100:.1f}%, D={d_val:.1f}ms, Loss={l_val*100:.1f}%)")

        results.append({
            "scenario_id": sc["id"],
            "name": sc["name"],
            "baseline_0_path": path_bl0,
            "baseline_1_path": path_bl1,
            "proposed_path": path_proposed,
            "proposed_metrics": {
                "total_cost": round(cost_val, 4),
                "bottleneck_util": round(u_val, 3),
                "total_delay_ms": round(d_val, 1),
                "loss_ratio": round(l_val, 4)
            }
        })

    out_file = "/home/pbl4/PBL4/docs/benchmark_tri_algorithm_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nĐÃ HOÀN TẤT CHẠY BENCHMARK 3 THUẬT TOÁN! Kết quả xuất ra: {out_file}")


if __name__ == "__main__":
    run_tri_algorithm_benchmark()
