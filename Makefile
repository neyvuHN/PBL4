.PHONY: help ryu ryu-stp topo backend client frontend \
        clean-mn clean-ryu clean-iperf clean-all \
        case-0 case-1 case-2 case-3 \
        scenario-1 scenario-2 scenario-3 scenario-4 scenario-5 scenario-6 scenario-7 \
        collect-1 collect-2 collect-3 collect-4 collect-5 collect-6 collect-7 preprocess

PYTHON = python3
RYU_APPS = ryu.app.ofctl_rest ryu.app.rest_topology

# Biến Random Seed (có thể truyền từ CLI: ví dụ make collect-1 SEED=100)
SEED ?=
SEED_FLAG = $(if $(SEED),--seed $(SEED),)

help:
	@echo "=================================================================="
	@echo "             PBL4 SDN-AI SYSTEM CONTROL MAKEFILE                  "
	@echo "=================================================================="
	@echo "1. Chạy 4 Trường Hợp Thuật Toán Điều Phối:"
	@echo "   make case-0       : TH0 - Không điều phối (Baseline OSPF / Dijkstra)"
	@echo "   make case-1       : TH1 - Điều phối phản ứng (Reactive SDN / Least-Loaded)"
	@echo "   make case-2       : TH2 - Điều phối chủ động với AI (Proactive AI-SDN)"
	@echo "   make case-3       : TH3 - Mở rộng băng thông động (AI Bandwidth Scaling 120M)"
	@echo ""
	@echo "2. Chạy 7 Kịch Bản Kiểm Thử Mininet:"
	@echo "   make scenario-1   : KB1 - Tải nền bình thường (Normal Workload - 120s)"
	@echo "   make scenario-2   : KB2 - Giờ cao điểm đa luồng (Peak Hours - 130s)"
	@echo "   make scenario-3   : KB3 - Nghẽn leo dốc bậc thang (Progressive Creeping Congestion - 140s)"
	@echo "   make scenario-4   : KB4 - Nghẽn xung nhọn UDP & Microburst (Sudden Surge Congestion - 140s)"
	@echo "   make scenario-5   : KB5 - Sao lưu lớn TCP qua WAN gây nghẽn (Large TCP Backup Congestion - 130s)"
	@echo "   make scenario-6   : KB6 - Sự cố đứt cáp quang s12-s16 & phục hồi (Link Failure & Failover - 120s)"
	@echo "   make scenario-7   : KB7 - Golden Benchmark liên hoàn 190s đối chứng cả 4 trường hợp"
	@echo ""
	@echo "3. Thu Thập Dataset Chuỗi Thời Gian (Ghi CSV vào data/raw/):"
	@echo "   make collect-1 [SEED=N] : Thu thập dataset KB1 (mặc định data/raw/dataset_scenario_1.csv, có SEED: _seedN.csv)"
	@echo "   make collect-2 [SEED=N] : Thu thập dataset KB2 (130s)"
	@echo "   make collect-3 [SEED=N] : Thu thập dataset KB3 (140s)"
	@echo "   make collect-4 [SEED=N] : Thu thập dataset KB4 (140s)"
	@echo "   make collect-5 [SEED=N] : Thu thập dataset KB5 (130s)"
	@echo "   make preprocess         : Tiền xử lý tự động gộp tất cả raw kịch bản 1-5 thành data/processed/traffic_dataset.csv"
	@echo ""
	@echo "4. Các Lệnh Hệ Thống & Quản Trị:"
	@echo "   make ryu          : Chạy Ryu Controller (Standard BFS Routing)"
	@echo "   make ryu-stp      : Chạy Ryu Controller (kèm STP chống loop)"
	@echo "   make topo         : Khởi chạy Mininet Topology cơ bản (sudo)"
	@echo "   make backend      : Khởi chạy FastAPI Backend Server"
	@echo "   make client       : Khởi chạy Telemetry Client đọc số liệu Ryu"
	@echo "   make frontend     : Khởi chạy Next.js Web NOC Dashboard"
	@echo "   make clean-all    : Dọn dẹp toàn bộ Mininet, Ryu, iPerf & giải phóng cổng"
	@echo "=================================================================="

# ==============================================================================
# 1. 4 TRƯỜNG HỢP THUẬT TOÁN ĐIỀU PHỐI (CHẠY TẠI TERMINAL 1)
# ==============================================================================

# TH0: Không điều phối (Baseline OSPF: dồn vào đường ngắn nhất, không bẻ tuyến khi nghẽn)
case-0:
	@echo ">>> [Trường hợp 0] Khởi chạy Baseline 0 (Static Dijkstra OSPF Cost)..."
	uv run ryu-manager controller/baseline_controller.py $(RYU_APPS)

# TH1: Điều phối phản ứng (Reactive SDN: phát hiện quá tải/đứt cáp và bẻ tuyến động)
case-1:
	@echo ">>> [Trường hợp 1] Khởi chạy Baseline 1 (Reactive SDN Least-Loaded Dynamic)..."
	uv run ryu-manager controller/baseline_least_loaded_controller.py $(RYU_APPS)

