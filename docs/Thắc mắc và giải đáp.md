# TỔNG HỢP GIẢI ĐÁP KIẾN TRÚC MẠNG, THU THẬP DATASET & AI DỰ BÁO NGHẼN (PBL4 SDN-AI)

Tài liệu này tổng hợp nguyên văn chuỗi câu hỏi và giải đáp chi tiết về bản chất luồng dữ liệu, cách thức ghi log trong file CSV, kiến trúc băng thông Topology `topo_v1`, và cơ chế phối hợp giữa AI với SDN Ryu Controller.

---

## CÂU HỎI 1:
> **Nếu trong cùng 1 file CSV mà có dữ liệu của nhiều đường link khác nhau như vậy (dù cùng đi qua WAN chính nhé) thì sự biến động dữ liệu trong file đó đâu đồng nhất đâu nhỉ? Giả dụ ở $t=1.1s$ là dữ liệu của `h_a1` gửi tới Web Server 1, xong $t=1.2s$ là dữ liệu của `h_b1` đến chỗ khác (là 2 đường qua WAN chính mà khác nhau rồi). Hoặc cùng 1 timestamp mà lại có dữ liệu của 2 đường khác nhau luôn thì có phải AI học sẽ bị confused không?**

### TRẢ LỜI:

Lập luận của bạn chuẩn xác 100% về mặt lý thuyết dữ liệu: Nếu gom lẫn lộn số liệu của luồng này với luồng khác vào cùng một chuỗi thời gian, mô hình Time-Series (như GRU/LSTM) chắc chắn sẽ bị "loạn não" (Confused) vì chuỗi số bị nhảy giật cục vô lý.

**TUY NHIÊN, trong hệ thống thực tế của bạn, ĐIỀU ĐÓ HOÀN TOÀN KHÔNG XẢY RA!**

Dưới đây là lý do tại sao dữ liệu trong file CSV của bạn luôn đồng nhất, liên tục và không hề bị trộn lẫn:

#### 1. Bạn đang đo "LƯU LƯỢNG TỔNG HỢP TRÊN LIÊN KẾT", không phải đo "Từng luồng riêng lẻ"
Hãy xem lại bức tranh thực tế tại cái cổng WAN chính (`s16`):
* Giả sử `h_a1` gửi 10 Mbps đến Web Server 1.
* Cùng lúc đó, `h_b1` gửi 8 Mbps đến ERP Server.
* Cả 2 luồng này đều chui qua đường cáp WAN chính 50 Mbps.

👉 **Cái cổng Switch `s16` nó nhìn thấy cái gì?**  
Nó không hề ghi 2 dòng! Bộ đếm phần cứng của cổng switch chỉ nhìn thấy:
$$\text{Tổng lưu lượng đang chảy qua sợi dây} = 10 + 8 = \mathbf{18 \text{ Mbps}}$$

Tại mỗi giây ($t=1s, t=2s, t=3s...$), Collector chỉ ghi đúng **1 DÒNG DUY NHẤT** là Tổng lưu lượng đang dồn ứ trên sợi cáp đó:
* $t = 1s$: Cáp đang gánh $18.0 \text{ Mbps}$
* $t = 2s$: Cáp đang gánh $18.5 \text{ Mbps}$
* $t = 3s$: Có thêm người vào họp video, cáp gánh vọt lên $35.0 \text{ Mbps}$

👉 **Đây là một dòng chảy vật lý liên tục (Continuous Aggregate Flow)!** Mô hình AI học sự tăng giảm của Tổng tải trên sợi cáp, hoàn toàn không bị nhảy luồng hay lẫn lộn.

#### 2. File CSV thực tế của bạn chứng minh điều này:
Hãy nhìn vào chính file `data/raw/dataset_scenario_1.csv` bạn vừa thu thập:
```csv
second,throughput_mbps,latency_ms
7,     17.26,          13.3
8,     18.37,          13.3
9,     17.16,          13.3
10,    18.49,          14.1
11,    17.82,          14.1
...
```
* **Mỗi giây chỉ có đúng 1 dòng**: Không hề có chuyện $t=1.1s$ là của máy A, $t=1.2s$ là của máy B.
* **Số liệu biến thiên cực kỳ mượt mà**: Từ $17.26 \rightarrow 18.37 \rightarrow 17.16 \rightarrow 18.49 \text{ Mbps}$. Đây là tải nền tổng hợp của cả mạng doanh nghiệp (Web + ERP) gộp lại.

#### 3. Tại sao AI cần học cái "Lưu lượng tổng hợp" này?
Bởi vì cái làm cho dây cáp bị nghẽn **KHÔNG PHẢI là một máy đơn lẻ, mà là TỔNG TẤT CẢ CÁC MÁY CỘNG LẠI!**
* Sợi cáp WAN2 chịu được tối đa 50 Mbps.
* Nó không quan tâm $50 \text{ Mbps}$ đó là do 1 máy `h_a1` tải, hay do 100 nhân viên mỗi người góp 0.5 Mbps.
* Cứ hễ Tổng lưu lượng trên dây cáp chạm tới 40–50 Mbps là hàng đợi phình to $\rightarrow$ nghẽn mạng!

👉 Do đó, việc AI học chuỗi **Tổng tải trên liên kết cổ chai (Link Aggregate Throughput)** là chính xác 100% cả về mặt mạng viễn thông lẫn bài toán AI Dự báo chuỗi thời gian! AI sẽ không bao giờ bị confused!

---

## CÂU HỎI 2:
> **Vậy trên topo vẽ là Edge Switch của Site A đến WAN 2 là 50Mb, rồi Site B cũng vậy, vậy 2 dây đó là 1 à hay tổng là 100Mb chứ?**

### TRẢ LỜI:

Đây là một câu hỏi cực kỳ then chốt về kiến trúc mạng và mô hình mô phỏng của bạn!  
Hãy nhìn trực tiếp vào sơ đồ kết nối trong code `network/topo_v1.py`:

#### 1. Hai sợi dây đó là HAI SỢI DÂY VẬT LÝ RIÊNG BIỆT!
* **Sợi 1:** Nối từ Chi nhánh A (`s12`) vào Switch WAN2 (`s16`). Băng thông tối đa: **50 Mbps**.
* **Sợi 2:** Nối từ Chi nhánh B (`s14`) vào Switch WAN2 (`s16`). Băng thông tối đa: **50 Mbps**.
* **Sợi 3 (Đoạn ra Core):** Nối từ Switch WAN2 (`s16`) về Core Switch (`s7`/`s8`). Băng thông tối đa: **50 Mbps**.

👉 Cấu trúc của nó giống hệt như một **CÁI PHỄU (Hub-and-Spoke)**:
```
Chi nhánh A (s12) ──[ 50 Mbps ]──┐
                                 ▼
                             Switch WAN 2 (s16) ──[ 50 Mbps ]──► Core Switch (s7) ──► Data Center
                                 ▲
Chi nhánh B (s14) ──[ 50 Mbps ]──┘
```

#### 2. Vậy tổng có phải là 100 Mbps không? Và NGHẼN Ở ĐÂU?
* **Ở đầu vào:** Nếu tính riêng rẽ:
  * Chi nhánh A có thể xả tối đa 50 Mbps.
  * Chi nhánh B cũng có thể xả tối đa 50 Mbps.
  * Tổng năng lực đẩy từ 2 chi nhánh vào Switch WAN2 có thể lên đến 100 Mbps.
* **NHƯNG Ở ĐẦU RA (ĐOẠN TRỤC WAN2 $\rightarrow$ CORE):**
  * Sợi dây nối từ Switch WAN2 (`s16`) về mạng Core (`s7`) **CHỈ CÓ BĂNG THÔNG 50 Mbps**!
  * Đây chính là **ĐIỂM NGHẼN CỔ CHAI TOÀN DOANH NGHIỆP (Trunk Bottleneck)**!

👉 **Chuyện gì xảy ra vào giờ cao điểm?**
* Chi nhánh A đẩy 30 Mbps.
* Chi nhánh B đẩy 30 Mbps.
* Tổng đổ dồn về Switch WAN2 là $30 + 30 = \mathbf{60 \text{ Mbps}}$.
* Nhưng cổng ra của WAN2 chỉ chịu được $50 \text{ Mbps}$ $\rightarrow$ $10 \text{ Mbps}$ dư thừa bị ứ đọng lại trong hàng đợi của Switch WAN2, làm trễ vọt lên và bắt đầu rớt gói!

#### 3. Điều này có ý nghĩa gì với Dataset và AI?
Chính vì hiểu rõ kiến trúc này, nên trong code đo đạc `tools/collect_dataset.py`:
* Collector **KHÔNG** đo riêng lẻ từng dây nhánh, mà **ĐO TỔNG TẢI NGAY TẠI CỔ CHAI SWITCH WAN2 (`s16`)**!
* Số liệu `throughput_mbps` trong CSV chính là **Tổng lượng dữ liệu từ cả Chi nhánh A và Chi nhánh B đang dồn qua đường ống 50 Mbps này**.
* Khi AI nhìn vào chuỗi số tổng hợp đó:
  * Nếu thấy: Chi nhánh A ($15M$) + Chi nhánh B ($15M$) = $30M \rightarrow$ AI báo an toàn.
  * Nếu thấy: Cả 2 chi nhánh cùng tăng tải vọt lên chạm $45M \rightarrow$ **AI rung chuông cảnh báo nghẽn ngay lập tức!**
* Khi nhận cảnh báo từ AI: Controller sẽ điều phối **bẻ bớt 1 trong 2 chi nhánh (ví dụ bẻ Chi nhánh B) sang đi đường WAN1 (20M)** để giải tỏa áp lực cho WAN2!

👉 Đây chính là bài toán thực tế kinh điển của kỹ thuật mạng (Traffic Engineering): Nhiều chi nhánh cùng chia sẻ chung một tài nguyên đường truyền trục chính!

---

