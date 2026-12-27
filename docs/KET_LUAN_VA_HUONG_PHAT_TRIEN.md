# KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN (BÁO CÁO PBL4)

> Tài liệu này lưu lại toàn bộ nội dung chuẩn hóa của phần **Kết luận và Hướng phát triển** dùng cho báo cáo, kèm phần **Giải thích chi tiết các thuật ngữ và giải pháp phát triển** để phục vụ ôn tập trước khi bảo vệ.

---

## PHẦN A. NỘI DUNG ĐƯA VÀO BÁO CÁO

### 1. Kết luận chung về kết quả đạt được

Đề tài **“Xây dựng hệ thống giám sát lưu lượng và tự động điều phối tài nguyên mạng dựa trên dự đoán bằng AI”** đã hoàn thành các mục tiêu đề ra, xây dựng thành công vòng lặp điều khiển tự động khép kín trên kiến trúc 4 tầng tách lớp (*Data Plane – Control Plane – Application & AI Plane – Management Plane*). Những kết quả nổi bật mà nhóm đạt được gồm:

* **Kiến trúc chuẩn hóa và linh hoạt:** Hệ thống vận hành theo nguyên tắc nguồn chân lý duy nhất (SSOT) và bất khả tri cấu trúc mạng, cho phép chuyển đổi giữa các mô hình mạng khác nhau (từ mạng doanh nghiệp đa WAN sang Data Center Leaf–Spine) chỉ qua tệp cấu hình metadata mà không cần chỉnh sửa mã nguồn.
* **Hệ thống giám sát chính xác, độ trễ thấp:** Cơ chế kết hợp giám sát thụ động qua OpenFlow và thăm dò chủ động đạt độ sai lệch rất nhỏ so với công cụ chuẩn (`iPerf3`, `ping`), phát hiện nhanh cả nghẽn cục bộ lẫn sự cố đứt liên kết vật lý, bảo đảm dữ liệu đầu vào tin cậy cho AI và trực quan hóa thời gian thực trên Web NOC.
* **Dự báo lưu lượng ngắn hạn và điều phối chủ động hiệu quả:** Mô hình GRU sau khi tiền huấn luyện trên dữ liệu thực tế CESNET và tinh chỉnh trên môi trường Mininet đã hỗ trợ cảnh báo sớm nguy cơ quá tải (`T + 2s`). Khi kết hợp hàm chi phí đa mục tiêu, cơ chế chống dao động *Hysteresis* và *Dynamic Bandwidth Scaling*, hệ thống giải quyết hiệu quả tình trạng nghẽn cục bộ lẫn bùng phát lưu lượng, nâng cao thông lượng hữu ích (*Goodput*), giảm mạnh độ trễ đuôi, tỷ lệ mất gói và thời gian nghẽn, đồng thời tiết kiệm tài nguyên so với cấp phát băng thông tĩnh.

---

### 2. Đánh giá ưu điểm và nhược điểm

Từ quá trình thiết kế và kiểm chứng thực nghiệm ở Chương 3, có thể đánh giá cụ thể các ưu điểm và hạn chế của cả phương pháp đề xuất lẫn cách thức thực hiện đánh giá như sau:

#### 2.1. Ưu điểm và nhược điểm của phương pháp đề xuất

**Ưu điểm:**
* **Điều phối chủ động và đa mục tiêu:** Việc đưa dự báo lưu lượng từ GRU vào hàm chi phí kết hợp đồng thời mức sử dụng băng thông, độ trễ và tỷ lệ mất gói giúp khắc phục điểm mù trạng thái tải của định tuyến tĩnh (*Dijkstra*) cũng như tính phản ứng chậm, đơn tiêu chí của *Least-Loaded*.
* **Ổn định định tuyến và bảo toàn phiên truyền thông:** Ngưỡng trễ kép *Hysteresis* (85%–60%), cơ chế hòa điểm tất định và cài đặt luật `FlowMod` đối xứng hai chiều giúp triệt tiêu hiện tượng *Route-Flapping* và bảo đảm kết nối TCP thông suốt; đồng thời *SDN ARP Proxy* ngăn chặn *Broadcast Storm* trên các topo có vòng lặp.
* **Tối ưu chi phí tài nguyên nhờ phối hợp Reroute – Dynamic Scaling:** Hệ thống ưu tiên tận dụng tuyến thay thế còn rảnh với chi phí mở rộng bằng 0, chỉ nâng cấp băng thông khi toàn mạng chạm ngưỡng quá tải và thu hồi có kiểm soát theo thời gian giữ `T_hold`, tránh lãng phí tài nguyên như cấp phát tĩnh.

