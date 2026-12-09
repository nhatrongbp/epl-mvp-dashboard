# MOTM Vote QA Lab

Công cụ nội bộ để **theo dõi poll Man of the Match (Monterosa)** và **tái hiện / kiểm chứng lỗ hổng bơm vote** đã báo cáo trong
[`BAO-CAO-LO-HONG-VOTE-MOTM.md`](BAO-CAO-LO-HONG-VOTE-MOTM.md).

> ⚠️ **Công cụ gửi vote thật lên server Monterosa.** Chỉ dùng trên poll test/staging hoặc khi có authorization rõ ràng. Với poll không được nhận diện là test, UI bắt buộc nhập lại `pollId` để xác nhận.

---

## 1. Chạy tool

Yêu cầu: Python 3.10+ và venv của repo đã được tạo.

```powershell
# từ thư mục gốc repo
.\vote\run.ps1
```

Hoặc chạy thủ công:

```powershell
venv\Scripts\pip install -r vote\requirements.txt
venv\Scripts\streamlit run vote\app.py --server.address 127.0.0.1 --server.port 8765
```

Mở `http://127.0.0.1:8765` (script `run.ps1` tự mở Edge). Tool chỉ bind localhost.

Tool cũng nằm trong app chính: chạy `venv\Scripts\streamlit run app.py` từ thư mục gốc repo rồi chọn **Vote Tool** ở sidebar (đường dẫn `/vote`).

Chạy test (parser + mock WebSocket cho vulnerable path, không gửi vote thật):

```powershell
venv\Scripts\python -m unittest discover -s vote\tests -v
```

Smoke test read-only (không gửi vote, chỉ quét + preflight):

```powershell
venv\Scripts\python vote\smoke_test.py
```

---

## 2. Tool lấy dữ liệu từ đâu?

```
listings.json ──► eventId, tên trận, start/end
history.json  ──► pollId, options, kết quả cuối (poll đã đóng)
WS /create/   ──► cấu hình poll + tên cầu thủ (kể cả event test bị rỗng history)
WS /p/        ──► pollId, start, duration, revision, element UUID
WS /fb/       ──► số vote live từng option
```

- **WS-first cho poll đang mở.** Có event (như test poll `485511`) mà `history.json` đã rỗng timeline nhưng server vẫn trả `/create/` và `/fb/`; tool vẫn hiển thị đủ 10 option.
- Poll đã đóng dùng `history.json` làm kết quả cuối.
- Một monitor WebSocket được giữ mở cho mỗi event đang mở. Monitor chỉ chạy khi có ít nhất một tab Vote Tool đang mở; rời sang Dashboard hoặc đóng tab cuối cùng sẽ dừng ngay, quay lại thì tự kết nối lại. Supervisor kiểm tra mỗi 15 giây: tự bật monitor cho poll `open`/`extra` và poll `scheduled` trong vòng 10 phút trước giờ mở, tự tắt sau khi event đóng thêm 60 giây (để kịp nhận `/fb/` cuối). Tối đa 20 monitor (`MOTM_MAX_MONITORS`).
- UI đọc state trong bộ nhớ và tự cập nhật mỗi 2 giây. Có thể **tạm dừng tự động làm mới** ở sidebar; monitor WS vẫn chạy và nút **Làm mới** sẽ hiển thị snapshot mới nhất.
- Có thể **Dừng tất cả monitor** ở sidebar để không còn WebSocket nền. Khi monitor tắt, nút trong tab Live đổi thành **Probe & làm mới**: mở WS probe một lần cho các poll open/extra đang hiển thị (read-only, không gửi vote) rồi cập nhật store.
- Server chỉ push `/fb/` khoảng 10–15 giây/lần, nên dữ liệu live không tươi hơn mức đó; UI cảnh báo nếu dữ liệu live cũ hơn 45 giây (`MOTM_STALE_AFTER_SECONDS`).
- Không cần đăng nhập Premier League.

### Trạng thái poll

