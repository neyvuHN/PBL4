.PHONY: help ryu ryu-stp topo backend backend-manual client frontend validate-topo \
        ryu-leaf-spine backend-leaf-spine topo-leaf-spine scenario-leaf-spine \
        plot-ui-csv plot-ui-compare \
        clean-mn clean-ryu clean-iperf clean-all \
        case-0 case-1 case-2 case-3 \
        scenario-1 scenario-2 scenario-3 scenario-4 scenario-5

PYTHON = python3
RYU_APPS = ryu.app.ofctl_rest ryu.app.rest_topology
RECORD_RUN ?=
TOPOLOGY_METADATA_PATH ?=

ifneq ($(strip $(TOPOLOGY_METADATA_PATH)),)
export TOPOLOGY_METADATA_PATH
endif

SUDO_TOPO_ENV = $(if $(strip $(TOPOLOGY_METADATA_PATH)),TOPOLOGY_METADATA_PATH="$(strip $(TOPOLOGY_METADATA_PATH))",)

define RUN_RYU_WITH_OPT_LOG
	@if [ -n "$(strip $(RECORD_RUN))" ]; then \
		mkdir -p "logs/experiments/$(strip $(RECORD_RUN))"; \
		echo ">>> [RECORD_RUN=$(strip $(RECORD_RUN))] Ghi log Ryu (lọc GET 200) vào logs/experiments/$(strip $(RECORD_RUN))/ryu.log"; \
		bash -o pipefail -c '$(1) 2>&1 | awk "/\"GET \/(v1\.0|stats)\/[^\"]*\" 200 / { next } { print; fflush() }" | tee "logs/experiments/$(strip $(RECORD_RUN))/ryu.log"'; \
	else \
		$(1); \
	fi