## CÂU HỎI 3:
> **Vậy nghẽn chỉ xảy ra khi đi ra à? Với có Core `s8` cũng 50Mbps mà sao lại nghẽn?**

### TRẢ LỜI:

Hai câu hỏi của bạn cực kỳ sắc sảo và chạm đúng vào bản chất của bài toán Định tuyến Mạng & Kỹ nghệ Lưu lượng (Traffic Engineering).  
Dưới đây là lời giải thích cặn kẽ, rõ ràng cho từng câu hỏi:

### Câu hỏi 3.1: Có Switch Core `s8` nữa (cũng 50M), vậy tổng là 100M chứ, sao lại vẫn bị nghẽn?

Đúng là về mặt vật lý, từ WAN 2 (`s16`) có 2 sợi dây độc lập:
* Nhánh 1: `s16` $\rightarrow$ `s7` (Core 1): băng thông 50 Mbps
* Nhánh 2: `s16` $\rightarrow$ `s8` (Core 2): băng thông 50 Mbps

👉 **Vậy tại sao vẫn bị nghẽn?**  
Lý do là vì: **ĐỊNH TUYẾN MẠNG (ROUTING) KHÔNG TỰ ĐỘNG CHẺ ĐÔI GÓI TIN!**

1. **Ở chế độ mặc định (Baseline / OSPF / Dijkstra cơ bản):**
   * Thuật toán tìm đường ngắn nhất luôn chọn **MỘT đường cố định duy nhất** cho một cặp nguồn - đích (ví dụ thuật toán chọn đi qua Core 1 - `s7`).
   * Tất cả các luồng dữ liệu từ Chi nhánh A và B đến Server đều được cài flow rule đi qua nhánh:
     $$\text{Chi nhánh} \rightarrow s16 \rightarrow \mathbf{s7 \text{ (Core 1)}} \rightarrow \text{Data Center}$$
   * Lúc này, 100% lưu lượng (ví dụ 60 Mbps) bị dồn hết vào sợi dây `s16 -> s7` (vốn chỉ chịu được 50 Mbps) $\rightarrow$ **XẢY RA NGHẼN NẶNG!**
   * Trong khi đó, sợi dây nối sang Core 2 (`s8`) **HOÀN TOÀN TRỐNG (0 Mbps - Bị lãng phí tài nguyên)**!

👉 **Đây chính là "Nỗi đau số 1" của mạng truyền thống được nêu trong đề tài của bạn:**
> *"Định tuyến truyền thống luôn chọn một đường duy nhất, gây quá tải cục bộ trên một nhánh trong khi các nhánh dự phòng khác lại nhàn rỗi."*

👉 **Và đây cũng chính là lý do đề tài của bạn ra đời:**
* SDN Controller theo dõi thấy nhánh `s16 -> s7` sắp nghẽn.
* Controller sẽ **chủ động bẻ một nửa lưu lượng sang đi qua Core 2 (`s8`)**! Lúc này tải mới được san sẻ đều ra cả 2 nhánh ($30M$ qua Core 1, $30M$ qua Core 2), giải phóng hoàn toàn điểm nghẽn!

---

### Câu hỏi 3.2: Vậy nghẽn chỉ xảy ra khi đi ra (chiều ra) à?

**KHÔNG PHẢI chỉ xảy ra khi đi ra! Nghẽn xảy ra ở BẤT KỲ ĐOẠN NÀO có tổng lưu lượng vượt quá dung lượng sợi cáp tại đoạn đó!**

Có 2 kịch bản nghẽn hoàn toàn khác nhau:

#### Kịch bản A: Nghẽn ở đoạn nhánh Chi nhánh (Bottleneck tại ngõ vào):
* Giả sử riêng Chi nhánh A có 3 máy tính cùng lúc xả tải cực lớn:
  * Máy 1 tải 25 Mbps
  * Máy 2 tải 20 Mbps
  * Máy 3 tải 15 Mbps
* Tổng Chi nhánh A muốn đẩy ra WAN 2 là: $25 + 20 + 15 = \mathbf{60 \text{ Mbps}}$.
* Nhưng sợi dây từ `s12` (Edge A) cắm vào `s16` (WAN2) **chỉ có 50 Mbps**!
* 👉 **Lúc này mạng bị nghẽn ngay tại sợi dây `s12 -> s16`**, chưa kịp tới Switch `s16` hay Core gì cả! Chi nhánh B không làm gì cũng có thể bị ảnh hưởng nếu không được phân luồng.

#### Kịch bản B: Nghẽn ở đoạn gom trục chính (Aggregation Bottleneck tại ngõ ra WAN):
* Chi nhánh A chỉ gửi 30 Mbps (dây `s12 -> s16` 50 Mbps vẫn còn dư 20M, hoàn toàn thông thoáng).
* Chi nhánh B chỉ gửi 30 Mbps (dây `s14 -> s16` 50 Mbps vẫn còn dư 20M, hoàn toàn thông thoáng).
* Hai nhánh ngõ vào **không hề nghẽn chút nào!**
* Nhưng khi cả 2 cùng chui vào Switch `s16` và cùng chọn đi qua cổng ra `s16 -> s7` (50M):
  * Tổng đổ dồn vào 1 cổng ra là: $30 + 30 = \mathbf{60 \text{ Mbps}} > 50 \text{ Mbps}$.
* 👉 **Lúc này nghẽn xảy ra tại cổng xuất (Egress Port) của Switch `s16`!**

---

### 💡 TÓM LẠI CHO ĐỒ ÁN:
1. Có 2 Core `s7` và `s8`, nhưng nếu không có thuật toán điều phối thông minh của bạn, lưu lượng sẽ bị dồn mù quáng vào 1 bên gây nghẽn.
2. Nghẽn có thể xảy ra ở **đầu vào** (từng chi nhánh xả quá trần 50M) hoặc ở **đầu gom** (nhiều chi nhánh gộp lại vượt quá 50M của cổng xuất).
3. Hệ thống SDN Controller của bạn sinh ra chính là để **giám sát từng cổng switch**, phát hiện chính xác nghẽn ở mắt xích nào để bẻ lái luồng dữ liệu sang đường còn rảnh rỗi (như Core 2 `s8` hoặc WAN1 `s15`)!

---

## CÂU HỎI 4:
> **Bandwidth trên WAN tại 1 thời điểm là tổng các throughput đi vào thôi đúng không? Không cộng dồn các throughput đã đi ra?**

### TRẢ LỜI:

**ĐÁP: CHÍNH XÁC! KHÔNG BAO GIỜ CỘNG DỒN CÁC GÓI ĐÃ ĐI QUA!**

* **Khái niệm Throughput (Băng thông tức thời):** Là **tốc độ dòng chảy (Rate / Flow Speed)** tại một thời điểm, có đơn vị là **Megabit trên mỗi giây (Mbps)**.
  * Hãy hình dung giống như **đồng hồ đo tốc độ xe máy (km/h)** hoặc **lưu lượng nước chảy qua ống (lít/giây)**.
  * Khi xe máy chạy $40 \text{ km/h}$, thì vận tốc lúc đó là $40$. Không ai cộng dồn $40 \text{ km/h}$ của phút trước vào phút này để thành $80 \text{ km/h}$ cả!
* **Trong mạng OpenFlow:**
  * Tại giây $t=1$: Có 18 Mb dữ liệu chạy qua cổng trong 1 giây đó $\rightarrow$ Throughput = **18.0 Mbps**.
  * Tại giây $t=2$: Các gói tin của giây thứ nhất **đã bay sang Core Switch và về Data Center xong xuôi rồi**! Trong giây thứ hai chỉ có 18.5 Mb dữ liệu mới đi vào $\rightarrow$ Throughput = **18.5 Mbps**.
  * Chứ không phải lấy $18.0 + 18.5 = 36.5 \text{ Mbps}$!
* 👉 **Tóm lại:** Throughput ghi trong Dataset là lưu lượng thực tế đang chiếm dụng đường ống tại đúng 1 giây đó, các gói tin đã đi ra khỏi cổng thì đã hoàn thành nhiệm vụ và biến mất khỏi bộ nhớ đệm của switch.

---

## CÂU HỎI 5:
> **Ví dụ nghẽn đầu ra tại WAN2 có nghĩa là bandwidth đi ra đang lớn hơn 50Mbps (đường tới Core 1), thì từng thuật toán điều phối (Dijkstra, Least-Loaded, với hàm Cost-based) sẽ giải quyết thế nào? Ví dụ bẻ hết qua Core 2 thì cũng không đủ bandwidth để truyền vậy thì điều phối sao? Có cắt gói tin không?**

### TRẢ LỜI:

Giả sử tổng tải dồn vào WAN2 (`s16`) lúc này là **$70 \text{ Mbps}$** (vượt trần $50 \text{ Mbps}$ của đường `s16 -> s7 Core 1`). 

Dưới đây là cách hành xử của từng thuật toán:

#### 1. Thuật toán Dijkstra tĩnh (Baseline 0 - OSPF truyền thống):
* **Hành vi:** "Mù quáng". Nó chỉ tính đường đi dựa trên số bước nhảy (hop count) cố định ban đầu.
* **Xử lý:** Mặc kệ mạng nghẽn, nó vẫn ép toàn bộ $70 \text{ Mbps}$ đi tiếp vào đường `s16 -> s7 (Core 1)`.
* **Hậu quả:** 
  * Đường `s16 -> s7` bị tràn hàng đợi (Buffer Overflow).
  * **CÓ CẮT / RỚT GÓI TIN!** Cơ chế Tail-Drop của Linux/Switch sẽ vứt bỏ thẳng tay $20 \text{ Mbps}$ dữ liệu dư thừa (Packet Loss lên tới $\sim 28\%$). Mạng bị chập chờn, rớt kết nối.