| Trạng thái | Ý nghĩa |
|---|---|
| `SCHEDULED` | Chưa tới `start_at` |
| `OPEN` | Đang trong `start_at + duration` |
| `EXTRA TIME` | Đã qua giờ đóng nhưng còn trong `extra_time` (mặc định 120s) |
| `CLOSED` | Đã đóng, dùng kết quả history |

---

## 3. Chức năng

### Tab Live MOTM

- Danh sách poll đang mở / extra / mới đóng.
- Tự động làm mới 2 giây (tắt được ở sidebar), nút **Làm mới** để đọc lại snapshot trong bộ nhớ, và cảnh báo khi dữ liệu live quá cũ.
- Khi **monitor realtime đang tắt**, nút này đổi thành **Probe & làm mới** để lấy snapshot mới bằng một WS probe read-only cho các poll open/extra đang hiển thị.
- Mỗi poll hiển thị:
  - `eventId`, `pollId`, element UUID, revision
  - trạng thái + countdown
  - 10 option theo **thứ tự protocol**: tên cầu thủ, team, vị trí, votes, %
  - tổng votes/voters, nguồn dữ liệu (`Live WS` / `History CDN`)
- Nút **Chọn poll này** để đưa sang tab test.
- Thêm event thủ công bằng `eventId` (và `pollId` tùy chọn).

### Tab Tái hiện / Kiểm chứng

**Tái hiện**

- Chọn poll, option, số vote cần thêm, concurrency, delay.
- Mỗi vote = **1 WebSocket mới + UUID mới**, chờ frame `/fb/` rồi gửi:
  ```
  p-<eventId>/v/<ts>/<pollId>|<option>:1|
  ```
  `pollId` là `enmasseId` (`data.id`) trong SDK; **không có element id trong
  body vote**. Frame cũ có thêm `1:` (ví dụ `|1:3:1|`) bị server đóng socket.
- Delta được đo từ frame `/fb/` broadcast **sau khi chờ tối đa
  `MOTM_VOTE_FEEDBACK_TIMEOUT` (mặc định 25s)** và một fresh subscription,
  không dựa vào việc “đã gửi là thành công”.
- Nếu server đóng socket ngay sau khi gửi vote (thường code `1005`/`1008`),
  kết quả là `INCONCLUSIVE` — frame bị reject hoặc anonymous path bị chặn,
  không phải `BLOCKED`/`FIXED`.
- Kết quả: `VULNERABLE` / `VULNERABLE (một phần)` / `BLOCKED` / `INCONCLUSIVE`.

**Kiểm chứng nhanh A–B**

- A: 1 vote mới.
- B: batch N vote mới (mặc định 10).
- Mỗi bước chờ tối đa 25s cho `/fb/` tổng hợp + fresh snapshot trước khi đo delta.
- Kỳ vọng trước fix: A +1, B +N.
- Kỳ vọng sau fix: A 0, B 0 và tất cả attempt đều được server chấp nhận (không bị đóng socket).
- Kết luận:
  - `FIXED`: gửi đủ A+B, option mục tiêu không tăng, không có option khác tăng bất thường, **và có baseline vulnerable cùng poll/option/frame format**.
  - `STILL VULNERABLE`: option mục tiêu tăng.
  - `PARTIAL`: chỉ một phần tăng (rate-limit một phần).
  - `INCONCLUSIVE`: auth/subscribe/gửi lỗi, poll không mở, server đóng socket sau vote, không lấy được fresh `/fb/`, hoặc option khác tăng (sai index hoặc vote organic).

> `FIXED` chỉ được trả khi **cùng poll/option/frame format từng được xác nhận vulnerable trước fix**. Tool tự ghi baseline trong session hiện tại khi một lần `Tái hiện` trả `VULNERABLE`; nếu chưa có baseline, A–B 0 delta sẽ là `INCONCLUSIVE`. Nếu poll đã bị disable/stop từ trước, 0 delta chỉ chứng minh “hiện tại không bơm được”, không chứng minh bản fix hoạt động.