endef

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
	@echo "2. Chạy 5 Kịch Bản Kiểm Thử Mininet:"
	@echo "   make scenario-1   : KB1 - Tải nền bình thường (Normal Workload)"
	@echo "   make scenario-2   : KB2 - Giờ cao điểm đa luồng (Peak Hours)"
	@echo "   make scenario-3   : KB3 - Quá tải & nghẽn mạng WAN (Congestion)"
	@echo "   make scenario-4   : KB4 - Đứt cáp s12-s16 & phục hồi (Link Failure)"
	@echo "   make scenario-5   : KB5 - Golden Benchmark liên hoàn 190s"
	@echo ""
	@echo "3. Các Lệnh Hệ Thống & Quản Trị:"
	@echo "   make ryu          : Chạy Ryu Controller (Standard BFS Routing)"
	@echo "   make ryu-stp      : Chạy Ryu Controller (kèm STP chống loop)"
	@echo "   make topo         : Khởi chạy Mininet Topology cơ bản (sudo)"
	@echo "   make backend      : Khởi chạy FastAPI Backend Server (AUTO_AI)"
	@echo "   make backend-manual: Khởi chạy FastAPI Backend Server (MANUAL - cho case-0/case-1)"
	@echo "   make frontend     : Khởi chạy Next.js Web NOC Dashboard"`
	@echo "   make validate-topo: Kiểm tra hợp lệ file topology JSON (mặc định topology_metadata.json, hoặc thêm TOPOLOGY_METADATA_PATH=...)"
	@echo "   make clean-all    : Dọn dẹp toàn bộ Mininet, Ryu, iPerf & giải phóng cổng"
	@echo ""
	@echo "4. Bật Tự Động Ghi CSV/Log Thực Nghiệm (Mặc định TẮT):"
	@echo "   Thêm RECORD_RUN=<ten_phien> (vd: make backend RECORD_RUN=case3)"
	@echo "   Output: logs/experiments/<ten_phien>/{telemetry.csv,backend.log,ryu.log,port_events.json,ping.log,link_events.json,iperf/}"
	@echo ""
	@echo "5. Demo Topology-Agnostic (Leaf-Spine 3x3 - đổi JSON không sửa code):"
	@echo "   make ryu-leaf-spine       : Terminal 1 - Ryu (TOPOLOGY_METADATA_PATH=...leaf_spine.json)"
	@echo "   make backend-leaf-spine   : Terminal 2 - Backend AI"
	@echo "   make topo-leaf-spine      : Terminal 3 - Mininet (rồi bấm Run từ Web NOC)"
	@echo "   make scenario-leaf-spine  : Terminal 3 - Mininet + chạy thẳng scenario_leaf_spine_demo.yaml"
	@echo "   make frontend             : Terminal 4 - Web NOC Dashboard"
	@echo "6. Demo whole new topology (vd: topology_metadata_large.json)"
	@echo "   make ryu TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json"
	@echo "   make backend TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json"
	@echo "   make topo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_large.json"
	@echo "7. Vẽ biểu đồ nhanh từ file CSV xuất trên Web NOC (Export CSV):"
	@echo "   make plot-ui-csv CSV=logs/experiments/sdn-telemetry-history-AI_warmup.csv Y_MAX=170"
	@echo "   make plot-ui-compare CSVS=\"c1.csv c2.csv c3.csv\" LABELS='\"Case 1\" \"Case 2\" \"Case 3\"' OUT=compare.svg Y_MAX=170"
	@echo "=================================================================="

# ==============================================================================
# 1. 4 TRƯỜNG HỢP THUẬT TOÁN ĐIỀU PHỐI (CHẠY TẠI TERMINAL 1)
# ==============================================================================

# TH0: Không điều phối (Baseline OSPF: dồn vào đường ngắn nhất, không bẻ tuyến khi nghẽn)
case-0:
	@echo ">>> [Trường hợp 0] Khởi chạy Baseline 0 (Static Dijkstra OSPF Cost)..."
	$(call RUN_RYU_WITH_OPT_LOG,uv run ryu-manager controller/baseline_controller.py $(RYU_APPS))

# TH1: Điều phối phản ứng (Reactive SDN: phát hiện quá tải/đứt cáp và bẻ tuyến động)
case-1:
	@echo ">>> [Trường hợp 1] Khởi chạy Baseline 1 (Reactive SDN Least-Loaded Dynamic)..."
	$(call RUN_RYU_WITH_OPT_LOG,uv run ryu-manager controller/baseline_least_loaded_controller.py $(RYU_APPS))

# TH2: Điều phối chủ động với AI (Proactive AI-SDN: dự báo trước đỉnh tải T+5s)
case-2:
	@echo ">>> [Trường hợp 2] Khởi chạy Điều phối chủ động với AI (Strategy Pattern)..."
	$(call RUN_RYU_WITH_OPT_LOG,uv run ryu-manager controller/ryu_app.py $(RYU_APPS))

# TH3: Mở rộng băng thông động (AI Bandwidth Scaling: nâng WAN2 lên 120M khi cả 3 WAN quá tải)
case-3:
	@echo ">>> [Trường hợp 3] Kích hoạt Co giãn băng thông động (Scale WAN2: 50M -> 120 Mbps)..."
	sudo tc qdisc change dev s12-eth3 root tbf rate 120mbit burst 100k latency 50ms 2>/dev/null || true
	sudo tc qdisc change dev s16-eth1 root tbf rate 120mbit burst 100k latency 50ms 2>/dev/null || true
	@echo ">>> [AI Bandwidth Scaling] Đã nâng băng thông tuyến chính lên 120 Mbps đáp ứng tải cao điểm!"

# ==============================================================================
# 2. 5 KỊCH BẢN KIỂM THỬ MININET (CHẠY TẠI TERMINAL 2)
# ==============================================================================

SEED_ARG = $(if $(strip $(SEED)),--seed $(strip $(SEED)),)

# KB1: Tải nền bình thường (Normal Traffic Baseline)
scenario-1:
	sudo $(SUDO_TOPO_ENV) RECORD_RUN="$(strip $(RECORD_RUN))" PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_1_normal_traffic.yaml $(SEED_ARG)

# KB2: Giờ cao điểm đa luồng & tải chiều về Downstream (Peak Hours)
scenario-2:
	sudo $(SUDO_TOPO_ENV) RECORD_RUN="$(strip $(RECORD_RUN))" PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_2_peak_hours.yaml $(SEED_ARG)

# KB3: Quá tải & nghẽn mạng WAN, xung Microburst (Network Congestion)
scenario-3:
	sudo $(SUDO_TOPO_ENV) RECORD_RUN="$(strip $(RECORD_RUN))" PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_3_network_congestion.yaml $(SEED_ARG)

# KB4: Sự cố đứt cáp quang tuyến chính s12-s16 & phục hồi (Link Failure & Failover)
scenario-4:
	sudo $(SUDO_TOPO_ENV) RECORD_RUN="$(strip $(RECORD_RUN))" PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_4_link_failure.yaml $(SEED_ARG)

# KB5: Benchmark toàn diện 190s đối chứng cả 4 trường hợp (Golden Benchmark)
scenario-5:
	sudo $(SUDO_TOPO_ENV) RECORD_RUN="$(strip $(RECORD_RUN))" PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_5_ai_rerouting_benchmark.yaml $(SEED_ARG)

# ==============================================================================
# 3. CÁC TIỆN ÍCH HỆ THỐNG VÀ DỌN DẸP
# ==============================================================================

ryu:
	$(call RUN_RYU_WITH_OPT_LOG,uv run ryu-manager --observe-links controller/ryu_app.py $(RYU_APPS))

ryu-stp:
	$(call RUN_RYU_WITH_OPT_LOG,uv run ryu-manager controller/ryu_app.py ryu.app.simple_switch_stp_13 ryu.app.ofctl_rest)

topo:
	sudo $(SUDO_TOPO_ENV) RECORD_RUN="$(strip $(RECORD_RUN))" PYTHONPATH=. $(PYTHON) network/topo_v1.py

backend:
	RECORD_RUN="$(strip $(RECORD_RUN))" uv run $(PYTHON) -m backend_ai.main

backend-manual:
	RECORD_RUN="$(strip $(RECORD_RUN))" BACKEND_MODE=MANUAL uv run $(PYTHON) -m backend_ai.main

frontend:
	cd frontend && npm run dev

VALIDATE_TARGET = $(if $(strip $(TOPOLOGY_METADATA_PATH)),$(strip $(TOPOLOGY_METADATA_PATH)),backend_ai/config/topology_metadata.json)

validate-topo:
	@echo ">>> [Gatekeeper] Đang kiểm tra topology metadata: $(VALIDATE_TARGET)"
	@PYTHONPATH=. uv run $(PYTHON) -c 'import sys; from backend_ai.utils.topology_validator import validate_topology_metadata; p = sys.argv[1]; ok, errs = validate_topology_metadata(p, require_orchestration_profiles=True); print("Valid:", ok); [print(" -", e) for e in errs]; sys.exit(1) if not ok else None; from backend_ai.services.topology_service import TopologyService; ts = TopologyService(metadata_path=p); fab = ts.discover_transit_paths(); print("Transit paths:", [x["path_id"] for x in fab["sorted_paths"]], "Default:", fab["default_path_id"])' "$(VALIDATE_TARGET)"

# ==============================================================================
# 4. DEMO TOPOLOGY-AGNOSTIC (LEAF-SPINE 3x3 - COPY/PASTE HOẶC CHẠY SHORTCUT)
# ==============================================================================
# Lệnh chuyển nhanh khi demo trước hội đồng (không sửa 1 dòng code):
#   # Terminal 1 - Ryu Controller
#   make ryu TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_leaf_spine.json
#   # Terminal 2 - Backend AI
#   make backend TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_leaf_spine.json
#   # Terminal 3 - Mininet + Demo Scenario (hoặc make topo rồi bấm Run từ Web NOC)
#   make topo TOPOLOGY_METADATA_PATH=backend_ai/config/topology_metadata_leaf_spine.json
#   # Terminal 4 - Web NOC
#   make frontend

LEAF_SPINE_META = backend_ai/config/topology_metadata_leaf_spine.json

ryu-leaf-spine:
	TOPOLOGY_METADATA_PATH=$(LEAF_SPINE_META) $(MAKE) ryu TOPOLOGY_METADATA_PATH=$(LEAF_SPINE_META)

backend-leaf-spine:
	TOPOLOGY_METADATA_PATH=$(LEAF_SPINE_META) $(MAKE) backend TOPOLOGY_METADATA_PATH=$(LEAF_SPINE_META)

topo-leaf-spine:
	TOPOLOGY_METADATA_PATH=$(LEAF_SPINE_META) $(MAKE) topo TOPOLOGY_METADATA_PATH=$(LEAF_SPINE_META)

scenario-leaf-spine:
	sudo TOPOLOGY_METADATA_PATH=$(LEAF_SPINE_META) RECORD_RUN="$(strip $(RECORD_RUN))" PYTHONPATH=. $(PYTHON) network/topo_v1.py -c scenarios/scenario_leaf_spine_demo.yaml $(SEED_ARG)

# ==============================================================================
# 5. VẼ BIỂU ĐỒ NHANH TỪ FILE CSV XUẤT TRÊN WEB NOC (EXPORT CSV)
# ==============================================================================
PLOT_PYTHON = $(if $(wildcard .venv/bin/python),.venv/bin/python,$(PYTHON))
Y_MAX_ARG = $(if $(strip $(Y_MAX)),--y-max $(strip $(Y_MAX)),)
OUT_ARG = $(if $(strip $(OUT)),-o "$(strip $(OUT))",)
TITLE_ARG = $(if $(strip $(TITLE)),--title "$(strip $(TITLE))",)
LABELS_ARG = $(if $(strip $(LABELS)),--labels $(LABELS),)

plot-ui-csv:
	@if [ -z "$(strip $(CSV))" ]; then \
		echo "[ERROR] Thiếu tham số CSV=... (Principle VIII: không dùng file mặc định)." >&2; \
		echo "Ví dụ: make plot-ui-csv CSV=logs/experiments/sdn-telemetry-history-AI_warmup.csv Y_MAX=170" >&2; \
		exit 1; \
	fi
	$(PLOT_PYTHON) scripts/plot_ui_telemetry_csv.py "$(strip $(CSV))" $(Y_MAX_ARG) $(OUT_ARG) $(TITLE_ARG)

plot-ui-compare:
	@if [ -z "$(strip $(CSVS))" ]; then \
		echo "[ERROR] Thiếu tham số CSVS=... (Principle VIII: không dùng file mặc định)." >&2; \
		echo "Ví dụ: make plot-ui-compare CSVS=\"case1.csv case2.csv case3.csv\" LABELS='\"Case 1\" \"Case 2\" \"Case 3\"' OUT=compare.svg Y_MAX=170" >&2; \
		exit 1; \
	fi
	$(PLOT_PYTHON) scripts/plot_ui_telemetry_csv.py $(CSVS) $(LABELS_ARG) $(OUT_ARG) $(Y_MAX_ARG) $(TITLE_ARG)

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