**Nhược điểm:**
* **Hạn chế của mô hình AI đơn biến và tham số tĩnh:** Mô hình GRU hiện chỉ dựa trên chuỗi lịch sử thông lượng đơn biến nên vẫn có độ trễ nhất định trước các pha tăng tải bước nhảy dựng đứng (*step-burst*); bên cạnh đó, các trọng số hàm chi phí (`α, β, γ`) và ngưỡng *Hysteresis* vẫn được thiết lập tĩnh.
* **Dồn ứ độ trễ khi bẻ nguyên luồng nặng và chưa phân lớp QoS:** Trong các kịch bản không co giãn băng thông, việc đẩy nguyên luồng *Elephant Flow* sang tuyến phụ dung lượng nhỏ khiến hàng đợi tại tuyến phụ bị dồn ứ, làm độ trễ đuôi (`P95/P99`) tăng cao. Hệ thống cũng chưa tách riêng chính sách ưu tiên cho các luồng nhạy cảm độ trễ (*Mice Flow*, VoIP, ERP) so với lưu lượng truyền tải nền.
* **Giới hạn mở rộng Control Plane và điều kiện triển khai thực tế:** Việc duy trì một Ryu Controller duy nhất thăm dò định kỳ 0,5s dễ gặp áp lực xử lý khi số lượng switch và flow tăng lớn (thực nghiệm từng ghi nhận một số chu kỳ polling kéo dài sau thời điểm chuyển mạch). Ngoài ra, cơ chế *Dynamic Scaling* hiện điều khiển qua Linux `tc` trong mô phỏng, còn ngoài thực tế đòi hỏi hạ tầng truyền dẫn hỗ trợ (như SD-WAN hoặc Network Slicing).

#### 2.2. Ưu điểm và nhược điểm của cách đánh giá

**Ưu điểm:**
* **Kiểm chứng khép kín theo từng tầng:** Phương pháp đánh giá không tách rời từng phần mà đối chiếu xuyên suốt từ độ trung thực của Telemetry (so với `iPerf3`/`ping` và tiêm sự cố đứt cáp), chất lượng dự báo AI (trên dữ liệu thực và dữ liệu giả lập) đến hiệu năng đầu cuối qua 5 chế độ vận hành đối chứng (*Case 0 → Case 4*).
* **Tính khoa học và tái lập cao:** Các kịch bản chuẩn hóa bằng YAML với `random_seed` cố định, quy trình dọn dẹp vòng đời sạch và bộ chỉ số đánh giá đa chiều (*Goodput, Latency P95/P99, Packet Loss, Congestion Duration, Recovery Time, Reroute Count*, tỷ lệ tiết kiệm dung lượng) bảo đảm sự công bằng và khách quan khi so sánh các thuật toán.

**Nhược điểm:**
* **Giới hạn của môi trường giả lập đơn máy:** Toàn bộ thực nghiệm chạy trên một máy ảo Linux đơn lẻ, nên hiệu năng ở mức tải cao và độ ổn định chu kỳ polling phần nào chịu tác động từ việc chia sẻ CPU/nhân hệ điều hành, đồng thời chưa phản ánh nhiễu đường truyền vật lý hay giới hạn TCAM của switch phần cứng.
* **Tính đa dạng của tải thử nghiệm và phạm vi kiểm thử topo phụ:** Lưu lượng kiểm thử chủ yếu được sinh bằng `iPerf3` theo kịch bản định sẵn, chưa mô phỏng đầy đủ độ ngẫu nhiên phức tạp của lưu lượng doanh nghiệp thực với nhiều kết nối ngắn đan xen đa giao thức; đồng thời topo Leaf–Spine mới dừng ở bước kiểm chứng khả năng thích nghi cấu trúc, chưa chạy bộ benchmark đối chứng 5 chế độ đầy đủ.

