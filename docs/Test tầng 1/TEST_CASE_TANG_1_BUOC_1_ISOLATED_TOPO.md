# BẢNG THAM CHIẾU KẾT QUẢ ĐỐI CHỨNG TEST CASE TẦNG 1 - BƯỚC 1 (ISOLATED TOPO)

File này lưu trữ các giá trị đầu ra chuẩn (Ground Truth Expected Outputs) để người dùng chạy lệnh terminal đối chứng với các biến `ACTUAL_OUTPUT_*` do runtime tính toán và in ra.

---

## Bảng Đối Sánh Giá Trị Chuẩn Giữa Kỳ Vọng và Thực Tế

| Mã Test Case | Lệnh Chạy Đơn Lẻ Trên Terminal | Biến Runtime In Ra | Kết Quả Chuẩn Đối Chứng (Expected Ground Truth) |
| :--- | :--- | :--- | :--- |
| **TC-01** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_01_triangle_topology_arbitrary_node_names` | `ACTUAL_OUTPUT_PATH` | `[101, 202, 303]` |
| **TC-02** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_02_loop_free_candidate_paths` | `ACTUAL_OUTPUT_CANDIDATE_PATHS` | `[[10, 20, 30], [10, 40, 30]]` |
| **TC-03** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_03_least_loaded_bottleneck_avoidance` | `ACTUAL_OUTPUT_SELECTED_PATH` | `[1, 2, 3]` |
| **TC-04** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_04_least_loaded_tie_breaking_by_residual_bandwidth` | `ACTUAL_OUTPUT_SELECTED_PATH` | `[1, 3]` |
| **TC-05** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_05_fail_fast_missing_ospf_cost` | `ACTUAL_RAISED_EXCEPTION_TYPE`<br>`ACTUAL_RAISED_EXCEPTION_MSG` | `KeyError`<br>Chứa chuỗi: `'Thiếu thông số OSPF Cost cho link s10 <-> s20!'` |
| **TC-06** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_06_fail_fast_missing_or_invalid_capacity` | `ACTUAL_RAISED_EXCEPTION_TYPE`<br>`ACTUAL_RAISED_EXCEPTION_MSG` | `KeyError`<br>Chứa chuỗi: `'Thiếu hoặc sai thông số dung lượng băng thông'` |
| **TC-07** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_07_fail_fast_missing_link_port` | `ACTUAL_RAISED_EXCEPTION_TYPE`<br>`ACTUAL_RAISED_EXCEPTION_MSG` | `KeyError`<br>Chứa chuỗi: `'không tồn tại trong danh sách links'` |
| **TC-08** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_08_disjoint_graph_unreachable_destination` | `ACTUAL_OUTPUT_DIJKSTRA`<br>`ACTUAL_OUTPUT_LEAST_LOADED` | `None`<br>`None` |
| **TC-09** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_09_runtime_gatekeeper_arbitrary_topology_validation` | `ACTUAL_OUTPUT_IS_VALID`<br>`ACTUAL_OUTPUT_ERRORS` | `True`<br>`[]` |
| **TC-10** | `python3 -m unittest tests.test_isolated_dynamic_routing.TestIsolatedTopologyRouting.test_10_gatekeeper_blocks_missing_queue_or_capacity` | `ACTUAL_OUTPUT_IS_VALID`<br>`ACTUAL_OUTPUT_ERRORS_COUNT`<br>`ACTUAL_OUTPUT_ERRORS` | `False`<br>`2`<br>Chứa 2 lỗi về: `'capacity'` và `'max_queue_size'` |

---

## Câu Lệnh Chạy Toàn Bộ Kiểm Thử
```bash
python3 -m unittest tests/test_isolated_dynamic_routing.py
```