# TH2: Điều phối chủ động với AI (Proactive AI-SDN: dự báo trước đỉnh tải T+5s)
case-2:
	@echo ">>> [Trường hợp 2] Khởi chạy Điều phối chủ động với AI (Strategy Pattern)..."
	uv run ryu-manager controller/ryu_app_strategy.py $(RYU_APPS)

# TH3: Mở rộng băng thông động (AI Bandwidth Scaling: nâng WAN2 lên 120M khi cả 3 WAN quá tải)
case-3:
	@echo ">>> [Trường hợp 3] Kích hoạt Co giãn băng thông động (Scale WAN2: 50M -> 120 Mbps)..."
	sudo tc qdisc change dev s12-eth3 root tbf rate 120mbit burst 100k latency 50ms 2>/dev/null || true
	sudo tc qdisc change dev s16-eth1 root tbf rate 120mbit burst 100k latency 50ms 2>/dev/null || true
	@echo ">>> [AI Bandwidth Scaling] Đã nâng băng thông tuyến chính lên 120 Mbps đáp ứng tải cao điểm!"

# ==============================================================================
# 2. 7 KỊCH BẢN KIỂM THỬ MININET (CHẠY TẠI TERMINAL 2)
# ==============================================================================

# KB1: Tải nền bình thường (Normal Traffic Baseline)
scenario-1:
	sudo PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_1_normal_traffic.yaml $(SEED_FLAG)

# KB2: Giờ cao điểm đa luồng & tải chiều về Downstream (Peak Hours)
scenario-2:
	sudo PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_2_peak_hours.yaml $(SEED_FLAG)

# KB3: Nghẽn mạng tích tụ từ từ dạng dốc bậc thang (Progressive Creeping Congestion)
scenario-3:
	sudo PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_3_progressive_congestion.yaml $(SEED_FLAG)

# KB4: Quá tải xung nhọn UDP & vi xung Microburst (Sudden Surge Congestion)
scenario-4:
	sudo PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_4_sudden_burst_congestion.yaml $(SEED_FLAG)

# KB5: Sao lưu dữ liệu lớn TCP qua WAN gây nghẽn (Large TCP Backup Congestion)
scenario-5:
	sudo PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_5_large_backup_congestion.yaml $(SEED_FLAG)

# KB6: Sự cố đứt cáp quang tuyến chính s12-s16 & phục hồi (Link Failure & Failover)
scenario-6:
	sudo PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_6_link_failure.yaml $(SEED_FLAG)

# KB7: Benchmark toàn diện 190s đối chứng cả 4 trường hợp (Golden Benchmark)
scenario-7:
	sudo PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_7_golden_benchmark.yaml $(SEED_FLAG)

# ==============================================================================
# 3. THU THẬP DATASET CHUỖI THỜI GIAN (GHI FILE CSV VÀO data/raw/)
# Tích hợp Master Orchestrator: Tự động khởi chạy Mininet, thu thập và dọn dẹp sạch sẽ
# ==============================================================================
collect-1:
	$(PYTHON) tools/collect_dataset.py -s 1 --run-mininet $(SEED_FLAG)

collect-2:
	$(PYTHON) tools/collect_dataset.py -s 2 --run-mininet $(SEED_FLAG)

collect-3:
	$(PYTHON) tools/collect_dataset.py -s 3 --run-mininet $(SEED_FLAG)

collect-4:
	$(PYTHON) tools/collect_dataset.py -s 4 --run-mininet $(SEED_FLAG)

collect-5:
	$(PYTHON) tools/collect_dataset.py -s 5 --run-mininet $(SEED_FLAG)

collect-6:
	$(PYTHON) tools/collect_dataset.py -s 6 --run-mininet $(SEED_FLAG)

collect-7:
	$(PYTHON) tools/collect_dataset.py -s 7 --run-mininet $(SEED_FLAG)

preprocess:
	uv run $(PYTHON) tools/preprocess_dataset.py

# ==============================================================================
# 4. CÁC TIỆN ÍCH HỆ THỐNG VÀ DỌN DẸP
# ==============================================================================

ryu:
	uv run ryu-manager --observe-links controller/ryu_app.py $(RYU_APPS)

ryu-stp:
	uv run ryu-manager controller/ryu_app.py ryu.app.simple_switch_stp_13 ryu.app.ofctl_rest

topo:
	sudo PYTHONPATH=. $(PYTHON) network/topo_v1.py

backend:
	uv run $(PYTHON) -m backend_ai.main

client:
	uv run $(PYTHON) -m controller.client

frontend:
	cd frontend && npm run dev

clean-mn:
	sudo mn -c

clean-ryu:
	killall -9 ryu-manager 2>/dev/null || true

clean-iperf:
	sudo killall -9 iperf3 ping 2>/dev/null || true

clean-all: clean-mn clean-ryu clean-iperf
	fuser -k 8000/tcp 2>/dev/null || true
	fuser -k 8080/tcp 2>/dev/null || true
	fuser -k 6653/tcp 2>/dev/null || true
	@echo ">>> Đã dọn dẹp sạch sẽ toàn bộ môi trường!"