---

### 3. Hướng phát triển trong tương lai

Xuất phát trực tiếp từ những hạn chế của phương pháp và phạm vi đánh giá đã chỉ ra ở mục 2, đề tài đề xuất 4 hướng phát triển tiếp theo:

1. **Nâng cấp mô hình AI đa biến và Học tăng cường sâu (DRL):** Mở rộng sang dự báo đa biến hoặc đồ thị không gian – thời gian (*Spatio-Temporal GNN, Transformer*) kết hợp thông lượng, hàng đợi và tỷ lệ mất gói để bắt đỉnh tải tốt hơn; đồng thời áp dụng *DRL / Online Learning* nhằm tự động tối ưu trọng số hàm chi phí và ngưỡng *Hysteresis* theo trạng thái mạng.
2. **Chia tải đa đường (Multipath Flow Splitting) và định tuyến nhận biết QoS:** Nâng cấp từ bẻ từng luồng đơn lẻ sang chia tải có trọng số trên nhiều tuyến ứng viên (*Weighted Multipath / ECMP*) để tránh dồn ứ độ trễ trên các tuyến phụ nhỏ, kết hợp phân lớp QoS ưu tiên tuyến trễ thấp cho *Mice Flow* và ứng dụng thời gian thực.
3. **Phân tán Control Plane và tối ưu thu thập Telemetry:** Chuyển sang kiến trúc cụm Controller phân tán (như ONOS cluster hoặc đa instance Ryu) để tăng khả năng chịu tải và độ sẵn sàng, kết hợp các giao thức giám sát nhẹ hơn ở tầng dữ liệu (*sFlow, NetFlow, INT*) nhằm giảm áp lực cho chu kỳ polling ngắn.
4. **Thử nghiệm trên hạ tầng tiệm cận thực tế và tích hợp lớp An ninh mạng:** Triển khai đánh giá trên testbed container phân tán hoặc switch phần cứng thực với các mẫu lưu lượng đa giao thức và nhiều dạng topo khác nhau; kết nối cơ chế co giãn băng thông với API SD-WAN/Cloud thực tế; đồng thời bổ sung mô-đun phát hiện bất thường (như DDoS) để tránh bẻ tuyến hoặc mở rộng băng thông nhầm cho lưu lượng tấn công.

---

## PHẦN B. GIẢI THÍCH CHI TIẾT CÁC VẤN ĐỀ & GIẢI PHÁP PHÁT TRIỂN (DỄ HIỂU ĐỂ BẢO VỆ)

### 1. Hiểu đúng các "Nhược điểm" đang gặp trong hệ thống hiện tại

1. **"AI đơn biến" và "step-burst" nghĩa là gì?**
   * *Đơn biến (Univariate):* Hiện tại mô hình GRU chỉ nhìn **đúng 1 chuỗi số** là lịch sử băng thông (Mbps) của 1 liên kết trong 10 giây vừa qua (20 điểm đo, mỗi điểm 0,5s) để đoán 2 giây tới.
   * *Step-burst (tăng tải bậc thang dựng đứng):* Khi `iPerf3` ở t = 95s bật 1 phát từ 20 Mbps lên thẳng 115 Mbps ngay lập tức, trước đó đường dữ liệu đang đi ngang êm đềm nên mô hình không có dấu hiệu báo trước nào để đoán được cú nhảy thẳng đứng đó — chỉ khi lưu lượng bắt đầu nhích lên ở chu kỳ kế tiếp thì GRU mới bắt kịp xu hướng.
   * *Tham số tĩnh (`α, β, γ` và `Hysteresis 85%–60%`):* Hiện các trọng số ưu tiên (băng thông – độ trễ – mất gói) và ngưỡng bẻ tuyến đang gắn cố định trong config, chưa tự thay đổi theo tình hình mạng.

