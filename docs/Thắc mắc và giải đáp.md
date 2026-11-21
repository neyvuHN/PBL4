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