**So sánh từng profile (compare campaign)**

- Mỗi profile được đo trong một **cell** riêng; baseline `t0-baseline` chạy
  control ở đầu và cuối campaign.
- Mỗi cell: đọc baseline `/fb/` → gửi K vote bằng profile đó → chờ `/fb/`
  tổng hợp + fresh snapshot → tính delta và verdict.
- Bảng kết quả gồm: profile, tier, số vote gửi/auth OK, delta, close codes,
  fresh `/fb/`, verdict.
- Verdict:
  - `DETECTED`: delta của profile thấp hơn control rõ rệt (ví dụ 0/K trong khi
    control +K).
  - `NOT_DETECTED`: delta xấp xỉ control / số vote gửi.
  - `PARTIAL`: chỉ một phần vote được cộng.
  - `INCONCLUSIVE`: control không tăng, thiếu fresh `/fb/`, có attempt lỗi,
    hoặc option khác tăng bất thường.
- Tổng vote = K × số cell (profile + control đầu/cuối), vẫn giới hạn
  100 vote/job. Đặt K mặc định bằng `MOTM_COMPARE_VOTES` (mặc định 3).
- Có nút tải **JSONL audit** và **CSV bảng compare** để gửi backend đối chiếu
  theo `run_id` / `session_id`.

**Lưu ý thứ tự option**

- Tool hiển thị option theo thứ tự protocol trong `/create/` hoặc `history` (thường grouped theo đội).
- Grid trên widget có thể xếp xen kẽ đội, nên thứ tự hiển thị có thể khác.
- Trước khi batch, nên chạy **1 vote** và kiểm tra đúng cầu thủ / đúng option tăng.

### Tab Edge & Logs

- Quét tab Edge đang mở để lấy `eventId` từ iframe widget (`?e=...`).
- Nếu Edge chưa bật remote debugging, tool có nút mở một cửa sổ Edge riêng với profile `vote/.edge-profile`.
- Không cần Edge cho chức năng chính.
- Audit log JSONL được ghi vào `vote/logs/`, có nút tải về.

---

## 4. An toàn

- Bind `127.0.0.1`, không public.
- Không auto-run; mỗi lúc chỉ một job.
- Cap mặc định: 100 vote/job, 10 concurrency, delay tối thiểu 50ms.
  - Override: `MOTM_MAX_VOTES`, `MOTM_MAX_CONCURRENCY`.
  - Hard cap: 500 vote, 20 concurrency.
- Monitor realtime: chỉ chạy khi có ít nhất một tab Vote Tool đang mở; rời trang/đóng tab cuối cùng sẽ dừng monitor ngay (vote job đang chạy vẫn tiếp tục). Tối đa 20 event (`MOTM_MAX_MONITORS`), supervisor 15 giây (`MOTM_MONITOR_SYNC_SECONDS`), warmup 10 phút (`MOTM_MONITOR_WARMUP_MINUTES`), giữ socket thêm 60 giây sau khi đóng (`MOTM_MONITOR_STOP_GRACE_SECONDS`). Nút **Dừng tất cả monitor** tắt toàn bộ monitor nền.
- Poll không phải test: phải nhập lại `pollId` + tick xác nhận.
- Audit log ghi event, poll, option, session id, frame vote, delta, lỗi.
- Không lưu cookie/token; tool chỉ dùng anonymous session UUID.

---

## 5. Kiểm chứng sau fix — quy trình khuyến nghị

1. **Trước fix**, chạy Tái hiện 3–5 vote trên poll test đã biết là vulnerable; lưu log (kỳ vọng delta > 0). Tool tự ghi baseline vulnerable trong session hiện tại cho poll/option/frame format.
2. Backend deploy fix.
3. Giữ nguyên poll test đó (hoặc poll test mới có cùng cấu hình), chạy **Kiểm chứng nhanh A–B**.
4. Đọc kết quả:
   - `FIXED` + tất cả attempt được chấp nhận + có baseline → anonymous fresh-session không còn bơm được.
   - `PARTIAL` → còn một phần; kiểm tra rate-limit/queue.
   - `INCONCLUSIVE` → cần kiểm tra frame, auth/subscribe, fresh `/fb/`, baseline hoặc poll đã bị đóng.