2. **Tại sao "bẻ nguyên 1 luồng nặng" làm P95/P99 tăng vọt khi không Scale?**
   * Ở `Case 1–3` (không nâng cấp băng thông), khi tuyến chính **WAN2 (50 Mbps)** sắp quá tải, hệ thống tìm ra luồng nặng nhất (*Elephant Flow*, ví dụ 60–100 Mbps) và chuyển **nguyên cả luồng đó** sang **WAN1 (20 Mbps)** hoặc **WAN3 (10 Mbps)**.
   * Vì không chia nhỏ luồng, toàn bộ 60–100 Mbps đổ dồn vào tuyến phụ chỉ rộng 10–20 Mbps $\rightarrow$ hàng đợi 100 gói bị nghẽn cứng, khiến 5%–1% gói tin chậm nhất (`Latency P95/P99`) tăng vọt lên tới hàng chục nghìn ms (44.950–107.731 ms).

3. **Tại sao nói Control Plane đơn điểm và Polling 0,5s bị áp lực?**
   * Hiện toàn bộ 17 switch đều do **1 tiến trình Ryu Controller duy nhất** quản lý. Cứ 0,5 giây Ryu lại hỏi thống kê Port/Flow từ tất cả switch. Khi mạng lớn hơn hoặc ngay lúc bận cài nhiều luật `FlowMod` đổi tuyến, CPU/hàng đợi xử lý của Ryu bị dồn việc $\rightarrow$ trong thực nghiệm `monitor_sc4`, có chu kỳ polling bị trễ thành `1,24–2,54s` thay vì `0,5s`.

4. **Hạn chế của `tc` và môi trường Mininet đơn máy là gì?**
   * Trong Mininet, tăng băng thông từ 50 Mbps lên 150 Mbps chỉ là chạy lệnh Linux `tc` (nới trần phần mềm). Ngoài đời thật, muốn đường WAN tự nở từ 50 Mbps lên 150 Mbps phải thuê/kết nối qua hạ tầng **SD-WAN**, kênh thuê riêng đàn hồi (*Elastic Link*) hoặc **Network Slicing**.
   * Ngoài ra, cả 4 tầng (Mininet, Ryu, FastAPI/AI, Web) chạy chung trên **1 máy ảo 4 vCPU / 8 GB RAM**, nên khi bơm tải >145 Mbps, CPU bị chia sẻ dẫn đến sai số độ trễ hệ thống chứ không thuần túy là độ trễ mạng.

---

### 2. Giải thích 4 giải pháp phát triển trong tương lai (Làm gì? Giải quyết cái gì?)

#### Giải pháp 1: AI đa biến / Spatio-Temporal GNN + DRL / Online Learning
* **Khắc phục nhược điểm nào?** AI đơn biến đoán chậm khi tăng tải đột ngột & tham số `α, β, γ` tĩnh.
* **Cách hoạt động dễ hiểu:**
  * **Dự báo đa biến & Spatio-Temporal GNN (Mạng nơ-ron đồ thị không gian – thời gian):** Thay vì chỉ nhìn mỗi tốc độ Mbps của riêng link `WAN2`, AI sẽ nhìn **nhiều thông số cùng lúc** (băng thông + độ dài hàng đợi + mất gói) và nhìn cả **các switch lân cận**. Ví dụ: lưu lượng từ các máy trạm Chi nhánh A vừa tăng ở switch `s11` $\rightarrow$ vài trăm ms sau mới dồn tới `s12–s16`. Nhìn được "hàng xóm" thì AI đoán trước nghẽn ở WAN2 chính xác hơn.
  * **DRL (Deep Reinforcement Learning - Học tăng cường sâu) & Online Learning:** Thay vì con người gán cứng `α, β, γ` hay ngưỡng `85%`, agent AI sẽ tự thử nghiệm điều chỉnh và nhận "điểm thưởng/phạt" (thưởng khi Goodput cao, trễ thấp; phạt khi bị nghẽn hoặc đảo tuyến nhiều), từ đó tự tối ưu tham số theo thời gian thực.

