#!/bin/bash
# PBL4 - Automatic Environment Setup & Ryu Patch Script

echo "===================================================="
echo "  PBL4 - KHỞI TẠO VÀ ĐỒNG BỘ MÔI TRƯỜNG RYU & AI    "
echo "===================================================="

# 1. Tạo Virtual Environment ryu-env nếu chưa có
if [ ! -d "ryu-env" ]; then
    echo "[1/3] Đang tạo môi trường ảo Python (ryu-env)..."
    python3 -m venv ryu-env
else
    echo "[1/3] Môi trường ảo ryu-env đã tồn tại."
fi

# 2. Kích hoạt venv và cài đặt dependencies
echo "[2/3] Đang hạ cấp setuptools và cài đặt thư viện từ requirements.txt..."
source ryu-env/bin/activate
pip install "setuptools<67" wheel legacy-cgi
pip install --no-build-isolation -r requirements.txt

# 3. Tự động sửa lỗi ALREADY_HANDLED trong ryu/app/wsgi.py
echo "[3/3] Đang tự động patch lỗi 'ALREADY_HANDLED' trong Ryu Controller..."
python3 -c "
import os, ryu
wsgi_path = os.path.join(os.path.dirname(ryu.__file__), 'app/wsgi.py')
if os.path.exists(wsgi_path):
    with open(wsgi_path, 'r', encoding='utf-8') as f:
        content = f.read()
    target = 'from eventlet.wsgi import ALREADY_HANDLED'
    replacement = 'try:\\n        from eventlet.wsgi import ALREADY_HANDLED\\n    except ImportError:\\n        ALREADY_HANDLED = None'
    if target in content:
        content = content.replace(target, replacement)
        with open(wsgi_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print('  => [OK] Đã patch file ryu/app/wsgi.py thành công!')
    else:
        print('  => [INFO] File ryu/app/wsgi.py đã được patch trước đó.')
else:
    print('  => [WARN] Không tìm thấy file ryu/app/wsgi.py.')
"

echo "===================================================="
echo "  HOÀN THÀNH! Để sử dụng môi trường, gõ lệnh:       "
echo "  source ryu-env/bin/activate                       "
echo "===================================================="