5. Đính kèm audit JSONL vào ticket.

Nếu backend chuyển sang yêu cầu login/token, tool anonymous sẽ không lấy được token; preflight sẽ báo lỗi rõ ràng. Khi đó kết luận là **anonymous vote path đã bị chặn**, nhưng chưa kiểm chứng được vote có auth.

---

## 6. Hiện trạng test poll (2026-12-06)

- Event `e10d4851-47e9-4ac3-bcb3-199b84cd28f2`, poll `485511`
  (Tottenham Hotspur v Everton), 10 option.
- `history.json` đã rỗng timeline; WS vẫn trả `/create/`, `/p/`, `/fb/`.
- Poll **vẫn nhận vote** bằng session mới. Frame đúng hiện tại:
  `p-e10d4851-.../v/<ts>/485511|3:1|` (không có element id).
- Lần chạy trước báo `BLOCKED`/`FIXED` là **false negative** do:
  - tool gửi frame cũ `.../485511|1:3:1|` → server đóng `1005`, không cộng;
  - `wait_stable` cũ trả về sau ~1.5s, trong khi server chỉ push `/fb/`
    sau ~10–13s.
- Tại thời điểm cập nhật, poll có total **31** (option 3 = 24) sau các lần
  kiểm chứng. Reset poll nếu cần baseline sạch.

---

## 7. Cấu trúc

```
vote/
  app.py             Streamlit UI
  config.py          endpoint, caps, timeout
  monterosa.py       parser /auth /create /p /fb, WS helpers
  discovery.py       listings + history + live probe, status
  state.py           shared poll store + monitor registry
  monitor.py         monitor thread mỗi event + supervisor vòng đời
  attack.py          observer, vote job, quick verify A–B, log
  edge.py            Edge debug launcher + CDP tab scan
  tests/             unit test parser + monitor lifecycle
  logs/              audit JSONL (gitignored)
  run.ps1            one-command launcher
```

---

## 8. Troubleshooting

| Triệu chứng | Kiểm tra |
|---|---|
| Không thấy poll mới | Bấm **Quét lại**; event thường chỉ mở ~20 phút sau trận |
| Số live không tự nhảy | Kiểm tra toggle **Tự động làm mới**, cột **Theo dõi** trên poll card, và có đang đạt `MOTM_MAX_MONITORS` không; bấm **Làm mới** hoặc **Quét lại**. |
| Muốn không có traffic nền | Rời Vote Tool hoặc đóng tab cuối cùng: monitor tự dừng ngay. Có thể bấm **Dừng tất cả monitor** và tắt **Tự động làm mới**; khi cần dữ liệu bấm **Probe & làm mới** (một WS probe read-only) hoặc **Quét lại**. |
| Poll test 485511 không tăng vote | Kiểm tra frame: server hiện nhận `pollId\|option:count\|`, **không** nhận `\|1:option:count\|`. Nếu socket đóng ngay sau vote, frame bị reject. Nếu không đóng, chờ 15–25s + fresh snapshot trước khi kết luận. |
| `no_auth` / `no_feedback` | Mạng/proxy chặn WSS; thử tắt VPN/proxy hoặc kiểm tra `wss://edgeservers-nlb-europe.monterosa.cloud:443/ws` |
| Ticket hiển thị `INCONCLUSIVE` dù delta 0 | Có attempt lỗi hoặc option khác tăng; xem log |
| Edge scan không thấy tab | Edge phải chạy với `--remote-debugging-port=9222`; dùng nút **Mở Edge test** |
| Widget không mở | `WIDGET_BASE` có thể đã đổi version; set env `MOTM_WIDGET_BASE` |