#### Giải pháp 2: Chia tải đa đường (Weighted Multipath / ECMP) + Định tuyến nhận biết QoS
* **Khắc phục nhược điểm nào?** Bẻ nguyên 1 luồng to làm vỡ tuyến phụ nhỏ (WAN1/WAN3) và chưa ưu tiên luồng nhạy độ trễ.
* **Cách hoạt động dễ hiểu:**
  * **Weighted Multipath / ECMP (Equal-Cost Multi-Path có trọng số):** Thay vì đẩy 100% tải sang 1 tuyến duy nhất, hệ thống chia nhiều luồng (hoặc băm gói theo nhóm luồng) chạy song song trên cả WAN2 (50M), WAN1 (20M), WAN3 (10M) theo tỷ lệ sức chứa (ví dụ 62,5% – 25% – 12,5%). Lúc đó tổng băng thông tận dụng được lên tới `50 + 20 + 10 = 80 Mbps` thay vì bị kẹt ở 1 tuyến.
  * **QoS-Aware Routing (Định tuyến theo chất lượng dịch vụ):** Phân loại ứng dụng theo cổng/giao thức: các luồng nhỏ nhưng cần phản hồi tức thì (*Mice Flow* như VoIP, họp video, ERP) luôn được ưu tiên đi đường có độ trễ thấp nhất (10 ms), còn luồng truyền tệp nền (*Bulk/Backup*) có thể đẩy sang đường trễ cao hơn (20–30 ms).

#### Giải pháp 3: Phân tán Control Plane (Controller Clustering) + Telemetry nhẹ (sFlow / NetFlow / INT)
* **Khắc phục nhược điểm nào?** Ryu đơn điểm quá tải & polling 0,5s tốn tài nguyên khi mở rộng mạng lớn.
* **Cách hoạt động dễ hiểu:**
  * **Controller Clustering (như ONOS Cluster hoặc nhiều instance Ryu):** Thay vì 1 bộ não gánh hết 100 switch, chia ra 3 bộ não đồng bộ dữ liệu với nhau, mỗi bộ quản lý một cụm switch. Nếu 1 Controller lỗi, các Controller còn lại tự động tiếp quản (*High Availability*).
  * **sFlow / NetFlow / INT (In-band Network Telemetry):** Thay vì Controller cứ 0,5s phải gửi lệnh đi "hỏi thăm" từng switch (*pull/polling*), switch sẽ tự gửi mẫu thống kê nhẹ (*sFlow/NetFlow*) hoặc **ghi trực tiếp thông số hàng đợi/độ trễ vào header của gói tin đi qua** (*INT* trên P4/OVS). Nhờ vậy đo được độ trễ chính xác tới từng micro-giây mà không làm nghẽn Controller.

#### Giải pháp 4: Testbed tiệm cận thực tế + API SD-WAN/Cloud + Phát hiện bất thường (DDoS)
* **Khắc phục nhược điểm nào?** Môi trường giả lập 1 máy ảo, `tc` chưa đại diện mạng thật, và rủi ro mở rộng băng thông nhầm cho lưu lượng tấn công.
* **Cách hoạt động dễ hiểu:**
  * **Testbed phân tán / Switch thật & API SD-WAN:** Tách Mininet/switch và Controller/AI chạy trên các máy vật lý hoặc container khác nhau (như Kubernetes/Containerlab) để đo hiệu năng chuẩn xác không bị nghẽn CPU chung; thay lệnh `tc` giả lập bằng gọi API thật của thiết bị SD-WAN hoặc nhà cung cấp Cloud để nâng cấp băng thông kênh truyền.
  * **Phát hiện bất thường (DDoS) trước khi điều phối:** Đây là ý rất thực tế: nếu tin tặc tấn công DDoS bơm 150 Mbps lưu lượng rác vào mạng mà AI không phân biệt được đâu là tải thật đâu là tấn công, hệ thống sẽ tự động `SCALE_UP` (tốn tiền mở rộng băng thông cho... hacker). Do đó cần tích hợp mô-đun phát hiện lưu lượng bất thường để **chặn/lọc tấn công trước**, chỉ bẻ tuyến hoặc nâng băng thông cho lưu lượng hợp lệ.
