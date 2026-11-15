# Kế hoạch Chuyển đổi Quản lý Gói và Môi trường Dự án PBL4 sang UV (Astral)

## 1. Mục tiêu
- Chuẩn hóa quản lý phụ thuộc (dependencies) của dự án PBL4 bằng công cụ **uv** (Astral uv).
- Khởi tạo file cấu hình chuẩn hiện đại `pyproject.toml` và khóa phiên bản chính xác thông qua `uv.lock`.
- Giữ nguyên tính tương thích 100% với môi trường SDN (Mininet, Ryu 4.34, Eventlet, PyTorch, FastAPI).
- Tuyệt đối tuân thủ **Hiến chương Dự án (Constitution Principle VIII)**: Không hardcode version lạ, không silent fallback, không mock.

## 2. Các bước thực hiện
1. **Thiết lập pyproject.toml**:
   - Khởi tạo metadata dự án `PBL4` với Python `>=3.10`.
   - Di chuyển danh mục dependencies từ `requirements.txt` sang khối `[project.dependencies]` trong `pyproject.toml`.
   - Phân chia `[project.optional-dependencies]` cho nhóm `test` và `dev`.
2. **Khởi tạo và giải quyết uv lockfile (`uv.lock`)**:
   - Sử dụng lệnh `uv lock` / `uv pip compile` để sinh khóa phụ thuộc nhất quán.
   - Kiểm tra khả năng đồng bộ qua `uv sync` hoặc `uv pip install`.
3. **Cập nhật scripts & tài liệu**:
   - Hướng dẫn các câu lệnh chuẩn hàng ngày:
     - `uv sync`: Đồng bộ toàn bộ môi trường ảo `.venv`.
     - `uv run <command>`: Chạy script trực tiếp trong môi trường uv (ví dụ: `uv run ryu-manager ...`, `uv run python3 -m unittest`).
     - `uv add <package>`: Thêm thư viện mới thay thế cho `pip install`.
4. **Kiểm tra và Xác nhận tính tương thích**:
   - Chạy thử toàn bộ unit test với môi trường uv.
   - Đảm bảo Ryu và backend FastAPI hoạt động ổn định.