#### 2. Thuật toán Cân bằng tải cơ bản (Least-Loaded / Baseline 1):
* **Hành vi:** Thấy nhánh `s16 -> s7` (Core 1) bị đầy ($70M > 50M$), nó nhìn sang nhánh `s16 -> s8` (Core 2) thấy đang trống.
* **Xử lý ngây thơ:** Nó bẻ toàn bộ lưu lượng ($70 \text{ Mbps}$) sang Core 2 (`s8`).
* **Hậu quả:** 
  * Đúng như bạn dự đoán: Đường sang Core 2 cũng chỉ có 50 Mbps!
  * Hành động "bẻ hết" này chỉ chuyển điểm nghẽn từ Core 1 sang Core 2! Core 2 lại bị quá tải $70M > 50M$ và **lại rớt gói tin tiếp**! 
  * Hiện tượng này trong mạng gọi là **Dao động định tuyến (Routing Oscillation / Ping-pong effect)**.

#### 3. Thuật toán Điều phối theo Hàm Chi Phí Thông Minh (Cost-based Traffic Orchestration):
Đây chính là "vũ khí cốt lõi" ăn điểm trong đồ án PBL4 của bạn! Thuật toán giải quyết bài toán này theo 3 nguyên lý chuẩn công nghiệp:

##### Bước A: KHÔNG bẻ hết, mà chỉ BẺ ĐÚNG 1 LUỒNG LỚN (Elephant Flow Granularity)
* Controller dùng Flow Stats để "chỉ mặt điểm tên": $70 \text{ Mbps}$ này gồm những ai?
  * Luồng Web nhẹ: $10 \text{ Mbps}$
  * Luồng ERP: $15 \text{ Mbps}$
  * Luồng Backup nặng: $45 \text{ Mbps}$ (Đây là "con voi" gây nghẽn!).
* Controller **giữ nguyên luồng Web + ERP ($25 \text{ Mbps}$) ở lại Core 1 (`s7`)** $\rightarrow$ Core 1 còn $25/50 \text{ Mbps}$ ($50\%$ tải, an toàn tuyệt đối!).
* Controller **chỉ bẻ riêng luồng Backup $45 \text{ Mbps}$ sang Core 2 (`s8`)** $\rightarrow$ Core 2 gánh $45/50 \text{ Mbps}$ ($90\%$ tải, vừa khít trong sức chịu đựng, không rớt 1 gói nào!).

##### Bước B: Nếu tổng tải vượt cả 2 Core ($> 100 \text{ Mbps}$), hoặc cả WAN2 không chứa nổi?
Lúc này, Controller tính hàm chi phí:
$$Cost(p) = \alpha U_p + \beta D_p + \gamma L_p$$
Nó thấy đi tiếp qua WAN2 thì $Cost$ sẽ cực kỳ cao. Controller sẽ bẻ luồng ngay từ đầu ngõ (tại Edge Switch `s12`/`s14`) sang các đường WAN khác:
* Bẻ luồng sang **WAN 1 (`s15` - 20 Mbps)**.
* Hoặc bẻ sang **WAN 3 (`s17` - 10 Mbps)**.

##### Bước C: Trường hợp "Kịch trần" — Cả 3 đường WAN cộng lại cũng không đủ tải ($> 80 \text{ Mbps}$)?
*(Tình huống Demo Trường hợp 3 trong đề tài: AI Dynamic Bandwidth Scaling)*:
* **Controller kích hoạt tính năng Mở Rộng Băng Thông Động:**
  * Bắn lệnh `tc` (Traffic Control) xuống Linux:
    ```bash
    sudo tc qdisc change dev s16-eth1 root tbf rate 120mbit burst 100k latency 50ms
    ```
  * Tự động nâng dung lượng đường WAN2 từ 50 Mbps lên 120 Mbps!
  * Toàn bộ lưu lượng $70 \text{ Mbps}$ hay $100 \text{ Mbps}$ được thông suốt hoàn toàn, **Zero Packet Loss (Không rớt bất kỳ gói tin nào)**!
  * Khi hết giờ cao điểm (tải hạ xuống $< 60\%$), Controller tự động trả băng thông về lại 50 Mbps để tiết kiệm chi phí.

#### Bảng Tổng kết so sánh thuật toán:

| Tình huống nghẽn | Dijkstra (OSPF) | Least-Loaded (Cơ bản) | Thuật toán Cost-based + AI của bạn |
| :--- | :--- | :--- | :--- |
| **Cách xử lý** | Đâm đầu đi tiếp, không chuyển | Bẻ mù quáng toàn bộ sang Core 2 | **Chỉ bẻ luồng to nhất**; hoặc bẻ sang WAN1/WAN3 |
| **Tình trạng gói tin** | **Rớt gói nặng (Cắt gói drop packet)** | **Rớt gói tiếp ở đường mới** | **0% Packet Loss (Không rớt gói)** |
| **Khi cả mạng hết sạch chỗ** | Chấp nhận sập mạng/nghẽn kéo dài | Bất lực, mạng chập chờn | **Kích hoạt AI mở rộng băng thông lên 120M** |

---

## CÂU HỎI 6:
> **"Cơ chế bẻ luồng thông minh / Luồng voi (Elephant Flow Granularity)" đã được triển khai code trong dự án chưa? Vị trí code nằm ở đâu?**

### TRẢ LỜI:

**ĐÃ ĐƯỢC TRIỂN KHAI VÀ CHẠY THỰC TẾ 100% TRONG DỰ ÁN RỒI!**

Trong mã nguồn, logic này nằm ở Controller chính: `controller/ryu_app.py` (dùng cho target `make case-2` trong Makefile).

Chi tiết 3 khối mã nguồn thực tế:

#### 1. Code phát hiện và "chỉ mặt điểm tên" luồng lớn nhất (Elephant Flow):
Nằm ở hàm `_inspect_bottlenecks_and_reroute` trong [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py):
```python
# 1. Sắp xếp tất cả các flow đang chạy trên link theo bitrate giảm dần:
flows.sort(key=lambda item: (item['bitrate_mbps'], item['byte_count']), reverse=True)
elephant = flows[0]  # Luồng đầu bảng chính là Luồng Voi (Elephant Flow)!

print(f"[Elephant Flow Detected] 🐘 Luồng Voi lớn nhất: {elephant['ipv4_src']} -> {elephant['ipv4_dst']}")
print(f"                         Bitrate: {elephant['bitrate_mbps']:.2f} Mbps | Bytes: {elephant['byte_count']} bytes")

# 2. Bẻ RIÊNG luồng voi này sang tuyến dự phòng tối ưu Cost(p):
self._reroute_elephant_flow(u, v, out_port, elephant)
```

#### 2. Code tính toán tuyến mới bằng thuật toán `CostBasedRoutingStrategy`:
Nằm ở hàm `_reroute_elephant_flow` trong [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py):
```python
# Gọi module Cost-Based Routing để tính đường có Cost thấp nhất tránh link nghẽn:
from controller.routing.cost_based import CostBasedRoutingStrategy
cost_router = CostBasedRoutingStrategy()
new_path = cost_router.calculate_path(src_dpid, dst_dpid, FilteredContext(self, links_filtered))

print(f"[Selective Reroute] 🚀 CHUYỂN HƯỚNG RIÊNG LUỒNG VOI:")
print(f"                     Tuyến mới: {new_path}")
print(f"                     Giữ nguyên toàn bộ các luồng nhỏ (Mice Flows) trên tuyến cũ!")
```

