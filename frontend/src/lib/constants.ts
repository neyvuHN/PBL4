/**
 * Network Configuration Constants (Frontend Single Source of Truth)
 * Đồng bộ với network/config.py và topo_v1.py.
 * Sử dụng làm giá trị mặc định an toàn cho Frontend khi chưa tải xong dữ liệu từ Backend.
 */

export const NETWORK_DEFAULTS = {
  // Dung lượng băng thông thắt cổ chai mặc định khi chưa có dữ liệu từ backend API
  DEFAULT_CAPACITY_MBPS: 50.0,
  
  // Tương thích ngược
  get PRIMARY_CAPACITY_MBPS(): number {
    return this.DEFAULT_CAPACITY_MBPS;
  },
  get BACKUP_CAPACITY_MBPS(): number {
    return 10.0;
  },
  
  // Tỷ lệ ngưỡng kích hoạt và phục hồi
  SURGE_THRESHOLD_RATIO: 0.85, // 85%
  RESTORE_RATIO: 0.60,         // 60%

  // Tính toán ngưỡng tự động (không hardcode số trần)
  get SURGE_THRESHOLD_MBPS(): number {
    return Number((this.DEFAULT_CAPACITY_MBPS * this.SURGE_THRESHOLD_RATIO).toFixed(1)); // 42.5
  },
  get RESTORE_THRESHOLD_MBPS(): number {
    return Number((this.DEFAULT_CAPACITY_MBPS * this.RESTORE_RATIO).toFixed(1)); // 30.0
  },
} as const;

/**
 * Cấu hình dải trượt (Slider Constraints) cho giao diện cài đặt ngưỡng
 */
export const THRESHOLD_SLIDER_CONFIG = {
  MIN_PERCENT: 50,  // Ngưỡng tối thiểu hợp lý (50%)
  MAX_PERCENT: 95,  // Ngưỡng tối đa an toàn (95%)
  STEP: 1,          // Bước nhảy 1%
} as const;


