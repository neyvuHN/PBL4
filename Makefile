.PHONY: ryu ryu-stp topo backend client frontend clean-mn clean-ryu clean-iperf clean-all help

help:
	@echo "=================================================================="
	@echo "             PBL4 SDN-AI SYSTEM CONTROL MAKEFILE                  "
	@echo "=================================================================="
	@echo "make ryu          : Chạy Ryu Controller (Standard BFS Routing)"
	@echo "make ryu-stp      : Chạy Ryu Controller (kèm STP chống lặp loop)"
	@echo "make topo         : Khởi chạy Mininet Topology (yêu cầu sudo)"
	@echo "make backend      : Khởi chạy FastAPI Backend Server"
	@echo "make client       : Khởi chạy Telemetry Client đọc số liệu Ryu"
	@echo "make frontend     : Khởi chạy Next.js Web NOC Dashboard"
	@echo "------------------------------------------------------------------"
	@echo "make clean-mn     : Dọn dẹp rác Mininet (sudo mn -c)"
	@echo "make clean-ryu    : Ép tắt tiến trình ryu-manager bị treo"
	@echo "make clean-iperf  : Dừng mọi tiến trình iperf client/server"
	@echo "make clean-all    : Dọn dẹp toàn bộ Mininet, Ryu, và iPerf"
	@echo "=================================================================="

# Terminal 1: Ryu Controller (chạy qua uv run để tự nhận .venv đã patch chuẩn)
ryu:
	uv run ryu-manager --observe-links controller/ryu_app.py ryu.app.ofctl_rest ryu.app.rest_topology

# Terminal 1 (Tùy chọn STP cho topo vòng lặp phức tạp):
ryu-stp:
	uv run ryu-manager controller/ryu_app.py ryu.app.simple_switch_stp_13 ryu.app.ofctl_rest

# Terminal 2: Mininet Topology (Bắt buộc sudo và Python hệ thống chứa thư viện mininet)
topo:
	sudo PYTHONPATH=. python3 network/topo_v1.py

# Terminal 3: Backend FastAPI Server
backend:
	uv run python -m backend_ai.main

# Terminal 4: Telemetry Client
client:
	uv run python -m controller.client

# Terminal 5: Next.js Frontend Dashboard
frontend:
	cd frontend && npm run dev

# --- CÁC LỆNH DỌN DẸP TIỆN ÍCH ---
clean-mn:
	sudo mn -c

clean-ryu:
	pkill -9 -f ryu-manager || true

clean-iperf:
	sudo pkill -9 -f iperf || true

clean-all: clean-iperf clean-mn clean-ryu
	@echo "Đã dọn dẹp sạch sẽ toàn bộ môi trường Mininet, Ryu và iPerf!"


# --- CÁC LỆNH DỌN DẸP TIỆN ÍCH ---
clean-mn:
	sudo mn -c

clean-ryu:
	pkill -9 -f ryu-manager || true

clean-iperf:
	sudo pkill -9 -f iperf || true

clean-all: clean-iperf clean-mn clean-ryu
	@echo "Đã dọn dẹp sạch sẽ toàn bộ môi trường Mininet, Ryu và iPerf!"