#### 3. Code cài đặt luật OpenFlow đè lên riêng luồng voi:
Nằm ở [controller/ryu_app.py](file:///home/pbl4/PBL4/controller/ryu_app.py):
```python
# Khớp đích danh 5-tuple hoặc IP nguồn và IP đích của luồng voi:
match_kwargs = {
    'eth_dst': eth_dst,
    'eth_type': 0x0800,
    'ipv4_src': ipv4_src,
    'ipv4_dst': ipv4_dst
}
# Cài đặt FlowMod dọc theo tuyến mới với độ ưu tiên cao hơn (priority=20 > priority=10 mặc định):
# Nhờ vậy, Switch chỉ bẻ duy nhất luồng voi này, các luồng khác không khớp IP nên vẫn đi đường cũ!
```

👉 **Tóm lại:** Khi chạy `make case-2` (Thuật toán Chiến lược điều phối chủ động), Controller liên tục quét các link, hễ nghẽn là nó **tự động bắt riêng luồng voi to nhất đem đi tính Cost và bẻ sang đường mới**, giữ nguyên toàn bộ các luồng nhỏ an toàn trên đường cũ!

---

## CÂU HỎI 7:
> **Công thức Cost-based $Cost(p) = \alpha U_p + \beta D_p + \gamma L_p$ chỉ đo chất lượng đường đi, vậy tại sao nói nó "bóc tách được luồng"? Nếu bỏ tính năng Flow Classifier ra khỏi Cost-based thì nó có mất giá trị không, có bị rớt gói không?**

### TRẢ LỜI:

#### 1. Bản chất công thức Cost-based và vai trò của Flow Classifier:
* **Bản thân công thức $Cost(p)$ KHÔNG tự bóc tách luồng!** Công thức này là **Bộ não đánh giá chất lượng đường truyền** (Path Quality Evaluator):
  * $U_p$: Mức sử dụng băng thông đường truyền (Utilization).
  * $D_p$: Độ trễ đường truyền (Delay).
  * $L_p$: Tỷ lệ rớt gói trên đường truyền (Packet Loss).
* Để giải quyết bài toán nghẽn mạng mà không làm rớt gói, hệ thống cần một **quy trình 2 pha kết hợp chặt chẽ**:
  $$\text{Hệ thống điều phối tối ưu} = \underbrace{\text{Flow Classifier (Bóc tách luồng)}}_{\text{Con dao mổ chính xác}} + \underbrace{\text{Hàm Cost / AI}}_{\text{Bộ não tính toán}}$$

```
[ BƯỚC 1: Bóc tách luồng (Flow Classifier) ]
  Soi kính hiển vi vào 70 Mbps đang nghẽn:
  - 10 Mbps: Luồng Web (Cần độ trễ thấp)
  - 15 Mbps: Luồng ERP (Nhạy cảm độ trễ)
  - 45 Mbps: Luồng Backup (Luồng Voi - Elephant Flow gây nghẽn)
  ==> Chọn đối tượng cần phẫu thuật: Chỉ bẻ luồng Backup 45 Mbps!

               │
               ▼
[ BƯỚC 2: Bộ não Cost-based đánh giá đường đi ]
  Controller đặt bài toán: "Nếu chuyển luồng Backup 45 Mbps này sang từng đường WAN, Cost(p) sẽ là bao nhiêu?"
  - Giả định chuyển sang WAN 3 (10 Mbps): U vọt lên 450%, Loss vọt lên 78% ==> Cost = 999 (RẤT NGUY HIỂM, KHÔNG CHUYỂN!)
  - Giả định chuyển sang WAN 1 (20 Mbps): Không đủ dung lượng.
  - Giả định kích hoạt AI mở rộng băng thông WAN 2 lên 120 Mbps hoặc chuyển sang Core dự phòng: Cost thấp tối ưu ==> THỰC THI!
```

#### 2. Nếu BỎ Flow Classifier ra khỏi Cost-based thì sao? Có bị rớt gói không?
**ĐÚNG, NẾU BỎ FLOW CLASSIFIER THÌ CHẮC CHẮN VẪN BỊ RỚT GÓI!**

Khi không có Flow Classifier:
* Hệ thống chỉ có thể dùng "cái búa tạ": Hoặc giữ cả cục $70 \text{ Mbps}$ ở đường cũ, hoặc ném cả cục $70 \text{ Mbps}$ sang đường mới.
* Khi mạng chịu tải $70 \text{ Mbps}$ mà đường chính là $50 \text{ Mbps}$, đường phụ là $10 \text{ Mbps}$:
  * **Least-Loaded (Baseline 1 ngây thơ):** Thấy đường phụ $10\text{M}$ đang trống ($0\text{M}$), liền ném cả $70\text{M}$ sang $\rightarrow$ **Rớt tới $60 \text{ Mbps}$ (Loss $\approx 85\%$)! Tự sát!**
  * **Cost-based (khi không bóc tách luồng):** Tính thử $Cost$ thấy sang đường $10\text{M}$ rớt tới $85\%$, còn ở lại đường $50\text{M}$ chỉ rớt $28\%$, nên nó quyết định **ở lại đường cũ**.
  * **Hậu quả:** Dù thông minh hơn Baseline 1 ở chỗ "không tự sát", nhưng vì không bóc nhỏ luồng được, nó **vẫn bất lực để rớt gói $28\%$**!
* 👉 **Kết luận:** Chỉ khi kết hợp **Flow Classifier (Dao mổ)** bóc tách luồng voi $45\text{M}$ và **Hàm Cost (Bộ não)** định tuyến luồng voi đó tới tài nguyên phù hợp thì mới đạt được kỳ tích **$0\%$ Packet Loss**.

---

## CÂU HỎI 8:
> **Vì sao thuật toán Baseline 1 (Least-Loaded) không truyền `match_fields={"ipv4_dst": "10.0.0.1", "tcp_dst": 5001}` giống Cost-based để bẻ riêng luồng lớn? Các thuật toán không phải chỉ khác nhau ở công thức thôi sao?**

### TRẢ LỜI:

Có **3 lý do khoa học và kỹ thuật** giải thích vì sao Baseline 1 không thể và không được phép làm như vậy:

#### 1. Sự khác biệt về tầng dữ liệu thu thập (Data Granularity):
* **Baseline 1 chỉ đọc Port Stats (Thống kê mức Cổng):** Nó chỉ nhận được con số tổng: *"Cổng 3 đang chạy 70 Mbps / 50 Mbps"*. Nó **hoàn toàn mù tịt** về việc bên trong $70 \text{ Mbps}$ đó gồm những IP nào, chạy cổng TCP/UDP nào, luồng nào to luồng nào nhỏ.
* Không có dữ liệu thì không thể nào tự bịa ra thông số `10.0.0.1` hay `5001` để điền vào `match_fields`.
* Lựa chọn duy nhất theo đúng bản chất của nó là bẻ toàn bộ: `match = {"in_port": 1}`.

#### 2. Định nghĩa học thuật của "Least-Loaded":
* Trong khoa học mạng, **Least-Loaded** là thuật toán cân bằng tải mức **Đường truyền (Link-level / Path Switching)**, không phải mức **Luồng vi mô (Micro-flow)**.
* Nếu chúng ta viết thêm code để Baseline 1 cũng bóc tách luồng, nhận diện luồng voi và bẻ riêng luồng voi $\rightarrow$ Thì nó **không còn là Least-Loaded nữa**, mà đã biến thành giải thuật **SDN Fine-grained Flow Steering** (trở thành chính giải pháp đề xuất của đồ án)!

#### 3. Tính trung thực trong nghiên cứu khoa học (Tránh Cheat Benchmark / Ground Truth Leakage):
* Lập trình viên biết `tcp_dst: 5001` là do chính lập trình viên viết script test `iperf3 -p 5001`.
* Nhưng router / thuật toán ngoài đời thực **không được phép "biết trước đề thi"**! 
* Giải thuật đề xuất của bạn không hề hardcode `5001`: Nó phải liên tục đo đạc bảng OpenFlow Flow Table, tự phát hiện luồng nào đang nuốt băng thông rồi mới sinh ra `match_fields` động.
* Nếu ép gán cứng `5001` vào Baseline 1:
  * Đó là hành vi **Hardcode vi phạm Hiến pháp đồ án (Principle VIII)**.
  * Benchmark trở nên vô nghĩa vì đem so sánh một thuật toán cơ bản bị "gài phao thi" với giải thuật thực tế. Khi thay kịch bản test sang cổng khác (như `8080`), code sẽ lập tức gãy hoàn toàn!


---

## CÂU HỎI 9:
> **Trong mạng doanh nghiệp thực tế có cấu hình sẵn `PRIMARY`, `SECONDARY` hay `BACKUP` không? Có phải chỉ thuật toán Cost-Based mới đáp ứng được Topology có nhiều đường Backup, còn Baseline 0 và Baseline 1 thì không? Và tại sao dự án đang kiểm tra điều kiện với `PRIMARY` / `BACKUP` ở nhiều file, muốn xóa bỏ hoàn toàn để tương thích với mọi Topology bất kỳ thì làm thế nào?**

### TRẢ LỜI:

#### 1. Thực tế doanh nghiệp vs Kiến trúc SDN Đa đường Động ($N$-Path):
* Trong các giải pháp SD-WAN thương mại (Cisco SD-WAN, Fortinet) và hệ thống quản trị hạ tầng (NetBox), người ta thường gán nhãn SLA/Color (`primary`, `backup`) cho từng đường truyền theo hợp đồng dịch vụ.
* Tuy nhiên, nếu khóa cứng mã nguồn ứng dụng vào 2 trạng thái nhị phân `"PRIMARY"` và `"BACKUP"` (`if active_path == "PRIMARY": target = "BACKUP"`), hệ thống sẽ bị giới hạn chỉ chuyển qua lại giữa 2 đường và **vi phạm Nguyên tắc XI (Topology-Agnostic Zero-Code-Modification Architecture)** khi đưa vào một sơ đồ mạng mới có $N$ đường kết nối ($N = 3, 4, 5\dots$ hoặc cấu trúc Mesh, Leaf-Spine).

#### 2. Cả 3 thuật toán đều hoạt động được trên Topology có $N$ đường:
* **Baseline 0 (Static OSPF Dijkstra):** Tính tổng OSPF Cost tĩnh cho cả $N$ đường và luôn chọn đường có Cost tĩnh nhỏ nhất (`default_path_id`). Khi nghẽn không bẻ tuyến; khi đứt cáp vật lý thì tự chạy lại Dijkstra trên $N-1$ đường còn lại.
* **Baseline 1 (Least-Loaded Dynamic):** Khi đường hiện tại quá tải, duyệt qua toàn bộ tập $N$ đường ứng viên (`candidate_paths`) và chọn đường có **mức sử dụng tải tại nút thắt cổ chai thấp nhất** ($\arg\min_{p} U_p$). Hạn chế của nó là chỉ xét tải $U_p$ mà mù về độ trễ $D_p$ và mất gói $L_p$.
* **Cost-Based Smart Orchestration (Proposed):** Duyệt qua toàn bộ tập $N$ đường ứng viên và chấm điểm toàn diện 3 chiều $\text{Cost}(p) = \alpha U_p + \beta D'_p + \gamma L_p$, đồng thời bóc tách riêng luồng Elephant Flow 5-tuple để bẻ đối xứng 2 chiều sang đường có $\text{Cost}(p)$ nhỏ nhất.

#### 3. Rà soát toàn bộ các file dùng `PRIMARY` / `BACKUP` và Kế hoạch tái cấu trúc 6 Phases:
* Toàn bộ danh sách 27 files đang kiểm tra điều kiện `PRIMARY` / `BACKUP`, nguyên nhân lịch sử của từng file, và kế hoạch tái cấu trúc 6 Phases đã được lập hồ sơ chi tiết tại:
  👉 **[`docs/TH_PRIMARY_BACKUP_TOPOLOGY_AGNOSTIC.md`](./TH_PRIMARY_BACKUP_TOPOLOGY_AGNOSTIC.md)**

---

## CÂU HỎI 10:
> **1. Sau khi siết chặt định luật Invariant 6 trong Gatekeeper (`topology_validator.py`), mọi Host bắt buộc phải có liên kết nối tới Switch trong `links`. Vậy nếu muốn kiểm thử kịch bản Host bị Offline / Rút dây cáp thì hệ thống xử lý thế nào để không bị Gatekeeper chặn? Có nên xóa Host khỏi `devices` không?**  
> **2. Việc Gatekeeper bắt buộc đủ 5 khối gốc (`version`, `devices`, `links`, `zones`, `policy_thresholds`) có làm gãy các bài unit test đồ thị thuật toán thuần túy cũ không, và giải pháp kiến trúc đã triển khai là gì?**

### TRẢ LỜI:

---

### PHẦN 1: MÔ PHỎNG HOST OFFLINE / RÚT DÂY CÁP TRONG KIẾN TRÚC SDN

#### 1. Bản chất vấn đề & Vì sao KHÔNG ĐƯỢC xóa Host khỏi `devices`:
* **Quy tắc Gatekeeper (Invariant 6):** Bắt buộc mọi host trong `hosts` phải có mặt trong `host_connected_to_switch` (phải có liên kết cáp vật lý trong mảng `links`). Nếu host không có cáp cắm vào switch, Gatekeeper sẽ chặn đứng hệ thống ngay từ đầu (`validate_topology_metadata` trả về `is_valid: False`).
* **Sai lầm nếu xóa host khỏi `devices`:**
  * Nếu xóa host khỏi `devices`, hệ thống sẽ coi như host đó chưa từng tồn tại trong cơ sở dữ liệu mạng.
  * Hậu quả: Hệ thống giám sát NOC, giao diện Frontend UI, và SDN Ryu Controller hoàn toàn mất dấu vết thiết bị (mất IP, MAC, Zone, nhãn định danh). Sơ đồ mạng không thể hiển thị trạng thái xám *"Disconnected / Offline"*, làm sai lệch bài toán quản lý tài nguyên CNTT (IT Asset Management).

#### 2. Phương án giải quyết chuẩn SDN: Giữ nguyên sơ đồ cáp vật lý & Bơm sự cố động ở Runtime (Runtime Link Fault Injection)
* **Nguyên lý kiến trúc:** 
  * Tệp `topology_metadata.json` đóng vai trò là **Bản đồ đấu nối vật lý (Physical Patch Panel)**. Ngoài đời thực, dây cáp mạng vẫn được cắm từ máy tính vào ổ cắm âm tường/switch.
  * Trạng thái *"Offline"* hay *"Rút dây"* là **trạng thái Logic ở tầng Runtime**, không phải là sự biến mất của sợi cáp trong sơ đồ thiết kế mạng.
* **Cách thực hiện chuẩn:**
  1. **Trong `topology_metadata.json`:** Vẫn giữ nguyên khai báo sợi cáp vật lý giữa host và switch trong mảng `links` để đảm bảo Gatekeeper kiểm định tính liên thông toàn vẹn (Principle II & Invariant 6).
  2. **Khi chạy kịch bản kiểm thử Host Offline (Runtime Fault Injection):** Sử dụng các lệnh can thiệp động trong lúc mạng đang vận hành:
     * **Tại Mininet (Mô phỏng rút cáp vật lý):**
       ```python
       # Ngắt liên kết giữa host h1 và switch s1:
       net.configLinkStatus('h1', 's1', 'down')
       # Hoặc hạ interface vật lý:
       h1.cmd('ip link set h1-eth0 down')
       ```
     * **Tại Ryu SDN Controller (Mô phỏng ngắt cổng logic OpenFlow):**
       Gửi thông điệp `OFPPortMod` với cờ `OFPPC_PORT_DOWN` để tắt cổng trên switch nối với host đó. Controller lập tức nhận diện sự kiện `EventOFPPortStatus` và xử lý chuyển dịch luồng theo thời gian thực mà không cần sửa file metadata.

---

### PHẦN 2: BẢO VỆ CÁC BÀI TEST ĐỒ THỊ THUẦN TÚY TRƯỚC GATEKEEPER 5 KHỐI

#### 1. Vấn đề phát sinh:
* Để ngăn ngừa lỗi sập backend (`KeyError` trong `topology_service.py` và `policy.py`), Gatekeeper đã đưa `zones` và `policy_thresholds` vào danh mục khối gốc bắt buộc (`required_root_keys = ["version", "devices", "links", "zones", "policy_thresholds"]`).
* Tuy nhiên, các bài kiểm thử đơn vị cho thuật toán toán học (như Dijkstra, DFS tìm đường, k-Shortest Paths) chỉ tập trung vào cấu trúc topo đỉnh/cạnh, không cần tới dữ liệu giao diện UI (`zones`) hay thông số AI (`policy_thresholds`). Nếu bắt buộc 100% các fixture test nhỏ lẻ phải viết đủ 5 khối thì code test sẽ bị phình to và dễ gây lỗi dây chuyền (Cascading Failure) cho các bộ test suite cũ.

#### 2. Phương án giải quyết đã triển khai: Phân tách chế độ thẩm định qua cờ `require_orchestration_profiles`
Tại [backend_ai/utils/topology_validator.py](file:///home/pbl4/PBL4/backend_ai/utils/topology_validator.py#L138-L168), hàm Gatekeeper được trang bị tham số tùy chọn:
```python
def validate_topology_metadata(
    metadata_input: Union[str, Dict[str, Any]],
    require_orchestration_profiles: bool = True
) -> Tuple[bool, List[str]]:
```

* **Chế độ Production (`require_orchestration_profiles = True` - Mặc định):**
  * Được tự động áp dụng tại `main.py` (FastAPI lifespan) và `network/topo_v1.py` (Mininet dynamic loader).
  * Bắt buộc có đủ **5 khối gốc** và toàn bộ các trường UI/Metadata (`label`, `sublabel`, `type`, `zone`, `tier`, `is_critical`, `congestion_ratio`, `restore_ratio`).
  * Đảm bảo an toàn tuyệt đối, fail-fast chặn đứng server ngay lúc khởi động nếu file cấu hình thiếu thông số vận hành (Principle X & VIII).

* **Chế độ Pure Graph Test (`require_orchestration_profiles = False`):**
  * Dành riêng cho các bài unit test thuật toán đồ thị.
  * Chỉ kiểm tra tính toàn vẹn của **3 khối cốt lõi** (`version`, `devices`, `links`) gồm: tính hợp lệ của DPID/MAC/IP, kiểm tra vòng lặp tự thân, cổng bảo lưu OpenFlow, xung đột cổng cắm trùng, và kiểm tra tính liên thông switch/host.
  * Không bắt lỗi nếu thiếu `zones` hay `policy_thresholds`, giúp viết test linh hoạt mà vẫn giữ nguyên kỷ luật an toàn của Production.

---

## CÂU HỎI 11:
> **Giữ lại 2 nhãn `"type": "firewall"` và `"type": "lb"` trên các switch (`s3`, `s5`) trong `topology_metadata.json` có sao không? Nên giữ lại vì sao và không nên giữ lại vì sao? Lời khuyên kiến trúc khi bảo vệ đồ án là gì?**

### TRẢ LỜI:

Việc giữ lại hai nhãn `"type": "firewall"` và `"type": "lb"` cho các switch (`s3`, `s5`) **hoàn toàn KHÔNG gây lỗi hệ thống** (Gatekeeper đã hỗ trợ hợp lệ qua `ALLOWED_SWITCH_TYPES`). Tuy nhiên, việc giữ lại hay bỏ đi có những mặt được và mất rõ ràng:

#### 1. NÊN GIỮ LẠI VÌ SAO? (Ưu điểm & Lý do giữ):
* **Trực quan hóa trên Dashboard NOC (Frontend):** Giao diện Next.js/React dựa vào trường `type` để render icon chuyên biệt: `s3` có icon **Khiên lửa (Firewall)**, `s5` có icon **Cân bằng tải (Load Balancer)**. Nhờ đó, người xem dễ dàng hình dung cấu trúc phân vùng an ninh mạng doanh nghiệp (DMZ, Server Farm, Inspection Point).
* **Tuân thủ Principle XIII (Miễn trừ tầng giao diện):** Theo Principle XIII, tầng UI được miễn trừ độc lập để không ảnh hưởng đến logic định tuyến lõi. Nếu đổi thành `"switch"`, toàn bộ icon trên UI sẽ biến thành switch thường, mất tính trực quan đã xây dựng từ trước.
* **Đã được gắn nhãn miễn trừ chính thức:** Trong tài liệu phân tích lỗi (Mục 1.2), nhãn này đã được đánh dấu miễn trừ kỹ thuật: `[MIỄN TRỪ - GIỮ CHO UI PRESENTATION (Principle II & XIII Tagged)]`.

#### 2. KHÔNG NÊN GIỮ LẠI VÌ SAO? (Rủi ro & Bẫy phản biện đồ án):
* **Bẫy câu hỏi từ Hội đồng phản biện (Principle II - Topology Truthfulness):** Nếu thầy cô trong hội đồng hỏi sâu: *"Em khai báo s3 là Firewall, s5 là Load Balancer. Vậy trong Mininet/Ryu Controller em cài đặt module Stateful Inspection (iptables/conntrack/Snort) và Proxy L7 (Nginx/HAProxy) ở đoạn mã nào?"*  
  $\rightarrow$ **Thực tế:** Trong Mininet, `s3` và `s5` chỉ là **Open vSwitch (OVS) L2/L3 thuần túy**, chỉ chuyển tiếp gói theo Flow Table chứ không có tính năng lọc gói stateful hay thuật toán proxy L7. Khai báo `type: "firewall"` dễ tạo cảm giác "khai báo khống" năng lực thiết bị.
* **Nguy cơ tiềm ẩn vi phạm kiến trúc (Principle XI.5 & XI.6):** Nếu sau này có lập trình viên vô tình viết logic backend kiểu: `if node["type"] == "firewall": drop_packet()` thì sẽ vi phạm nguyên tắc định tuyến thuần túy theo đồ thị (Graph-theory routing).

#### 3. Lời khuyên tối ưu khi bảo vệ đồ án:
**BẠN NÊN TIẾP TỤC GIỮ LẠI 2 NHÃN NÀY** để giao diện hiển thị đẹp và demo trực quan nhất. Chuẩn bị sẵn câu trả lời khi bảo vệ:
> *"Dạ thưa Thầy/Cô, về mặt mô phỏng hạ tầng SDN, `s3` và `s5` là các OpenFlow Switch tiêu chuẩn. Nhãn `firewall` và `lb` ở đây là **vai trò logic (Logical / Presentation Role)** để mô phỏng vị trí chốt chặn phân vùng mạng (DMZ) và trạm rẽ luồng trên Dashboard NOC. Toàn bộ logic định tuyến và điều phối tài nguyên AI của hệ thống hoạt động hoàn toàn tổng quát trên lý thuyết đồ thị mà không can thiệp heuristic."*

---

## CÂU HỎI 12:
> **Giải thích bản chất lý thuyết chuyên sâu và nguy cơ kỹ thuật của 7 điểm trong Gatekeeper (`topology_validator.py`):**
> 1. Vì sao so sánh `src_p == att_port` lại có nguy cơ gây lỗi oan sai (False Positive)?
> 2. Trong SDN OpenFlow, vì sao 2 Host nối thẳng với nhau bằng cáp mạng lại bị cấm?
> 3. Nguyên lý căn bản nào của TCP/IP bắt buộc Host IP và Default Gateway phải cùng Subnet?
> 4. Vì sao kiểm tra trùng IP bằng chuỗi CIDR (`10.0.1.10/24`) lại làm lọt lưới lỗi trùng địa chỉ IP?
> 5. Vì sao phải kiểm tra xung đột IP giữa `gateway_ip` của Switch và `ip` của Host?
> 6. Vì sao Regex `\d{1,3}` cho phép số octet vượt quá 255 (ví dụ `999.999.999.999`)?
> 7. Dải cổng bảo lưu OpenFlow (`OFPP_RESERVED`) là gì và vì sao `attached_port` trên Host phải tuân thủ?

### TRẢ LỜI:

---

### PHẦN 1: Nguy cơ False Positive ở Invariant 7 do so sánh lệch kiểu (`src_p == att_port`)
* **Quy chuẩn trong Đặc tả (`[note] QUY_UOC_RANG_BUOC_TOPOLOGY_METADATA.md`):**
  * `src` và `dst` (Tên thiết bị): Bắt buộc là kiểu chuỗi (`string`), ví dụ `"1"`, `"h_sales"`.
  * `src_port`, `dst_port`, `attached_port`: Bắt buộc là kiểu số nguyên (`integer`), ví dụ `1`, `2`, `3`.
* **Cơ chế so sánh trong Python:**
  * Thuộc tính `attached_port` trên Host đã được ép kiểm tra kiểu số nguyên `int` ở dòng 378.
  * Tuy nhiên, trong mảng `links`, khi đọc `src_p = lk.get("src_port")`, nếu file JSON vô tình lưu dạng chuỗi `"src_port": "2"` (hoặc khi viết unit test mockup nhanh), biến `src_p` sẽ mang kiểu chuỗi `str` (`"2"`).
  * Trong Python, phép so sánh bằng giữa chuỗi và số:
    $$\texttt{"2" == 2} \longrightarrow \textbf{False}$$
  * Hậu quả: Dù cả hai bên đều mang ý nghĩa là **cổng số 2**, phép so sánh vẫn trả về `False` và Gatekeeper báo lỗi oan sai: *"Bất đồng bộ cổng host: devices khai báo attached_port=2 nhưng links lại khai báo cổng khác!"*.
  * **Giải pháp:** Luôn ép kiểu an toàn trước khi so sánh: `int(src_p) == int(att_port)`.

---

### PHẦN 2: Trong SDN OpenFlow, vì sao 2 Host nối thẳng nhau lại bị cấm?
* **Khác biệt giữa Mạng truyền thống và SDN:**
  * Trong mạng LAN gia đình truyền thống, hai máy tính có thể nối thẳng với nhau bằng cáp chéo (Crossover cable) để truyền dữ liệu ngang hàng (P2P).
  * Nhưng trong **Mạng Điều Khiển Bằng Phần Mềm (SDN - OpenFlow)**, toàn bộ trí thông minh nằm ở **SDN Controller (Ryu)**. Controller chỉ quản lý, điều khiển và thu thập telemetry từ các **OpenFlow Switch**.
* **Host không có OpenFlow Agent:**
  * Host chỉ là máy trạm/server chạy Linux/Windows TCP/IP thông thường, không chạy giao thức OpenFlow.
* **Hậu quả nếu nối Host A thẳng vào Host B:**
  * Lưu lượng chạy giữa Host A và Host B sẽ đi tắt qua sợi cáp đó mà **hoàn toàn không đi qua bất kỳ Switch nào**.
  * SDN Controller hoàn toàn **bị mù (Blind)** đối với luồng lưu lượng này: không đo được OpenFlow Port Stats, không cài được Flow Rules, AI không dự báo được nghẽn, và không thể điều phối bẻ tuyến (Traffic Steering).
* **Kết luận:** Trong mạng SDN, cấu trúc đồ thị chuẩn bắt buộc:
  * `Switch <---> Switch` (Liên kết truyền dẫn Core/WAN/Edge).
  * `Switch <---> Host` (Liên kết biên Access đưa lưu lượng vào mạng).
  * **Tuyệt đối cấm liên kết trực tiếp `Host <---> Host`.**

---

### PHẦN 3: Nguyên lý TCP/IP bắt buộc Host IP và Default Gateway phải cùng Subnet
* **Quy trình gửi gói tin của một Host:**
  * Khi Host A (`10.0.3.20/24`) gửi gói tin tới IP đích $X$:
    * **Nếu $X$ cùng Subnet (`10.0.3.0/24`):** Host A gửi bản tin ARP nội bộ để lấy MAC của $X$ rồi truyền trực tiếp qua switch.
    * **Nếu $X$ khác Subnet (ví dụ `8.8.8.8`):** Host A biết không thể gửi trực tiếp, bắt buộc phải gửi gói tin cho **Default Gateway** để Gateway định tuyến đi tiếp.
* **Bản chất của việc gửi gói tin tới Default Gateway:**
  * Để đẩy gói tin cho Gateway, Host A phải gửi gói tin **ARP Request** ở tầng Data Link (Layer 2) để hỏi: *"Địa chỉ MAC của Default Gateway là gì?"*.
  * **Bản tin ARP Broadcast không bao giờ vượt qua được router hay dải mạng khác.** Nó chỉ có thể truyền trong phạm vi mạng con (Subnet cục bộ) của chính Host A.
* **Kịch bản sai sót mà Validator hiện tại bỏ sót:**
  * Host A khai báo IP: `10.0.3.20/24`, `default_route: "192.168.1.1"`.
  * Switch nối với Host A khai báo: `gateway_ip: "192.168.1.1"`.
  * Validator hiện tại chỉ so sánh chuỗi `"192.168.1.1" == "192.168.1.1"` $\rightarrow$ Báo Hợp lệ (Pass)!
  * **Thực tế Mininet sẽ bị crash:** Dải IP của Host A (`10.0.3.0/24`) và dải IP của Gateway (`192.168.1.0/24`) nằm ở hai mạng hoàn toàn khác nhau. Khi Mininet chạy lệnh `ip route add default via 192.168.1.1`, Linux Kernel trên Host A sẽ báo lỗi ngay: `SIOCADDRT: Network is unreachable` và Host A bị cô lập hoàn toàn!
* **Kết luận:** Địa chỉ `default_route` của Host **bắt buộc phải nằm trong không gian mạng con (Network Subnet)** của địa chỉ Host IP.

---

### PHẦN 4: Vì sao kiểm tra trùng IP bằng chuỗi CIDR lại làm lọt lưới lỗi trùng địa chỉ IP?
* **Lý thuyết địa chỉ IPv4 (RFC 791):**
  * Địa chỉ IPv4 gồm 32-bit. Ký hiệu CIDR `"10.0.1.10/24"` gồm:
    * Phần địa chỉ thiết bị (Host Layer 3 Identifier): **`10.0.1.10`**.
    * Phần mặt nạ mạng: **`/24`** (`255.255.255.0`).
  * Trong cùng một hệ thống mạng, **không bao giờ được có 2 thiết bị mang cùng một địa chỉ IP**, bất kể mặt nạ mạng là gì.
* **Lỗi trong code:**
  * Hiện tại code lưu cả chuỗi CIDR vào tập hợp: `ip_set.add("10.0.1.10/24")`.
  * Nếu ai đó cấu hình Host 1 là `"10.0.1.10/24"` và Host 2 là `"10.0.1.10/16"`:
    * Về mặt vật lý mạng: Cả hai máy đều giữ chung IP `10.0.1.10` $\rightarrow$ Trùng IP 100%!
    * Về mặt chuỗi: Chuỗi `"10.0.1.10/24"` khác chuỗi `"10.0.1.10/16"`, dẫn đến phép kiểm tra `raw_ip in ip_set` trả về `False` $\rightarrow$ **Bỏ lọt lỗi trùng IP!**
* **Khắc phục:** Phải bóc tách lấy địa chỉ IP thuần túy (`raw_ip.split("/")[0]`) trước khi kiểm tra trong `ip_set`.

---

### PHẦN 5: Vì sao phải kiểm tra xung đột giữa `gateway_ip` của Switch và `ip` của Host?
* Khi Switch đóng vai trò L3 Gateway, nó sở hữu địa chỉ `gateway_ip` (ví dụ `10.0.1.1`).
* Không gian địa chỉ IP trong mạng phải là duy nhất.
* Nếu Switch mang `gateway_ip: "10.0.1.1"` và một Host bất kỳ cũng được gán `"ip": "10.0.1.1/24"`, khi các máy trạm khác phát bản tin ARP tìm gateway, **cả Switch và Host đó sẽ cùng trả lời ARP Reply** (hiện tượng **ARP Conflict / ARP Race Condition**).
* Kết quả: Bảng ARP trên các máy trạm bị nhảy loạn xạ (flapping), luồng lưu lượng bị chuyển hướng sai lúc vào switch lúc vào host, gây tê liệt mạng. Do đó, `ip_set` phải kiểm tra chéo cả `gateway_ip` của Switch lẫn `ip` của Host.

---

### PHẦN 6: Vì sao Regex `\d{1,3}` cho phép số octet vượt quá 255 (ví dụ `999.999.999.999`)?
* **Bản chất nhị phân của IPv4:** Địa chỉ IPv4 gồm 4 Octet, mỗi Octet đúng 8-bit. Dải giá trị nhị phân 8-bit chỉ có thể từ:
  $$00000000_2 = 0 \quad \text{đến} \quad 11111111_2 = 255$$
  Bất kỳ số nào $> 255$ đều là địa chỉ IP không hợp lệ theo chuẩn RFC 791.
* **Hạn chế của Regex:**
  * Regex chỉ so khớp hình thức mặt chữ (Pattern Matching), không có tri thức số học.
  * `\d{1,3}` chỉ hiểu là: *"chuỗi có từ 1 đến 3 chữ số liên tiếp"* (tức từ 0 đến 999).
  * Chuỗi `999.999.999.999` có 4 cụm 3 chữ số nên nó hoàn toàn khớp mẫu `\d{1,3}`!
* **Khắc phục:** Dùng module chuẩn `ipaddress.ip_address()` của Python để ném `ValueError` ngay khi có octet $> 255$.

---

### PHẦN 7: Dải cổng bảo lưu OpenFlow (`OFPP_RESERVED`) và ràng buộc trên `attached_port` của Host
* **Chuẩn đặc tả OpenFlow 1.3:**
  OpenFlow chia không gian cổng của Switch thành 2 phân vùng rõ rệt:
  1. **Cổng vật lý thông thường (Physical Ports):** Từ $1$ đến $65279$ (`0x0001` - `0xfeff`). Đây là nơi cắm các sợi cáp vật lý thật giữa các Switch hoặc nối tới Host.
  2. **Dải cổng bảo lưu đặc biệt (`OFPP_RESERVED`):** Từ $65280$ đến $65535$ (`0xff00` - `0xffff`). Dành riêng cho hệ thống OpenFlow nội bộ:
     * `65534` (`OFPP_LOCAL`): Cổng ảo nội bộ đại diện cho interface IP quản trị của switch trên Linux.
     * `65533` (`OFPP_CONTROLLER`): Cổng ảo chuyển gói tin lên Ryu Controller (`Packet-In`).
     * `65535` (`OFPP_ALL`): Cổng ảo chuyển tiếp broadcast ra tất cả các cổng vật lý.
* **Ý nghĩa của `attached_port` trên Host:**
  * `attached_port: 2` đại diện cho sợi cáp từ card mạng của Host cắm vào cổng số 2 trên Switch.
  * Vì là sợi cáp cắm vào switch, cổng này **bắt buộc phải nằm trong dải cổng vật lý: $1 \le \text{port} \le 65279$**.
  * Nếu validator chỉ kiểm tra `attached_port < 1` mà bỏ quên cận trên ($> 65279$), người dùng có thể cấu hình nhầm `attached_port: 65534` (cổng LOCAL của switch). Khi Mininet gọi lệnh cắm dây `net.addLink(host, switch, port2=65534)`, Open vSwitch sẽ crash hoặc báo lỗi xung đột với interface hệ thống của Switch.


---

## CÂU HỎI: PHÂN BIỆT ĐIỀU PHỐI NGHẼN MẠNG LAN NỘI BỘ VÀ NGHẼN MẠNG WAN (TRANSIT)

### 1. Tại sao luồng dữ liệu nội bộ Data Center (East-West) lại không đi qua WAN?
* Trong kiến trúc mạng doanh nghiệp, các máy chủ Web Server (`h_web1`) và Database (`h_db`) đặt cùng phòng máy Data Center và kết nối qua các Switch nội bộ (`s9`, `s10`) bằng cáp quang tốc độ cao (1 Gbps - 10 Gbps).
* Tuyến WAN (`s15`, `s16`, `s17`) là hạ tầng truyền dẫn liên tỉnh/liên vùng có băng thông hẹp (10 - 50 Mbps) kết nối Chi nhánh với Trụ sở.
* Việc nắn một luồng nội bộ Data Center đi qua switch WAN là hoàn toàn phi lý về mặt mạng: làm tăng độ trễ từ $<1\text{ms}$ lên $50\text{ms}$, chiếm dụng băng thông WAN đắt đỏ và gây nghẽn nghiêm trọng cho các chi nhánh khác.

### 2. Nếu mạng LAN nội bộ cũng bị nghẽn thì hệ thống xử lý thế nào?
* **Cấp độ Tầng 1 (Ryu SDN Controller):** Khi phát hiện nghẽn nội bộ trên một liên kết LAN (ví dụ `s9 - s10`), Controller tự động áp dụng thuật toán **Least-Loaded Dynamic Routing** hoặc **ECMP** để tìm đường vòng nội bộ khác trong mạng lõi (ví dụ qua `s7`, `s8`) để phân tải tức thời trong vài mili-giây mà không hề tác động đến các switch WAN.
* **Cấp độ Tầng 2 (Backend AI Policy):** Trọng tâm của AI Orchestration là **nút thắt cổ chai WAN (WAN Bottlenecks)** - nơi băng thông thuê ngoài rất đắt và giới hạn. AI có nhiệm vụ dự báo trước đỉnh tải $T+5s$ của các luồng liên vùng (Inter-zone WAN traffic) để chủ động nắn luồng sang các đường WAN dự phòng (`WAN1`, `WAN3`) trước khi xảy ra rớt gói.
* **Nguyên tắc phân định:**
  * **Nghẽn nội bộ LAN:** Do Tầng 1 (SDN Controller Dijkstra / Least-Loaded) tự phát hiện và bẻ đường vòng nội bộ trong tích tắc mà không đụng chạm đến WAN.
  * **Nghẽn liên vùng qua WAN:** Do Tầng 2 (Backend AI Policy) chịu trách nhiệm dự báo sớm đỉnh tải để nắn luồng qua các đường truyền WAN dự phòng thích hợp (`15, 16, 17`).

---

## CÂU HỎI: VÌ SAO GIÂY ĐẦU TIÊN KHI VỪA CHẠY LUỒNG MẠNG (ENTER) CHỈ CÓ VÀI CHẶNG SÁNG SỚM HƠN ~1 GIÂY SO VỚI CÁC CHẶNG CÒN LẠI, VÀ CÓ CẦN KHẮC PHỤC KHÔNG?

> **Tình huống thực tế:** Ngay khoảnh khắc vừa bấm Enter chạy `iperf3` trong Mininet, trên bản đồ Topology có thể thấy một vài chặng giữa sáng lên trước, sau đó khoảng ~1 giây toàn bộ đường đi từ nguồn đến đích mới sáng đầy đủ và chạy hạt. Có cần khắc phục hiện tượng này không?

### TRẢ LỜI: **KHÔNG NÊN "SỬA" BẰNG CÁCH TÔ MÀU TRƯỚC — ĐÂY LÀ ĐỘ TRỄ ĐO ĐẠC VẬT LÝ TRUNG THỰC**

1. **Nguyên nhân vật lý trong kiến trúc 3 tầng:**
   * **Tầng 1 (`controller/ryu_app.py`):** Vòng `_telemetry_monitor_loop` chạy chu kỳ **`hub.sleep(1.0)`** gửi `OFPPortStatsRequest` tuần tự tới từng switch. Các switch trả về `OFPPortStatsReply` không đồng thời trong cùng 1 mili-giây: ở giây đầu tiên khi luồng `iperf3` vừa khởi phát, một số switch đã trả `OFPPortStatsReply` (ra Mbps > 0) sớm hơn 1 nhịp so với các switch còn lại đang giữ `0.0 Mbps` từ chu kỳ cũ.
   * **Tầng 2 (`backend_ai/services/telemetry_service.py`):** Poll `TELEMETRY_POLL_INTERVAL_SEC = 0.5s`.
   * **Tầng 3 (`frontend/src/hooks/useNocTelemetry.ts`):** Poll `/api/network/topology` theo chu kỳ `TOPOLOGY_POLL_INTERVAL_MS = 2000ms` (`2.0s`), và `TopologyMap.tsx` (`buildCanvasEdges`) chỉ kích hoạt màu/hạt trên từng cạnh khi `link.current_traffic_mbps > 0`.

2. **Vì sao KHÔNG nên "sửa" bằng cách tự suy đoán/tô màu trước trên Frontend:**
   * Nếu ép Frontend tự tô màu toàn bộ chặng trong `active_flow_paths` khi cạnh đó vẫn đang có `current_traffic_mbps = 0.0`, hệ thống sẽ vi phạm **Principle VIII (tuyệt đối không hiển thị dữ liệu khi chưa đo được thực tế)** và tái diễn lỗi **tuyến cũ `idle_timeout=300s` "sống lại" giả tạo** (tuyến đã dừng `0.0 Mbps` bị tô màu chạy hạt lại mỗi khi có luồng khác bật mạng sang `LIVE_ACTIVE`).
   * Giữ nguyên nguyên tắc **"đo được tới đâu, sáng tới đó"** phản ánh trung thực trạng thái từng switch ngoài thực tế và chuẩn khoa học của hệ thống giám sát SDN.

3. **Hướng tối ưu nếu muốn giảm trễ hiển thị trong tương lai (tùy chọn, không bắt buộc cho đồ án):**
   * Có thể nâng cấp đẩy cập nhật `topology` trực tiếp qua WebSocket (thay cho chu kỳ poll HTTP `2.0s` hiện tại) để giảm độ trễ từ lúc switch có số liệu tới lúc trình duyệt vẽ lại; tuy nhiên độ lệch pha nhỏ (~`≤ 1s`) giữa các switch tại giây đầu tiên do cơ chế `OFPPortStatsReply` bất đồng bộ vẫn là đặc tính vật lý bình thường.

---

## CÂU HỎI: TRONG CASE 2 (`AUTO_AI_STEER`), AI (GRU) ĐÓNG GÓP GÌ VÀO CÔNG THỨC REROUTE HAY CHỈ DÙNG THUẬT TOÁN TÍNH COST?

> **Thắc mắc:** Case 2 chỉ dùng thuật toán tính cost để reroute thôi đúng không? Vậy mô hình AI (GRU) để làm gì, có đóng góp gì vào công thức reroute đâu?

### TRẢ LỜI: **AI (PYTORCH GRU) ĐÓNG GÓP TRỰC TIẾP VÀO CẢ THỜI ĐIỂM KÍCH HOẠT LẪN CÔNG THỨC `Cost(p)`**

Mô hình **PyTorch GRU** không hề đứng ngoài trang trí mà tham gia trực tiếp ở **2 điểm cốt lõi** trong `backend_ai/decision/policy.py` và `backend_ai/api/routes.py`:

1. **Đầu vào chung `max_bw = max(current_bw, predicted_bw)` (`backend_ai/decision/policy.py`):**
   * Mỗi chu kỳ trong `on_telemetry_cycle` (`backend_ai/api/routes.py`), GRU dự báo băng thông tương lai `predicted` ($T+5\text{s}$).
   * Ở **Case 1 (`BASELINE_1`)**: Hệ thống ép `eval_predicted = curr_bw`, nên `max_bw = current_bw` (chỉ bẻ tuyến *bị động / Reactive* sau khi lưu lượng thực tế đã chạm ngưỡng).
   * Ở **Case 2 (`AUTO_AI_STEER`)**: Hệ thống truyền `eval_predicted = predicted` (giá trị GRU dự báo).
     * **Kích hoạt `REROUTE` sớm (Proactive):** Điều kiện kích hoạt là `max_bw >= surge_trigger_bw`. Nếu `current_bw` hiện tại chưa tới ngưỡng nhưng GRU dự báo 5 giây nữa sẽ vọt ngưỡng (`predicted_bw >= surge_trigger_bw`), hệ thống **bẻ tuyến trước khi nghẽn xảy ra**.
     * **Chống quay về sớm khi `RESTORE`:** Điều kiện khôi phục là `max_bw < restore_trigger_bw`, đòi hỏi **cả** `current_bw` lẫn `predicted_bw` đều hạ nhiệt. Nếu lưu lượng thực vừa tụt thoáng qua nhưng GRU dự báo tải sắp bật tăng trở lại, hệ thống giữ nguyên tuyến dự phòng để tránh *route flapping*.

2. **Đóng góp trực tiếp vào thành phần tải $U_p$ trong công thức `Cost(p)`:**
   * Công thức hàm chi phí đa mục tiêu tại `backend_ai/decision/cost_math.py`:
     $$\text{Cost}(p) = \alpha \cdot U_p + \beta \cdot D_p + \gamma \cdot L_p$$
     trong đó $U_p = \max(0,\; \text{traffic\_demand\_mbps} / \text{capacity}_p)$ (`calculate_path_cost` trong `backend_ai/decision/policy.py`).
   * Khi chấm điểm toàn bộ các tuyến ứng viên để chọn tuyến `REROUTE` tối ưu, hệ thống gọi:
     `self.calculate_path_cost(cand, max_bw, live_metrics)`
   * Như vậy, **chính `max_bw` (có sự tham gia của GRU `predicted_bw`) là `traffic_demand_mbps` nằm ngay trên tử số của $U_p$** khi xếp hạng các tuyến ứng viên (kết hợp cùng độ trễ chuẩn hóa $D_p$ và tỷ lệ mất gói $L_p$ đo được).

3. **Điểm khác nhau duy nhất giữa Case 2 và Case 3:**
   * **Case 2 (`AUTO_AI_STEER`)**: Dùng **GRU + `Cost(p)`** để **chỉ bẻ tuyến (`REROUTE`/`RESTORE`)**, **tắt** Dynamic Bandwidth Scaling (`pause_scaling_non_auto()`).
   * **Case 3 (`AUTO_AI_SCALE` / `AUTO_AI`)**: Dùng **GRU + bật Dynamic Bandwidth Scaling** (`evaluate_scaling` dùng `predicted_bw` để mở rộng băng thông tuyến gốc trước khi fallback sang `REROUTE` nếu vẫn vượt ngưỡng).

---

## CÂU HỎI: KHI DEMO 3 LAPTOP THEO `REAL_DEVICE_DEMO_GUIDE.md`, TẠO 10 CLIENT ẢO MỖI CÁI TẢI 1 FILE `500MB` QUA `WAN2` SAO LẠI KHÔNG BỊ NGHẼN? TỔNG DUNG LƯỢNG TẢI QUA LÀ BAO NHIÊU VÀ KHÔNG BÁO NGHẼN NHƯ VẬY CÓ SAI KHÔNG?

> **Tình huống thực tế:** Khi chạy 10 client tải đồng thời mỗi client 1 file `500MB` qua cầu `socat` trên `WAN2`, biểu đồ Web NOC chỉ dao động quanh `35–50 Mbps`, đường đứt đỏ `Congestion Threshold` nằm ở `127,5 Mbps` (`WAN2` đang hiển thị `Capacity: 150 Mbps`), và hệ thống không báo nghẽn.

### TRẢ LỜI: **KHÔNG SAI — ĐÂY LÀ HÀNH VI ĐÚNG CẢ VỀ NGUYÊN LÝ TCP LẪN LOGIC ĐO ĐẠC CỦA HỆ THỐNG**

### 1. Tổng dung lượng được tải qua là bao nhiêu?
* **`10 client × 500 MB = 5.000 MB`** (tương đương **`5 GB`**, hay **`40.000 Megabit`**).
* Với tốc độ thực tế trên đồ thị đang ổn định quanh **`40 Mbps` (`5 MB/s`)**:
  * Thời gian để tải hết toàn bộ `5.000 MB` qua đường này là khoảng **`5.000 / 5 = 1.000 giây` (~16–17 phút)** *(do tất cả các luồng chia sẻ chung băng thông đường truyền, chứ không phải 10 luồng cộng dồn thành `10 × 50 = 500 Mbps`)*.

### 2. Vì sao tạo 10 client tải cùng lúc qua WAN2 mà lại KHÔNG bị báo nghẽn?
Có **3 nguyên nhân cộng hưởng**:
1. **WAN2 trên màn hình lúc đó ĐANG ở mức `150 Mbps` (do đã `SCALE_UP` từ trước và chưa `SCALE_DOWN`):**
   * Trên thẻ `Discovered Candidate Paths (3)`, `WAN2 (Path B) (#16)` đang có **`Capacity: 150 Mbps`**, nên đường đứt đỏ **`Congestion Threshold (85%)`** nằm ở **`127,5 Mbps`** (chứ không phải `42,5 Mbps` của `50M`).
   * Lưu lượng thực đo chạy đều ở **`35–50 Mbps`**: vừa **nhỏ hơn rất nhiều** ngưỡng nghẽn `127,5 Mbps` (nên không `STEERED`), vừa **lớn hơn ngưỡng hạ nhiệt `30 Mbps`** (`60%` của `50 Mbps` gốc) nên bộ đếm `30s` của `SCALE_DOWN` không thể hoàn thành, giữ `WAN2` ở `150 Mbps`.
2. **Bản chất kiểm soát tắc nghẽn của TCP (Fair-Share):**
   * Tải file HTTP dùng **TCP**. Khi mở 10 client cùng lúc, **10 luồng TCP tự chia sẻ** băng thông khả dụng (mỗi luồng chỉ kéo khoảng **`4–5 Mbps`**) chứ không tự đẩy lưu lượng vượt trần đường truyền như UDP `iPerf3`.
3. **Giới hạn thực tế ở trình duyệt, ổ đĩa, Wi-Fi & HTTP Server (`~40–50 Mbps`):**
   * Nếu 10 client là 10 tab trên cùng 1 trình duyệt Chrome/Edge, trình duyệt giới hạn tối đa **6 kết nối HTTP/1.1 song song** tới cùng một `IP:port` (`:9001`), 4 file còn lại phải xếp hàng chờ.
   * Ngoài ra, `python -m http.server`, tốc độ đọc/ghi đồng thời nhiều file `500 MB` trên ổ đĩa, sóng Wi-Fi và một tiến trình `socat` chuyển tiếp thường đạt trần quanh **`40–50 Mbps`** nên lưu lượng không vọt tới `127,5 Mbps`.

### 3. Không báo nghẽn như vậy có sai không?
* **Hoàn toàn KHÔNG sai:**
  * Về phía mạng trục (`WAN2` đang có sức chứa `150 Mbps`): lưu lượng thực đi qua chỉ đạt `~40 Mbps` (`~27%` công suất), tức đường ống `150 Mbps` đang hoàn toàn thông thoáng — nếu hệ thống báo nghẽn lúc này mới là báo sai.
  * Về phía người dùng cuối: từng client chỉ **tải chậm đi** (chia `~40 Mbps` cho nhiều luồng song song, tổng thời gian tải kéo dài lên ~16–17 phút), không gây tràn hàng đợi hay rớt gói trên switch lõi.

### 4. Cách xử lý để demo thấy nghẽn & bẻ tuyến đúng ý
* **Đưa `WAN2` về `50 Mbps` trước khi bấm tải:** Dừng tải để lưu lượng tụt về `< 30 Mbps` liên tục trong `30s` cho hệ thống tự `SCALE_DOWN` về `50M` (hoặc khởi động lại `make topo` + `make backend`). Khi đó `Congestion Threshold` hạ về **`42,5 Mbps`**, mức tải `40–50 Mbps` sẽ chạm/vượt ngưỡng để kích `STEERED`.
* **Nếu muốn test vượt ngưỡng `127,5 Mbps` khi `WAN2` đang `150M`:** Dùng **`iPerf3` trong `mininet>`** hoặc chạy `scenarios/scenario_5_ai_rerouting_benchmark.yaml` thay cho tải file HTTP qua Wi-Fi/`socat`.



