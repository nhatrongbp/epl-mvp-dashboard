# Kế hoạch triển khai: Client Diversity & Detection Lab (MOTM Vote)

| | |
|---|---|
| **Ngày lập** | 2026-12-06 |
| **Trạng thái** | Phase 0–6 hoàn tất (2026-12-06); Phase 7 là bước tiếp theo |
| **Mục tiêu** | Mở rộng tab **Tái hiện / Kiểm chứng** để bơm vote bằng nhiều loại client (T0/T1/T2), phục vụ kiểm tra backend có phát hiện hành vi bơm vote hay không |
| **Poll test** | `485511` (event `e10d4851-47e9-4ac3-bcb3-199b84cd28f2`) — poll test, được phép dùng thoải mái |
| **Giới hạn giữ nguyên** | 100 vote/job; 10 concurrency; delay tối thiểu 50ms; hard cap 500 vote / 20 concurrency |
| **Tài liệu liên quan** | [`BAO-CAO-LO-HONG-VOTE-MOTM.md`](BAO-CAO-LO-HONG-VOTE-MOTM.md), [`README.md`](README.md) |

> Tài liệu này là nguồn tham chiếu cho thứ tự triển khai. Mỗi phase phải đạt **điều kiện hoàn thành** và giữ tool chạy được ở chế độ mặc định trước khi sang phase kế tiếp.

---

## 1. Mục tiêu và phạm vi

### 1.1 Mục tiêu

1. Giữ nguyên khả năng hiện tại: chọn poll, chọn option, bơm N vote, đo delta qua `/fb/`, kết luận `VULNERABLE` / `BLOCKED` / `INCONCLUSIVE`.
2. Thêm **client diversity** ngay trong tab **Tái hiện / Kiểm chứng**:
   - **T0 — Protocol**: UA/OS/browser claim, SDK version, Origin, header bổ sung, timing, session UUID, proxy.
   - **T1 — TLS/HTTP fingerprint**: JA3/JA4, HTTP/2, thứ tự header, cookie/header giống Chrome/Safari/Firefox/iOS bằng `curl_cffi`.
   - **T2 — Browser thật**: Playwright với Chrome/Edge/Firefox/WebKit, device descriptor, TLS + JS + UA thật.
3. Thêm chế độ **so sánh từng profile**: mỗi profile một cell, đo delta riêng, so với control để kết luận backend có xử lý khác nhau không.
4. Ghi log đủ để backend đối chiếu sau này: `run_id`, `session_id`, `profile_id`, UA/Origin gửi đi, proxy label, close code, timestamp.
5. Không tăng volume/giới hạn hiện tại.

### 1.2 Không nằm trong phạm vi

- Không giả MAC address (không thể qua Internet).
- Không spoof source IP ở tầng TCP; IP diversity chỉ qua proxy/VPN thật.
- Không tự động vượt qua cơ chế xác thực tài khoản nếu backend chuyển sang yêu cầu login/token.
- Chưa làm mode click UI widget thật (T2 hiện dùng browser + JS WebSocket). Có thể bổ sung sau nếu cần test hành vi UI/SDK.
- Không thay đổi kiến trúc monitor/discovery hiện tại.

### 1.3 Ràng buộc an toàn

- Chỉ chạy trên poll test/staging hoặc poll có authorization rõ ràng. Poll `485511` là poll test.
- UI vẫn bind `127.0.0.1`; không public.
- Không log proxy credentials, cookie, token.
- Giữ nguyên caps trong `vote/config.py`:
  - `MAX_VOTES_PER_JOB = 100`
  - `MAX_CONCURRENCY = 10`
  - `MIN_DELAY_MS = 50`
  - `MAX_VOTES_HARD = 500`
  - `MAX_CONCURRENCY_HARD = 20`
- T2 có thêm semaphore tài nguyên nội bộ (mặc định 2 browser context) để tránh OOM; **không** dùng để vượt caps của tool.

---

## 2. Hiện trạng và bằng chứng

### 2.1 Những gì backend có thể thấy hiện tại

| Tín hiệu | Backend thấy? | Ghi chú |
|---|---|---|
| IP/port nguồn, ASN/geo | ✅ | Danh tính mạng thật duy nhất |
| TLS fingerprint (JA3/JA4), ALPN | ✅ | `websockets` Python dùng OpenSSL, khác browser thật |
| HTTP upgrade headers + thứ tự | ✅ | Hiện gửi `User-Agent: Python/3.12 websockets/16.1.1` |
| `Origin` | ✅ | Tool đang gửi `https://apps.monterosa.cloud` |
| UA + SDK version trong auth frame | ✅ | Client tự khai: `enmassejs-23.2.1,<UA>,lvis-24.2.0` |
| Session UUID | ✅ | Client tự sinh, đổi mỗi connection |
| Rate/concurrency/thời lượng socket/close code | ✅ | Suy ra từ log kết nối |
| Cookie/account/device attestation | ❌ | Tool không gửi; widget chưa thấy cơ chế này |
| OS/browser/device thật | ❌ | Chỉ suy đoán từ UA + TLS + header |
| MAC address | ❌ | Không thể qua Internet |

### 2.2 Điểm lệch quan trọng

Handshake hiện tại gửi UA Python, còn auth frame khai UA Edge/Chrome:

```text
User-Agent: Python/3.12 websockets/16.1.1
...|8|enmassejs-23.2.1,Mozilla/5.0...Edg/158...,lvis-24.2.0
```

Đây là tín hiệu mismatch dễ phát hiện nhất. Phase 2 đã thêm profile T0 để sửa mismatch; Phase 3/7 xử lý fingerprint sâu hơn.

### 2.3 Quan sát từ log

- Các attempt trong `vote/logs/*.jsonl` đều `auth_ok: true`, vote được cộng.
- Cùng IP, cùng UA, ~20 vote/25 giây vẫn được chấp nhận trên poll test.
- Kết luận: chưa thấy rate-limit đồng bộ theo IP/UA ở mức đó; **chưa thể kết luận** backend không ghi log/flag/chặn offline.

### 2.4 Hạn chế đo lường

Tool chỉ đo được vote có được cộng hay không. Nếu backend **âm thầm bỏ vote** (shadow-drop) hoặc chỉ **flag để review**, tool không phân biệt được với việc vote bị trễ/không cộng. Vì vậy log phải có `run_id` + `session_id` để backend đối chiếu khi họ sẵn sàng.

---

## 3. Nguyên tắc thiết kế

1. **Không phá vỡ hành vi cũ**: mặc định vẫn là single profile `t0-baseline`, A–B vẫn dùng baseline profile.
2. **UA trong auth frame lấy từ transport thật**, không lấy từ config riêng:
   - T0: UA của profile.
   - T1: UA mặc định của `curl_cffi` session.
   - T2: `navigator.userAgent` của page.
3. **CountObserver luôn direct, baseline, không proxy** — chỉ đọc `/fb/`, đảm bảo vẫn đo được count khi IP vote bị chặn.
4. **Mỗi thay đổi có test**: unit test không network; integration test có đánh dấu skip nếu thiếu browser/proxy.
5. **Log là nguồn sự thật**: mọi cell/attempt ghi đủ metadata, không ghi secret.
6. **Phase nào cũng phải chạy được**: sau mỗi phase, tool vẫn mở UI, quét poll, chạy 1 vote baseline.

---

## 4. Kiến trúc mục tiêu

```text
VoteJob
  ├─ ProfilePool          chọn profile cho từng attempt / từng cell
  │    ├─ T0 raw          websockets
  │    ├─ T1 curl         curl_cffi WebSocket
  │    └─ T2 browser      Playwright Chrome/Edge/Firefox/WebKit
  ├─ TransportFactory     interface send/recv/close thống nhất
  ├─ ProxyPool            HTTP/SOCKS5, gán theo profile hoặc theo attempt
  ├─ CountObserver        direct baseline, đọc /fb/
  └─ Audit logger         JSONL + run_id/session_id/profile metadata
```

### 4.1 Module mới

| Module | Trách nhiệm |
|---|---|
| `vote/profiles.py` | Dataclass `ClientProfile`, registry mặc định, load JSON override, validate, kiểm tra availability |
| `vote/transport.py` | Interface transport; `RawTransport`, `CurlTransport`, `BrowserTransport`; `ProxyPool` |
| `vote/tests/test_profiles.py` | Validate profile, mapping tier/UA/SDK |
| `vote/tests/test_transport.py` | Transport interface, header/auth frame, proxy redaction |
| `vote/tests/test_profile_job.py` | Mix mode, per-profile compare, caps, log schema (mock transport) |

### 4.2 Module sửa

| Module | Thay đổi |
|---|---|
| `vote/config.py` | Đường dẫn profile/proxy, browser headless, timeout, timing; **không đổi caps** |
| `vote/monterosa.py` | `build_auth_frame` nhận enmasse/lvis; `connect_ws` nhận UA header, headers, proxy |
| `vote/attack.py` | `VoteJob` nhận profile pool/client mode; log metadata; per-cell measurement |
| `vote/app.py` | Khối "Client & network" trong tab Tái hiện/Kiểm chứng; bảng kết quả per-profile |
| `vote/requirements.txt` | Thêm `curl_cffi>=0.14`, `playwright>=1.50` |
| `vote/README.md` | Hướng dẫn cài browser, proxy format, cách đọc kết quả |

---

## 5. Client profiles

### 5.1 Schema

```text
ClientProfile:
  id, label, tier                 # raw | curl | browser
  ua, origin
  enmasse_client, lvis_client
  extra_headers                   # Accept-Language, Cache-Control, Pragma...
  tls_impersonate                 # chrome | safari | safari_ios | firefox...
  browser, device                 # chromium/edge/chrome/webkit/firefox + Playwright device
  proxy_group
  timing                          # jitter, vote delay, socket hold
  enabled
```

### 5.2 Bộ profile mặc định

| Tier | Profile ID | Mục đích |
|---|---|---|
| T0 | `t0-baseline` | Client hiện tại, cố ý giữ mismatch header/auth UA để làm control |
| T0 | `t0-chrome-win` | Chrome/Windows, header UA khớp auth UA |
| T0 | `t0-edge-win` | Edge/Windows |
| T0 | `t0-safari-macos` | Safari/macOS |
| T0 | `t0-safari-ios` | Safari/iOS |
| T0 | `t0-chrome-android` | Chrome/Android |
| T0 | `t0-firefox-win` | Firefox/Windows |
| T1 | `t1-chrome-win` | `curl_cffi` impersonate Chrome |
| T1 | `t1-edge-win` | `curl_cffi` impersonate Chrome (Edge cùng engine) |
| T1 | `t1-safari-macos` | `curl_cffi` impersonate Safari |
| T1 | `t1-safari-ios` | `curl_cffi` impersonate Safari iOS |
| T1 | `t1-firefox-win` | `curl_cffi` impersonate Firefox |
| T2 | `t2-edge-win` | Playwright system Edge |
| T2 | `t2-chrome-win` | Playwright system Chrome |
| T2 | `t2-webkit-safari` | Playwright WebKit, Safari macOS |
| T2 | `t2-webkit-iphone` | Playwright WebKit + iPhone descriptor |
| T2 | `t2-firefox-win` | Playwright Firefox |

### 5.3 Quy tắc nhất quán

- T0: UA profile dùng cho **cả** handshake header và auth frame.
- T1: UA/header lấy từ chính `curl_cffi` session; không override UA lệch version.
- T2: UA lấy từ `navigator.userAgent`; origin lấy từ page thật.
- `enmasse_client`/`lvis_client` mặc định `enmassejs-23.2.1` / `lvis-24.2.0`; có thể override theo widget version khi có bằng chứng.
- Profile T2 chỉ enable khi browser tương ứng available.

---

## 6. Đo detection và verdict

### 6.1 Chế độ chạy

| Mode | Mô tả | Dùng cho |
|---|---|---|
| `single` | Một profile cho toàn job | Giữ hành vi cũ; A–B |
| `mix` | Round-robin profile cho từng attempt | Bơm vote đa dạng client, đo tổng delta |
| `compare` | Từng profile một cell, đo delta riêng | So sánh backend xử lý giữa các client |

### 6.2 Cách đo

- Control cell: `t0-baseline`, chạy đầu và cuối campaign.
- Mỗi cell:
  1. Ghi baseline từ observer.
  2. Gửi K vote bằng profile của cell.
  3. Chờ `/fb/` tổng hợp + fresh subscription (tối đa `VOTE_FEEDBACK_TIMEOUT`, mặc định 25s).
  4. Tính delta của option mục tiêu.
- Không dựa vào "đã gửi" làm bằng chứng.
- Nếu option khác tăng bất thường → ghi chú, có thể `INCONCLUSIVE`.

### 6.3 Verdict

| Verdict | Điều kiện |
|---|---|
| `DETECTED` | Delta của profile thấp hơn control rõ rệt (ví dụ 0/K trong khi control đạt K) |
| `NOT_DETECTED` | Delta xấp xỉ số vote gửi |
| `PARTIAL` | Một phần vote được cộng (rate-limit một phần) |
| `INCONCLUSIVE` | Control cũng 0 delta, poll đóng, lỗi auth/subscribe, không lấy được fresh `/fb/`, hoặc option khác tăng |

> Không thể chứng minh shadow-flag nếu không có log backend. Khi backend liên hệ, dùng `run_id`/`session_id` trong JSONL để đối chiếu.

---

## 7. Các phase triển khai

Thứ tự triển khai:

```text
Phase 0 → Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5 → Phase 6 → Phase 7 → Phase 8
```

---

### Phase 0 — Spike kỹ thuật và baseline

**Mục tiêu:** xác nhận T1/T2 khả thi trước khi cam kết kiến trúc; ghi lại ground truth của client thật.

**Việc cần làm**

1. Cài thử nghiệm (chưa đưa vào code):
   - `curl_cffi` trong venv.
   - `playwright` + Firefox/WebKit; Chrome/Edge dùng bản hệ thống.
2. Spike T1:
   - Mở WebSocket tới Monterosa bằng `curl_cffi.Session(impersonate="chrome")`.
   - Gửi auth/subscribe, chờ `/fb/`, gửi 1 vote trên poll `485511`.
   - Đo delta bằng fresh subscription.
   - Ghi lại API thực tế: `ws_connect`, `recv` timeout, close code, UA mặc định.
3. Spike T2:
   - Mở widget URL bằng Playwright Edge/Chrome.
   - `page.evaluate` mở WebSocket bằng JS của browser, gửi 1 vote.
   - Kiểm tra CSP; nếu chặn, thử `context.route` bỏ CSP header.
   - Cài Firefox/WebKit và lặp lại.
4. Capture ground truth (khuyến nghị):
   - Dùng CDP `Network.webSocketWillSendHandshakeRequest` trên widget thật để ghi header/order/cookie/UA/session.
   - Ghi lại vào phần phụ lục của tài liệu này (không commit dữ liệu nhạy cảm).
5. Ghi kết quả spike: cái gì hoạt động, cái gì không, fallback.

**File ảnh hưởng:** không sửa code production; chỉ ghi chú/tài liệu.

**Điều kiện hoàn thành**

- [x] T1 vote được 1 vote và delta > 0 trên `485511`.
- [x] T2 vote được 1 vote qua ít nhất Edge hoặc Chrome; delta > 0.
- [x] Xác nhận được cách nhận frame, timeout, close code của T1/T2.
- [x] Biết CSP có chặn WS không và fallback tương ứng.
- [x] Có danh sách browser/version thực tế trên máy.

**Kết quả spike (2026-12-06)**

- `curl_cffi 0.17.0`: WS auth/subscribe/`/fb/` hoạt động; vote option 10 được cộng (+1).
- `playwright 1.65.3`: Edge/Chrome hệ thống chạy; vote Edge option 9 (+1); Firefox 159 vote option 8 (+1).
- WebKit 27.2: WS thất bại `Sec-WebSocket-Extensions header is invalid` (close 1006); chưa dùng được cho T2.
- Widget page không chặn WS bằng CSP; `page.evaluate` mở được WebSocket từ origin `apps.monterosa.cloud`.
- Headless Chromium UA chứa `HeadlessChrome`; T2 phải override UA khi cần giống browser thật.
- Chi tiết ground-truth handshake và poll counts: xem mục 15.

**Rủi ro**

- `curl_cffi` WebSocket API khác kỳ vọng → fallback dùng raw/Playwright, hoặc wrapper riêng.
- Playwright tải Firefox/WebKit lâu/không ổn định → ưu tiên Edge/Chrome hệ thống, T2 Firefox/WebKit optional.
- CSP chặn `connect-src` → route bỏ CSP; nếu vẫn lỗi, ghi nhận giới hạn.

---

### Phase 1 — Foundation: profiles và config

**Mục tiêu:** có registry profile và cấu hình nền, chưa gửi vote qua transport mới.

**Việc cần làm**

1. Tạo `vote/profiles.py`:
   - Dataclass `ClientProfile`.
   - Registry mặc định T0/T1/T2.
   - `load_profiles(path)` đọc JSON override.
   - Validate: tier hợp lệ, field bắt buộc, UA không rỗng, browser/device hợp lệ.
   - `availability()` kiểm tra `curl_cffi`, `playwright`, browser channel/binary.
   - `profiles_for_tiers()` / `pick_profile()`.
2. Sửa `vote/config.py`:
   - `PROFILES_FILE`, `PROXIES_FILE`.
   - `BROWSER_HEADLESS`, `BROWSER_CONTEXTS` (mặc định 2, không vượt caps).
   - Timeout browser.
   - Cờ `REALISTIC_TIMING`.
   - **Không đổi** các cap hiện tại.
3. Test `test_profiles.py`:
   - Profile mặc định load được.
   - Profile thiếu field bị reject.
   - T1/T2 availability trả đúng khi thiếu dependency.
   - UA/Enmasse/Lvis mapping đúng.

**Điều kiện hoàn thành**

- [x] `python -c "import profiles; ..."` liệt kê đủ profile.
- [x] Unit test profile pass.
- [x] Không ảnh hưởng `discovery.py`, `monitor.py`, `smoke_test.py`.
- [x] UI hiện tại vẫn chạy như cũ.

**Kết quả Phase 1 (2026-12-06)**

- Đã thêm `vote/profiles.py` với 17 profile T0/T1/T2, validate, load override và availability.
- Đã thêm cấu hình vào `vote/config.py` (profiles/proxies file, browser, realistic timing, proxy flags); **không đổi caps**.
- Đã thêm `curl_cffi>=0.14`, `playwright>=1.50` vào `requirements.txt`.
- Đã thêm `profiles.local.json`, `proxies.txt` vào `vote/.gitignore`.
- `test_profiles.py`: 21 test pass; full suite: 43 test pass.
- Môi trường hiện tại: curl_cffi ✅, playwright ✅, Chrome/Edge/Firefox/WebKit đều available.

---

### Phase 2 — Transport abstraction + T0 raw

**Mục tiêu:** thống nhất interface transport; sửa mismatch UA header/auth frame; hỗ trợ proxy cho T0.

**Việc cần làm**

1. Tạo `vote/transport.py`:
   - Interface `open(profile) -> session` với `send`, `recv(timeout)`, `close`, context manager.
   - `RawTransport` dùng `websockets`:
     - `user_agent_header = profile.ua`
     - `additional_headers = profile.extra_headers`
     - `origin = profile.origin`
     - `proxy = profile.proxy` (hoặc `None`)
     - giữ `ping_interval`, `max_size` như hiện tại.
2. Sửa `vote/monterosa.py`:
   - `build_auth_frame(session_id, user_agent=None, enmasse_client=None, lvis_client=None)`.
   - `connect_ws(..., user_agent_header=None, additional_headers=None, proxy=None)`.
   - Giữ default cũ để monitor/discovery không đổi hành vi.
3. Test `test_transport.py`:
   - Auth frame chứa đúng UA/SDK.
   - Raw transport build đúng kwargs (mock `connect`).
   - Proxy `None` không đọc env ngoài ý muốn.
4. Integration:
   - 1 vote `t0-baseline`.
   - 1 vote `t0-chrome-win` (header UA khớp auth UA).
   - So sánh delta.

**Điều kiện hoàn thành**

- [x] `t0-baseline` vẫn vote được như trước.
- [x] `t0-chrome-win` gửi header UA và auth UA khớp nhau.
- [x] Log attempt ghi `ua_sent`, `origin_sent`.
- [x] Không regression parser/monitor tests.
- [x] Proxy direct hoạt động; proxy sai trả lỗi rõ ràng.

**Kết quả Phase 2 (2026-12-06)**

- Đã thêm `vote/transport.py`: `RawTransport`, `RawTransportSession`, `open_transport`; T1/T2 chưa triển khai nên factory báo `NotImplementedError`.
- Đã sửa `vote/monterosa.py`: `build_auth_frame` nhận enmasse/lvis; `connect_ws` nhận UA header/extra headers/proxy; `subscribe`/`fetch_feedback` nhận SDK version.
- Đã tích hợp raw transport vào `_vote_attempt` (single profile mặc định từ UA UI); attempt log có `profile_id`, `tier`, `ua_sent`, `origin_sent`, `enmasse_client`, `lvis_client`, `proxy_label`.
- Thêm `ClientProfile.handshake_ua`: `None` = dùng UA profile; `""` = dùng UA mặc định của thư viện. `t0-baseline` dùng `""` để giữ đúng mismatch control (Python header / Edge auth UA).
- Observer/fresh feedback giờ gửi header UA khớp auth UA và direct (không proxy).
- `test_transport.py`: 13 test; `test_job_mock.py`: 6 test; full suite: 57 test pass.
- Integration thật trên `485511`:
  - `t0-baseline` option 7: +1.
  - `t0-chrome-win` option 5: +1.
  - `VoteJob` với `t0-chrome-win` option 4: verdict `VULNERABLE`, +1.
  - Poll total `40 → 43`.
- Profile pool/UI đa dạng vẫn ở Phase 4; Phase 2 chỉ dùng một profile cho mỗi job.

**Ghi chú:** T0 không kiểm soát được thứ tự header; T1 mới xử lý được. `t0-baseline` (mismatch cố ý) sẽ dùng làm control khi có UI chọn profile ở Phase 4.

---

### Phase 3 — T1: curl_cffi transport

**Mục tiêu:** thêm client có TLS/HTTP fingerprint giống browser thật.

**Việc cần làm**

1. Thêm `curl_cffi>=0.14` vào `requirements.txt`.
2. `CurlTransport`:
   - `Session(impersonate=profile.tls_impersonate, proxies=...)`.
   - `ws_connect(url, headers=profile.extra_headers, origin=profile.origin)`.
   - Wrapper `recv(timeout)` thống nhất với T0.
   - Lấy UA thực tế từ session/headers để build auth frame.
   - Map lỗi timeout/close.
3. Profile T1:
   - Map `tls_impersonate` theo preset có sẵn; fallback theo family (`chrome`, `safari`, `firefox`).
   - Không hardcode version không tồn tại; kiểm tra runtime.
4. Test:
   - Unit test với mock session/ws.
   - Integration 1 vote `t1-chrome-win`, đo delta.
   - (Khuyến nghị) kiểm tra JA3/JA4 qua `tls.browserleaks.com` để xác nhận fingerprint Chrome.

**Điều kiện hoàn thành**

- [x] 1 vote T1 Chrome được cộng trên `485511`.
- [x] UA auth frame = UA transport gửi đi.
- [x] Timeout/close code được log.
- [x] Không ảnh hưởng T0/monitor.
- [x] Nếu `curl_cffi` không khả dụng, profile T1 bị disable với thông báo rõ.

**Kết quả Phase 3 (2026-12-06)**

- `vote/transport.py`: thêm `CurlTransport`/`CurlTransportSession`; gửi frame bằng `CurlWsFlag.TEXT`; map `WebSocketTimeout` → `TimeoutError`; log được `close_code`/`close_reason`.
- UA thật lấy bằng loopback echo (preset `curl_cffi` áp default header trong libcurl, `Session.headers` rỗng) và cache theo preset; không hardcode version.
- `vote/profiles.py`: `resolve_curl_impersonate()` alias/preset → preset cài đặt thực tế, fallback cùng browser family; `profile_availability()` disable T1 nếu preset không hợp lệ.
- `vote/attack.py`: attempt log thêm `tls_impersonate`, `browser`, `close_code`, `close_reason`; giữ nguyên caps.
- Test: 70 pass (thêm 13 test, trong đó có handshake T1 thật với local WebSocket server).
- Integration thật trên `485511`, option 4, profile `t1-chrome-win`: delta `+1`, poll total `43 → 44`, UA Chrome `152.0.0.0`, close `1000`, verdict `VULNERABLE`; log `20261206-131000-e10d4851-485511.jsonl`.

---

### Phase 4 — Tích hợp VoteJob (mix mode) + UI

**Mục tiêu:** bơm vote với nhiều profile ngay trong tab hiện tại; giữ A–B nguyên semantics.

**Việc cần làm**

1. `VoteJob`:
   - Nhận `profiles`, `client_mode` (`single`/`mix`), `proxy_pool`, `realistic_timing`.
   - Chọn profile atomically cho mỗi attempt (round-robin hoặc random có seed).
   - `_vote_attempt` dùng `TransportFactory` thay vì `monterosa.connect_ws()` trực tiếp.
   - Log `profile_id`, `tier`, `transport`, `browser`, `tls_impersonate`, `ua_sent`, `origin_sent`, `proxy_label`, `close_code`.
   - Giữ `CountObserver`/`fetch_feedback` direct baseline.
   - A–B luôn dùng `t0-baseline` (hoặc profile baseline được chọn), không mix.
2. UI trong `vote/app.py` (tab Tái hiện/Kiểm chứng, khoảng dòng 1025):
   - Khối **Client & network**:
     - Radio `Một profile` / `Trộn profile` / `So sánh từng profile` (mode so sánh sẽ hoàn thiện ở Phase 6).
     - Multiselect profile kèm tier + availability.
     - Custom UA cho `t0-baseline` (giữ ô hiện tại, chỉ hiện khi chọn custom).
     - Checkbox proxy pool + đường dẫn + chế độ gán (Phase 5).
     - Checkbox timing thực tế (Phase 6/8).
   - Bảng attempt thêm cột profile/tier/proxy/close code.
   - Hiển thị caps hiện tại; cảnh báo nếu tổng vượt.
3. Test `test_profile_job.py`:
   - Mix 2 profile × 2 vote = 4 attempt, profile round-robin đúng.
   - Attempt log có metadata.
   - Caps không đổi; vượt cap bị reject.
   - A–B vẫn dùng baseline.

**Điều kiện hoàn thành**

- [x] Chạy 1 job mix 10 vote, tất cả attempt có `profile_id` khác nhau theo lựa chọn.
- [x] Delta tổng > 0 trên poll test.
- [x] Single profile mặc định giữ nguyên hành vi cũ.
- [x] A–B vẫn cho kết quả như trước.
- [x] UI không vỡ layout; tool vẫn bind localhost.

**Kết quả Phase 4 (2026-12-06)**

- `vote/attack.py`:
  - `VoteJob` nhận `client_profiles`, `client_mode` (`single`/`mix`), `realistic_timing`; `proxy_pool` báo NotImplemented (Phase 5).
  - Mix chọn profile round-robin theo `attempt_index` (deterministic, không cần cursor chia sẻ); single mode chỉ dùng profile đầu.
  - UI mặc định `t0-baseline`; `VoteJob` không truyền profile vẫn tạo `job-default` như cũ để không phá API/tests.
  - A–B luôn dùng `t0-baseline` (hoặc baseline trong danh sách) qua `verify_profile`.
  - `_vote_attempt` nhận profile cụ thể, dùng `transport.open_transport`; log đủ `profile_id`, `tier`, `transport`, `browser`, `tls_impersonate`, `ua_sent`, `origin_sent`, `proxy_label`, `close_code`.
  - Caps được enforce: quá `MAX_VOTES_PER_JOB` hoặc tổng A+B vượt cap → reject; concurrency/delay vẫn clamp như cũ.
  - `_wait_final_snapshot(expected_delta)` + `wait_for_target(min_delta)` chờ đủ delta kỳ vọng (tối đa timeout) thay vì kết luận ngay ở lần tăng đầu tiên; sửa lỗi mix 10 vote ban đầu chỉ thấy +4 dù server cộng đủ 10 sau đó.
- `vote/app.py`:
  - Khối **Client & network**: radio `Một profile` / `Trộn profile` / `So sánh từng profile (Phase 6)`, selectbox/multiselect profile kèm tier + availability.
  - Custom UA chỉ hiện cho `t0-baseline`; T2 hiển thị "Phase 7", T1 thiếu curl hiển thị lý do.
  - Proxy/timing controls hiển thị disabled cho Phase 5/6; compare mode disable chạy.
  - Bảng attempt thêm cột profile/tier/proxy; caption hiển thị client mode, profiles, A–B control, caps.
  - Kiểm tra headless bằng Streamlit `AppTest`: không exception; mix multiselect hiển thị đủ 12 profile T0/T1.
- `vote/tests/test_profile_job.py`: 9 test cho round-robin, single mode, A–B baseline, caps, metadata, T2 reject và chờ đủ delta kỳ vọng.

Kiểm chứng:

```text
test_profile_job.py           -> 9 OK
toàn bộ test suite            -> 79 OK
AppTest vote/app.py           -> không exception
```

Integration mix trên `485511`:

- Profiles: `t0-baseline`, `t0-chrome-win`, `t1-chrome-win`; 10 vote, concurrency 3.
- Thứ tự profile: baseline, chrome, t1-chrome lặp lại; đủ 10 attempt.
- Delta option 6: `+10`; poll total `57 → 67`; verdict `VULNERABLE`.
- Close code: T0 raw có `1005` (server EOF sau vote), T1 `1000`; không có attempt lỗi auth.
- Log `20261206-133157-e10d4851-485511.jsonl` có `client_mode`, `client_profiles`, `profile_id`, `tier`, `tls_impersonate`, UA/Origin, close code.
- Kiểm chứng bổ sung sau fix chờ delta: mix 3 profile × 3 vote → `+3`, total `54 → 57`, verdict `VULNERABLE`.

---

### Phase 5 — Proxy pool

**Mục tiêu:** đa dạng IP theo profile/attempt; đo ảnh hưởng của IP tới detection.

**Việc cần làm**

1. `ProxyPool` trong `transport.py`:
   - Parse `vote/proxies.txt`: HTTP/HTTPS/SOCKS5, user/pass, comment.
   - Chế độ: `direct`, `per_profile`, `per_attempt`.
   - Health check optional (`MOTM_PROXY_CHECK=1`).
   - `proxy_label` an toàn (host:port), không lộ credential.
2. Tích hợp:
   - T0: `connect(proxy=...)`.
   - T1: `Session(proxies=...)`.
   - T2: `browser.new_context(proxy=...)` (Phase 7).
   - Nếu proxy lỗi: fail rõ ràng, không âm thầm fallback direct (trừ khi bật `allow_direct_fallback`).
3. UI:
   - Checkbox dùng proxy, path, chế độ gán, số proxy loaded.
   - Cảnh báo nếu file không tồn tại/rỗng.
4. Test:
   - Parse đúng các format.
   - Gán round-robin theo profile/attempt.
   - Redaction không lộ password.
5. Integration:
   - Direct (control).
   - Nếu có 2 proxy: 2 vote qua 2 proxy, delta > 0; log label đúng.

**Điều kiện hoàn thành**

- [x] Không có proxy → tool chạy direct như cũ.
- [x] Có proxy → log `proxy_label`, không có credential.
- [x] Proxy chết → attempt `error` rõ ràng, không crash job.
- [x] Không vượt caps hiện tại.

**Kết quả Phase 5 (2026-12-06)**

- `vote/transport.py`:
  - `ProxyEntry` + `parse_proxy_line`: HTTP/HTTPS/SOCKS5/SOCKS5H, user/pass, `host:port`, `user:pass@host:port`, `host:port:user:pass`; dòng `#`/`;` là comment.
  - `ProxyPool`: mode `direct` / `per_profile` / `per_attempt`, `from_file`, `select`, `labels`, `public_entries`, `redact`, TCP `check`.
  - Log/UI chỉ dùng label `host:port`; credential bị redact cả trong error, health check và `repr`.
  - Thêm `python-socks[asyncio]>=2.5` vào requirements để T0 dùng được SOCKS5.
- `vote/attack.py`:
  - `VoteJob` nhận `proxy_pool`; chọn proxy theo attempt (per_attempt) hoặc profile (per_profile).
  - Attempt log thêm `proxy_label`, `proxy_scheme`, `proxy_has_auth`, `proxy_attempted_label`, `proxy_fallback`.
  - `job_start` log `proxy_mode`, `proxy_count`, `proxy_labels`, `allow_direct_fallback`.
  - Proxy lỗi → attempt `error`, job vẫn hoàn tất; chỉ fallback direct khi `MOTM_ALLOW_DIRECT_FALLBACK=1`, có log `proxy_fallback` + lý do đã redact.
  - `MOTM_PROXY_CHECK=1` chạy TCP health check đầu job và log `proxy_check`; observer/fresh `/fb/` vẫn direct.
- `vote/app.py`: checkbox proxy, đường dẫn file, mode, số proxy đã nạp; cảnh báo file thiếu/rỗng/lỗi; bảng attempt có cột fallback; caption hiển thị proxy mode/count.
- `vote/tests/test_transport.py`: 7 test ProxyPool (parse, comment, file thiếu/rỗng, redaction, selection, health check).
- `vote/tests/test_profile_job.py`: 7 test proxy job (round-robin, per_profile, fallback, proxy chết, job_start log, direct, type validation).
- Caps vote/concurrency/delay không đổi.

Kiểm chứng:

```text
test_transport.py             -> 29 OK
test_profile_job.py           -> 16 OK
toàn bộ test suite            -> 93 OK
AppTest vote/app.py           -> 0 exception; nạp 2 proxy OK
smoke_test.py                 -> 1 poll, preflight OK, total 67
```

Integration thật trên `485511` (2026-12-06):

- Dựng 2 HTTP CONNECT proxy local, file proxy có auth giả `user:secret` để kiểm tra redaction; mode `per_attempt`, `MOTM_PROXY_CHECK=1`.
- Direct control `t0-baseline`: 1 vote option 4 → delta `+1`, verdict `VULNERABLE`.
- Proxy mix `t0-chrome-win` + `t1-chrome-win`: 2 vote → delta `+2`; mỗi proxy nhận đúng 1 CONNECT tới `edgeservers-nlb-europe.monterosa.cloud:443`; log label `127.0.0.1:59741` / `127.0.0.1:59742`.
- Dead proxy `127.0.0.1:1`: attempt `ConnectionRefusedError`, job `done`, `sent=0`, `errors=1`, verdict `INCONCLUSIVE`; không crash.
- Log `20261206-134726-e10d4851-485511.jsonl` có `proxy_check` OK cho 2 proxy và đủ metadata; toàn bộ log integration **không chứa** chuỗi `secret`.
- Poll total `67 → 70`.

**Ghi chú:** Health check chỉ là TCP reachability; proxy có thể mở TCP nhưng vẫn chặn WSS (attempt log sẽ thể hiện). Chưa có proxy thật/SOCKS5 ngoài Internet trong môi trường test; T0 SOCKS5 sẵn sàng khi `python-socks[asyncio]` được cài theo requirements.

---

### Phase 6 — Per-profile compare (detection cells)

**Mục tiêu:** đo và so sánh tỷ lệ vote được cộng giữa các profile, có control.

**Việc cần làm**

1. `VoteJob` mode `compare`:
   - Chia cell theo profile.
   - Mỗi cell chạy K vote (mặc định 3–5; tổng ≤ 100).
   - Control `t0-baseline` chạy đầu và cuối.
   - Mỗi cell: baseline → K vote → chờ `/fb/` + fresh → delta → verdict.
   - Log `cell_start`/`cell_result`.
2. UI:
   - Số vote mỗi profile.
   - Bảng kết quả: `Profile | Tier | Sent | Auth OK | Delta | Close codes | Verdict`.
   - Tổng hợp campaign: control delta, profile nào bị giảm, ghi chú.
   - Nút export JSONL/CSV (dùng log hiện có + bảng tổng hợp).
3. Test:
   - Mock observer/transport: 3 profile × 2 vote, delta giả lập 2/2/0 → verdict `NOT_DETECTED`/`NOT_DETECTED`/`DETECTED`.
   - Control 0 → `INCONCLUSIVE`.
   - Caps/tổng vote validation.
4. Integration:
   - Chạy 3 profile × 3 vote trên `485511` (ví dụ baseline, t1-chrome, t2-edge khi có).
   - Đối chiếu log.

**Điều kiện hoàn thành**

- [x] Bảng per-profile hiển thị đúng.
- [x] Verdict đúng logic control.
- [x] Tổng vote không vượt 100; concurrency/delay không đổi.
- [x] Log có `run_id`, `profile_id`, `session_id`, delta, close code.
- [x] Export được file để gửi backend.

**Kết quả Phase 6 (2026-12-06)**

Đã thêm/sửa:

- `vote/attack.py`:
  - `client_mode` nhận thêm `compare`; `compare_votes` (K vote/profile, mặc định 3, lấy từ `MOTM_COMPARE_VOTES`).
  - `build_compare_plan()`: control `t0-baseline` chạy đầu + cuối; nếu baseline nằm trong danh sách chọn thì bỏ khỏi middle để không chạy 3 lần.
  - `_run_compare()`: từng cell tuần tự — baseline → K vote (forced profile) → chờ `/fb/` tổng hợp + fresh snapshot → delta → verdict; log `cell_start`/`cell_result`.
  - `_cell_verdict()`: `DETECTED` khi profile 0 delta còn control tăng; `NOT_DETECTED` khi delta tương đương control; `PARTIAL` khi chỉ một phần; `INCONCLUSIVE` khi control 0, thiếu fresh `/fb/`, có lỗi, hoặc option khác tăng.
  - `_decide_compare()`: tổng hợp campaign, kiểm tra control đầu/cuối; campaign `DETECTED` nếu có ít nhất một profile bị giảm delta.
  - `run_id` được thêm vào `job_start`, `attempt`, `cell_start`, `cell_result`, final snapshot; cell result có `session_ids` để đối chiếu backend.
  - Caps giữ nguyên: tổng compare = K × số cell, validate ≤ 100; concurrency/delay vẫn clamp như cũ.
- `vote/app.py`:
  - Bật mode **So sánh từng profile**: multiselect profile, số vote mỗi profile, cảnh báo nếu chỉ chọn baseline hoặc vượt cap.
  - Bảng kết quả per-profile: `Profile | Tier | Cell | Sent | Auth OK | Delta | Δ total | Δ other | Close codes | Fresh | Verdict`.
  - Tổng hợp campaign: control delta đầu/cuối, profile bị giảm delta, profile partial, cell inconclusive; chi tiết từng cell.
  - Nút export **CSV bảng compare** + **JSONL audit**.
- `vote/config.py`: thêm `DEFAULT_COMPARE_VOTES` (env `MOTM_COMPARE_VOTES`, mặc định 3).
- `vote/tests/test_profile_job.py`: 4 test compare (3 profile × 2 vote → `NOT_DETECTED/NOT_DETECTED/DETECTED`, control 0 → `INCONCLUSIVE`, caps/validation, job_start metadata).
- `vote/tests/test_job_mock.py`: 1 test compare end-to-end với mock WebSocket server (4 cell, 4 vote, log đủ `run_id`/`session_id`/`close_code`).
- `vote/README.md`: mục compare campaign + verdict + export.

Kiểm chứng:

```text
test_profile_job.py           -> 20 OK (thêm 4 test compare)
test_job_mock.py              -> 7 OK (thêm 1 test compare)
toàn bộ test suite            -> 98 OK
AppTest vote/app.py           -> 0 exception; compare mode hiện 4 cell × 3 vote
smoke_test.py                 -> 1 poll, preflight OK, total 70
```

Integration thật trên `485511` (2026-12-06):

- Profiles đo: `t0-chrome-win`, `t0-edge-win`, `t1-chrome-win`; control `t0-baseline` đầu + cuối.
- 5 cell × 3 vote = 15 vote, concurrency 2, delay 200ms, option 2.
- Kết quả từng cell đều `+3`; auth OK 15/15; fresh `/fb/` OK; close code T0 `1005`, T1 `1000`.
- Campaign verdict `NOT_DETECTED` — cả 3 profile tăng tương đương control; chưa thấy backend xử lý khác client.
- Poll total `70 → 85`; counts `[10, 17, 24, 15, 4, 11, 1, 1, 1, 1]`.
- Log `20261206-143336-e10d4851-485511.jsonl` có đủ `run_id`, `profile_id`, `session_id`, delta, close code; không có credential.

---

### Phase 7 — T2: Playwright browser transport

**Mục tiêu:** thêm client là browser thật, có TLS/JS/UA/Client Hints thật.

**Việc cần làm**

1. Thêm `playwright>=1.50` vào `requirements.txt`; hướng dẫn:
   - `python -m playwright install firefox webkit`
   - Chrome/Edge dùng channel hệ thống, không cần tải Chromium.
2. `BrowserTransport` + `BrowserPool`:
   - Launch browser theo profile (channel `msedge`, `chrome`, hoặc bundled Firefox/WebKit).
   - Mỗi vote tạo context mới (incognito), device descriptor, proxy.
   - Mở `discovery.open_widget_url(event_id)` trên origin `apps.monterosa.cloud`.
   - `page.evaluate` JS:
     - Tạo session UUID bằng `crypto.randomUUID()`.
     - Mở WebSocket, gửi auth frame với `navigator.userAgent`, subscribe, chờ `/fb/`, gửi vote frame.
     - Trả về `auth_ok`, `vote_frame`, `close_code`, lỗi.
   - Nếu CSP chặn: `context.route` bỏ `Content-Security-Policy` cho document widget.
   - Semaphore giới hạn 2 browser context; cleanup browser/page trong `finally`.
3. UI:
   - Hiển thị trạng thái Playwright/browser.
   - Disable T2 profile nếu thiếu browser.
   - Cảnh báo T2 chậm hơn T0/T1.
4. Test:
   - Unit test builder JS/parse result (không cần browser).
   - Integration skip nếu thiếu Playwright/browser.
5. Integration:
   - 1 vote Edge, 1 vote Chrome, 1 vote Firefox, 1 vote WebKit (nếu có).
   - Kiểm tra UA auth frame = `navigator.userAgent`.

**Điều kiện hoàn thành**

- [ ] Ít nhất Edge/Chrome vote được, delta > 0.
- [ ] Firefox/WebKit vote được nếu đã cài; nếu không, skip rõ ràng.
- [ ] Không để lại process browser sau job.
- [ ] Log đủ `profile_id`, `browser`, `ua_sent`, `close_code`.
- [ ] Không vượt caps; browser context không quá 2.

---

### Phase 8 — Detection matrix, docs, hardening, handoff

**Mục tiêu:** đóng gói thành bộ test detection dùng được, tài liệu hóa, bàn giao backend.

**Việc cần làm**

1. Preset kịch bản trong UI:
   - **Mismatch header/auth UA**: `t0-baseline` vs `t0-chrome-win`.
   - **UA/OS diversity**: 6 profile T0 cùng IP.
   - **TLS fingerprint**: `t1-chrome-win` vs `t1-safari-macos` vs raw.
   - **Browser thật**: `t2-edge-win`, `t2-webkit-safari`, `t2-firefox-win`.
   - **IP diversity**: direct vs proxy `per_attempt`.
   - **Timing**: fast vs realistic.
2. Timing thực tế:
   - Jitter kết nối.
   - Delay đọc poll trước khi vote (1–5s).
   - Giữ socket sau vote (3–10s).
   - Không bật mặc định; có checkbox.
3. Docs:
   - `README.md`: mục "Client diversity (T0/T1/T2)", cài đặt, proxy format, cách đọc verdict, giới hạn.
   - Ghi chú shadow-detection và cách gửi log cho backend.
4. Hardening:
   - Rà soát timeout/retry, cleanup browser, proxy failure, job stop.
   - Đảm bảo không log secret.
   - Chạy full unit test + smoke test.
5. Demo/handoff:
   - Chạy matrix nhỏ trên `485511`: baseline, T0 Chrome, T1 Chrome, T2 Edge (nếu có), mỗi profile 3 vote.
   - Xuất JSONL + bảng tổng hợp.
   - Ghi lại kết quả mẫu (không commit dữ liệu nhạy cảm).

**Điều kiện hoàn thành**

- [ ] Tất cả unit test pass.
- [ ] Smoke test read-only pass.
- [ ] Matrix chạy end-to-end, có bảng verdict.
- [ ] README đầy đủ.
- [ ] Có file log mẫu + hướng dẫn đối chiếu backend.
- [ ] Không thay đổi caps hiện tại.

---

## 8. Tổng hợp file thay đổi theo phase

| File | Phase | Loại |
|---|---|---|
| `vote/profiles.py` | 1 | Mới |
| `vote/transport.py` | 2, 3, 5, 7 | Mới |
| `vote/tests/test_profiles.py` | 1 | Mới |
| `vote/tests/test_transport.py` | 2, 3, 5 | Mới |
| `vote/tests/test_profile_job.py` | 4, 5, 6 | Mới |
| `vote/config.py` | 1, 5, 7 | Sửa |
| `vote/monterosa.py` | 2 | Sửa |
| `vote/attack.py` | 4, 5, 6 | Sửa |
| `vote/app.py` | 4, 5, 6, 7, 8 | Sửa |
| `vote/requirements.txt` | 3, 5, 7 | Sửa |
| `vote/README.md` | 8 | Sửa |
| `vote/proxies.txt` | 5 | Mới (gitignore) |
| `vote/profiles.local.json` | 1 | Mới (gitignore, optional) |

---

## 9. Log schema và correlation

### 9.1 `job_start`

Thêm:

```json
{
  "run_id": "uuid",
  "client_mode": "single|mix|compare",
  "profiles": [
    {
      "id": "t1-chrome-win",
      "tier": "curl",
      "ua": "...",
      "origin": "https://apps.monterosa.cloud",
      "enmasse_client": "enmassejs-23.2.1",
      "lvis_client": "lvis-24.2.0",
      "tls_impersonate": "chrome",
      "browser": null,
      "proxy_label": "host:port"
    }
  ],
  "proxy_mode": "direct|per_profile|per_attempt",
  "proxy_count": 0,
  "realistic_timing": false
}
```

### 9.2 `attempt`

Thêm:

```json
{
  "run_id": "uuid",
  "profile_id": "t1-chrome-win",
  "tier": "curl",
  "transport": "curl",
  "browser": null,
  "tls_impersonate": "chrome",
  "ua_sent": "...",
  "origin_sent": "https://apps.monterosa.cloud",
  "proxy_label": "host:port",
  "session_id": "uuid",
  "close_code": 1005,
  "close_reason": "..."
}
```

### 9.3 `cell_result`

```json
{
  "run_id": "uuid",
  "cell_index": 2,
  "profile_id": "t1-chrome-win",
  "is_control": false,
  "control_phase": null,
  "requested": 3,
  "sent": 3,
  "auth_ok": 3,
  "session_ids": ["uuid-session-1", "uuid-session-2", "uuid-session-3"],
  "baseline": {"votes": []},
  "final": {"votes": []},
  "delta": {"target": 3, "total": 3, "other": 0},
  "close_codes": {"1000": 2, "1005": 1},
  "fresh_ok": true,
  "verdict": "NOT_DETECTED",
  "verdict_detail": "3/3 vote được cộng, tương đương control +3/3."
}
```

### 9.4 Quy tắc redaction

- Không log proxy username/password; chỉ `host:port`.
- Không log cookie/token.
- `session_id` là UUID client tự sinh, không phải secret tài khoản; được phép log để đối chiếu.
- Log path: `vote/logs/`, đã gitignore.

---

## 10. Cài đặt và kiểm thử

### 10.1 Cài đặt (khi triển khai)

```powershell
venv\Scripts\pip install -r vote\requirements.txt
venv\Scripts\python -m playwright install firefox webkit
```

- Chrome/Edge dùng bản hệ thống; không cần `playwright install chromium`.
- Nếu chỉ test T0/T1, có thể bỏ qua Playwright.

### 10.2 Lệnh kiểm thử

```powershell
# Unit test
venv\Scripts\python -m unittest discover -s vote\tests -v

# Smoke test read-only
venv\Scripts\python vote\smoke_test.py

# Chạy UI
.\vote\run.ps1
```

### 10.3 Integration test tối thiểu

1. Mở UI, chọn poll `485511`.
2. Preflight pass (auth + `/fb/`).
3. Chạy 1 vote `t0-baseline` → delta > 0.
4. Chạy 1 vote `t0-chrome-win` → delta > 0, header/auth UA khớp.
5. Chạy 1 vote `t1-chrome-win` → delta > 0.
6. Chạy 1 vote `t2-edge-win` → delta > 0.
7. Chạy compare 3 profile × 3 vote → có bảng verdict.
8. Kiểm tra `vote/logs/*.jsonl` có `run_id`/`profile_id`/`session_id`.

---

## 11. Giới hạn an toàn

- **Giữ nguyên**:
  - 100 vote/job
  - 10 concurrency
  - delay tối thiểu 50ms
  - hard cap 500 vote / 20 concurrency
- **T2 resource**: tối đa 2 browser context cùng lúc (semaphore nội bộ), không dùng để tăng cap.
- **Poll test**: mặc định `485511`; poll khác vẫn qua bước xác nhận như hiện tại.
- **Proxy**: chỉ dùng proxy do người vận hành cung cấp; không tự dò/tự mua.
- **Stop**: nút dừng job phải đóng browser/context và dừng attempt mới.
- **Log**: không chứa credential; audit JSONL là nguồn sự thật.
- **Không tự động retry** khi server đóng socket sau vote; ghi nhận `INCONCLUSIVE`/`DETECTED` theo logic hiện tại.
- **Không chạy song song nhiều job**; giữ ràng buộc một job tại một thời điểm.

---

## 12. Rủi ro và câu hỏi mở

| Rủi ro | Mức | Giảm thiểu |
|---|---|---|
| `curl_cffi` WS không tương thích Monterosa | Trung bình | Spike Phase 0; fallback raw/Playwright |
| Playwright Firefox/WebKit tải lâu hoặc lỗi | Trung bình | Ưu tiên Edge/Chrome hệ thống; T2 optional |
| CSP widget chặn WS từ page | Thấp–TB | Route bỏ CSP header; ghi nhận nếu không được |
| Browser context ngốn RAM | Trung bình | Semaphore 2; chạy compare tuần tự |
| Proxy chết/không ổn định | Trung bình | Health check; fail rõ ràng; direct control |
| Backend shadow-drop không quan sát được | Cao | Export `run_id`/`session_id`; đối chiếu log backend sau |
| Header order T0 không giống browser | Chắc chắn | Dùng T1 cho test fingerprint |
| T2 vẫn có `navigator.webdriver` | Thấp | Chỉ ảnh hưởng JS fingerprint; WS server không thấy; ghi chú |
| Poll test bị bẩn sau nhiều lần chạy | Thấp | Dùng delta theo cell; reset poll nếu cần baseline sạch |

**Câu hỏi mở**

1. Backend sẽ cung cấp log/query theo `run_id` hay time window? (họ nói sẽ liên hệ sau)
2. Có proxy pool sẵn không, hay chỉ direct?
3. Có cần mode T2 click UI widget thật không, hay JS WebSocket là đủ?
4. Có cần thêm profile cụ thể (version browser/OS) theo yêu cầu backend không?
5. Thời gian chấp nhận được cho một compare campaign? (mỗi cell chờ tối đa 25s)

---

## 13. Definition of Done

- [ ] T0/T1/T2 hoạt động trong tab **Tái hiện / Kiểm chứng**.
- [ ] Chọn single/mix/compare; profile multiselect; proxy; timing.
- [ ] Mỗi attempt log đủ `run_id`, `profile_id`, `session_id`, UA/Origin gửi đi, proxy label, close code.
- [ ] Compare mode có bảng delta/verdict per profile + control.
- [ ] T1 vote được thật; T2 vote được thật (ít nhất Edge/Chrome).
- [ ] Caps hiện tại không đổi.
- [ ] Unit test + smoke test pass.
- [ ] README cập nhật; có hướng dẫn gửi log cho backend.
- [ ] Không có secret trong log.
- [ ] Tool vẫn chạy được khi không có proxy/Playwright (degrade rõ ràng).

---

## 14. Phụ lục — Ma trận chạy gợi ý

| # | Kịch bản | Profile | Biến | Câu hỏi |
|---|---|---|---|---|
| 1 | Mismatch UA | `t0-baseline` vs `t0-chrome-win` | Header UA vs auth UA | Backend có bắt mismatch không? |
| 2 | UA/OS diversity | 6 profile T0 | UA/OS/browser | Có rule theo UA/OS không? |
| 3 | TLS fingerprint | `t1-chrome-win`, `t1-safari-macos`, `t1-firefox-win` | JA3/JA4/header order | Có check TLS không? |
| 4 | Browser thật | `t2-edge-win`, `t2-webkit-safari`, `t2-firefox-win` | Browser engine/JS | Có check browser thật không? |
| 5 | IP diversity | direct vs proxy `per_attempt` | IP | Có limit theo IP/ASN không? |
| 6 | Rate | fast vs realistic timing | Rate/concurrency | Ngưỡng rate limit ở đâu? |
| 7 | Session | reuse session qua IP / nhiều vote 1 socket | Session semantics | Có tin session không? |
| 8 | Extra time | vote trong `extra_time` | Thời điểm | Có chốt đúng giờ không? |

**Thứ tự chạy khuyến nghị cho lần đầu**

1. Control `t0-baseline` × 3 vote.
2. `t0-chrome-win` × 3 vote.
3. `t1-chrome-win` × 3 vote.
4. `t2-edge-win` × 3 vote.
5. Control lần 2.
6. So sánh delta/verdict, xuất JSONL.

---

## 15. Nhật ký Phase 0–1 (2026-12-06)

### 15.1 Môi trường

| Thành phần | Phiên bản / trạng thái |
|---|---|
| Python | 3.12.7 |
| `curl_cffi` | 0.17.0 (WS + impersonate Chrome/Safari/Firefox) |
| `playwright` | 1.65.3 |
| Chromium engine | Google Chrome + Microsoft Edge hệ thống |
| Firefox | Playwright Firefox 159.0 (build v1572) |
| WebKit | Playwright WebKit 27.2 (build v2388) |
| Browser dir | `C:\Users\Admin\AppData\Local\ms-playwright` |

### 15.2 Ground truth — handshake thật của widget (Edge headless, CDP)

Thứ tự header ghi được từ `Network.webSocketWillSendHandshakeRequest`:

```text
Upgrade: websocket
Origin: https://apps.monterosa.cloud
Cache-Control: no-cache
Accept-Language: en-US,en;q=0.9
Pragma: no-cache
Connection: Upgrade
Sec-WebSocket-Key: <random>
Accept-Encoding: gzip, deflate, br, zstd
User-Agent: Mozilla/5.0 ... HeadlessChrome/158.0.0.0 ... Edg/158.0.0.0
Sec-WebSocket-Version: 13
Host: edgeservers-nlb-europe.monterosa.cloud
Sec-WebSocket-Extensions: permessage-deflate; client_max_window_bits
```

Quan sát:

- Không có `Cookie`, không có `Sec-CH-UA`, không có `Sec-Fetch-*`.
- T0 browser profiles dùng đúng bộ header giá trị trên (thứ tự do `websockets` quyết định).
- T2 lấy UA/header từ browser thật; cần override UA để bỏ `HeadlessChrome` nếu muốn giống browser thật.

### 15.3 Kết quả T1 — curl_cffi

- `Session(impersonate="chrome")` + `session.ws_connect(url, headers={"Origin": ...}, timeout=15)` hoạt động.
- Auth/subscribe/`/fb/` nhận đúng frame; vote frame gửi được.
- `ws.recv_str(timeout=1)` ném `WebSocketTimeout` khi hết thời gian; wrapper phải bắt và tiếp tục.
- `ws.close_code` có thể là `None` trước khi đóng; cần đọc sau `close()` nếu muốn log.
- UA thực tế của preset Chrome hiện tại là Chrome `152.0.0.0`; `Session.headers` rỗng, nên Phase 3 đã lấy UA thực bằng loopback echo.
- Vote test: option 10, delta `+1`, total `37 → 38`.

### 15.4 Kết quả T2 — Playwright

- `p.chromium.launch(channel="msedge"|"chrome", headless=True)` chạy với browser hệ thống.
- `page.goto(discovery.open_widget_url(event))` mở được widget; không cần đăng nhập.
- `page.evaluate` mở WebSocket từ origin `apps.monterosa.cloud`; CSP **không** chặn `connect-src`.
- Vote test:
  - Edge: option 9, delta `+1` (total `38 → 39`).
  - Firefox 159: option 8, delta `+1` (total `39 → 40`).
- WebKit 27.2: thất bại với `Sec-WebSocket-Extensions header is invalid` (close `1006`), kèm lỗi cert store khi tải `code.jquery.com`. Cần workaround riêng hoặc tạm loại WebKit khỏi T2.
- Headless UA chứa `HeadlessChrome`; T2 nên override context UA (Chrome/Edge 158) và auth frame lấy từ `navigator.userAgent` để nhất quán.

### 15.5 Trạng thái poll test `485511`

| Thời điểm | Counts | Total |
|---|---|---|
| Trước spike Phase 0 | `10:2:24:0:0:1:0:0:0:0` | 37 |
| Sau spike | `10:2:24:0:0:1:0:1:1:1` | 40 |
| Sau Phase 2 | `10:2:24:1:1:1:1:1:1:1` | 43 |
| Sau Phase 3 | `10:2:24:2:1:1:1:1:1:1` | 44 |
| Sau Phase 4 | `10:2:24:12:4:11:1:1:1:1` | 67 |
| Sau Phase 5 | `10:2:24:15:4:11:1:1:1:1` | 70 |
| Sau Phase 6 | `10:17:24:15:4:11:1:1:1:1` | 85 |

- Option 10: +1 từ T1 Chrome (`curl_cffi`, Phase 0).
- Option 9: +1 từ T2 Edge.
- Option 8: +1 từ T2 Firefox.
- Phase 3: option 4 +1 từ `t1-chrome-win`.
- Phase 4: option 6 +10 từ mix 3 profile; option 5 +3 từ lần kiểm chứng chờ delta.
- Phase 5: option 4 +3 (1 direct control + 2 qua 2 proxy local).
- Phase 6: option 2 +15 (5 cell × 3 vote; control + 3 profile).
- Đây là poll test, không ảnh hưởng người dùng thật.

### 15.6 Kết quả Phase 1

Đã thêm:

- `vote/profiles.py`: 17 profile (7×T0, 5×T1, 5×T2), validate, load JSON override, availability.
- `vote/config.py`: `PROFILES_FILE`, `PROXIES_FILE`, `BROWSER_*`, `REALISTIC_*`, `PROXY_*`; **không đổi caps**.
- `vote/tests/test_profiles.py`: 21 test.
- `vote/requirements.txt`: `curl_cffi>=0.14`, `playwright>=1.50`.
- `vote/.gitignore`: `profiles.local.json`, `proxies.txt`.

Kiểm chứng:

```text
python -m unittest vote.tests.test_profiles -v   -> 21 OK
python -m unittest discover -s vote\tests -v     -> 43 OK
profiles.availability() -> curl_cffi/playwright/Chrome/Edge/Firefox/WebKit đều true
```

### 15.7 Kết quả Phase 2

Đã thêm/sửa:

- `vote/transport.py`: `RawTransport`, `RawTransportSession`, `open_transport`; T1/T2 factory báo `NotImplementedError`.
- `vote/monterosa.py`:
  - `build_auth_frame(session_id, user_agent, enmasse_client, lvis_client)`.
  - `connect_ws(..., user_agent_header, additional_headers, proxy)`.
  - `subscribe`/`fetch_feedback` nhận SDK version; `fetch_feedback` khớp header/auth UA.
- `vote/attack.py`:
  - `VoteJob` nhận `client_profile` optional; mặc định tạo raw profile từ UA UI.
  - `_vote_attempt` dùng `RawTransport`, log `profile_id`, `tier`, `ua_sent`, `origin_sent`, `enmasse_client`, `lvis_client`.
  - `CountObserver` header UA khớp auth UA, direct.
- `ClientProfile.handshake_ua`: giữ mismatch control cho `t0-baseline` (`""`).
- `vote/tests/test_transport.py`: 13 test.
- `vote/tests/test_job_mock.py`: thêm test named profile + assert metadata; 6 test.

Kiểm chứng:

```text
test_transport.py             -> 13 OK
test_job_mock.py              -> 6 OK
toàn bộ test suite            -> 57 OK
```

Integration thật trên `485511`:

- `t0-baseline` option 7: +1.
- `t0-chrome-win` option 5: +1.
- `VoteJob` `t0-chrome-win` option 4: `VULNERABLE`, +1.
- Poll total `40 → 43`; log `20261206-125327-e10d4851-485511.jsonl` có đủ metadata.

### 15.8 Quyết định cho Phase 3

1. Thêm `CurlTransport` dùng `curl_cffi.Session(impersonate=...)`; wrapper bắt `WebSocketTimeout`, map close code.
2. Lấy UA thực từ preset/request để auth frame khớp header handshake.
3. Giữ `CountObserver`/`fetch_feedback` direct baseline; không đưa proxy vào observer.
4. Profile pool/UI đa dạng để Phase 4; Phase 3 chỉ thêm T1 transport + test/integration.
5. Không đổi caps vote/concurrency/delay.

### 15.9 Kết quả Phase 3 (2026-12-06)

Đã thêm/sửa:

- `vote/transport.py`:
  - `CurlTransport`: `Session(impersonate=..., trust_env=False, proxy=...)`; `ws_connect()` nhận `Origin` + `Accept-Language`; frame gửi bằng Text, không phải Binary.
  - `CurlTransportSession`: `recv()` trả text và map `WebSocketTimeout` → `TimeoutError`; `close_code`/`close_reason` đọc từ `curl_cffi` để log.
  - `resolve_preset_user_agent()`: loopback HTTP echo để lấy UA libcurl thực sự gửi, cache theo preset. Không hardcode version và không gửi UA thủ công (giữ header order/fingerprint).
- `vote/profiles.py`:
  - `resolve_curl_impersonate()`: alias → preset canonical của bản `curl_cffi` đang cài; version lạ fallback cùng family; family lạ bị reject.
  - `profile_availability()` kiểm tra preset T1, trả lý do rõ nếu thiếu `curl_cffi`.
- `vote/attack.py`: attempt log thêm `tls_impersonate`, `browser`, `close_code`, `close_reason`; close code lấy sau khi context đóng.
- `vote/requirements.txt`: giữ `curl_cffi>=0.14` (đã thêm từ Phase 1).
- Caps vote/concurrency/delay không đổi; `CountObserver`/`fetch_feedback` vẫn direct.

Kiểm chứng:

```text
test_transport.py             -> 22 OK (thêm 9 test T1)
test_profiles.py              -> 25 OK (thêm 4 test preset)
toàn bộ test suite            -> 70 OK
smoke_test.py                 -> 1 poll, preflight OK, total 44
```

Integration thật trên `485511`:

- Profile `t1-chrome-win`, option 4, 1 vote.
- UA handshake/auth: `Mozilla/5.0 ... Chrome/152.0.0.0 Safari/537.36`.
- `tls_impersonate`: `chrome152`; close code `1000`.
- Delta `+1`; poll total `43 → 44`; verdict `VULNERABLE`.
- Log `20261206-131000-e10d4851-485511.jsonl` có `profile_id`, `tier`, `transport`, `tls_impersonate`, `ua_sent`, `origin_sent`, `close_code`.

### 15.10 Kết quả Phase 4 (2026-12-06)

Đã thêm/sửa:

- `vote/attack.py`:
  - `VoteJob` nhận `client_profiles`, `client_mode`, `realistic_timing`; `proxy_pool` raise NotImplemented (Phase 5).
  - `profile_for_attempt()` round-robin theo attempt index; single mode chỉ dùng profile đầu.
  - `verify_profile` luôn là `t0-baseline` (fallback profile đầu nếu registry không có baseline); A/B truyền `forced_profile=self.verify_profile`.
  - `_vote_attempt(..., client_profile)` nhận profile cụ thể, dùng `transport.open_transport`; log metadata đầy đủ.
  - Caps: >`MAX_VOTES_PER_JOB` hoặc `1 + verify_batch > MAX_VOTES_PER_JOB` → `ValueError`; concurrency/delay vẫn clamp.
  - `_wait_final_snapshot(expected_delta)` chờ đủ delta (observer `wait_for_target(min_delta)`), tránh verdict partial khi server còn aggregate.
- `vote/app.py`:
  - Khối **Client & network** giữa option và form chạy job.
  - Single selectbox hoặc mix multiselect (T0/T1 available); T2 liệt kê "Phase 7"; T1 thiếu curl hiện lý do.
  - Custom UA chỉ cho baseline; proxy/timing disabled cho Phase 5/6; compare mode disable chạy.
  - Caption kết quả và bảng attempt có profile/tier/proxy/close code.
- `vote/tests/test_profile_job.py`: 9 test; full suite 79 OK.

Integration mix thật trên `485511`:

- 3 profile (`t0-baseline`, `t0-chrome-win`, `t1-chrome-win`) × 10 vote, concurrency 3, delay 200ms.
- Attempt order round-robin đúng: baseline → chrome → t1-chrome → lặp lại.
- Delta option 6 `+10`; poll total `57 → 67`; verdict `VULNERABLE`.
- Một số T0 raw bị server đóng `1005` sau vote; T1 `1000`. Đây là tín hiệu detection/rate-limit cần theo dõi, không phải lỗi transport.
- Log `20261206-133157-e10d4851-485511.jsonl` có `client_mode`, `client_profiles`, `verify_profile`, `realistic_timing`, `proxy_mode` + đủ metadata từng attempt.
- Lần chạy 10 vote đầu tiên (trước fix chờ delta) chỉ thấy `+4` và verdict `VULNERABLE (một phần)`; server sau đó cộng đủ 10. Sau fix, mix 3 vote → `+3` (total `54 → 57`) và mix 10 vote → `+10` (total `57 → 67`).

### 15.11 Kết quả Phase 5 (2026-12-06)

Đã thêm/sửa:

- `vote/transport.py`:
  - `ProxyEntry`: `url` có credential (không repr), label an toàn, `public()` cho log, `redact()` cho error.
  - `parse_proxy_line()`: HTTP/HTTPS/SOCKS5/SOCKS5H, user/pass, default `http`, comment; lỗi parse chỉ báo số dòng, không echo credential.
  - `ProxyPool`: `from_file()`, mode `direct`/`per_profile`/`per_attempt`, `select()`, `labels()`, `public_entries()`, `redact()`, `check()` TCP song song (tối đa 8 worker).
  - `direct` không đọc file; mode khác yêu cầu file tồn tại và có ít nhất 1 proxy.
- `vote/attack.py`:
  - `proxy_for_attempt()`: `per_attempt` round-robin theo attempt; `per_profile` theo vị trí profile trong danh sách đã chọn.
  - `_vote_attempt()` truyền `proxy=` vào `open_transport`; log metadata proxy; fallback direct chỉ khi được bật, có `proxy_fallback_reason` đã redact.
  - `_run()` chạy `proxy_check` trước observer khi `MOTM_PROXY_CHECK=1`.
- `vote/app.py`: khối proxy thật trong expander; nạp pool mỗi rerun, hiển thị label, cảnh báo fallback/health check; run bị chặn nếu file lỗi.
- `vote/requirements.txt`: `python-socks[asyncio]>=2.5`.
- Test: `test_transport.py` 29 OK, `test_profile_job.py` 16 OK, full suite 93 OK; AppTest không exception.

Integration thật:

- Direct control 1 vote → `+1`; proxy mix T0/T1 2 vote → `+2`; mỗi proxy local nhận 1 CONNECT.
- Dead proxy → attempt error, job `done`, `INCONCLUSIVE`, không crash.
- `proxy_check` log đúng; log integration không chứa credential giả `secret`.

### 15.12 Kết quả Phase 6 (2026-12-06)

Đã thêm/sửa:

- `vote/attack.py`:
  - `client_mode="compare"`, `compare_votes`; plan control đầu/cuối và cell per profile.
  - `_run_compare`, `_cell_verdict`, `_decide_compare`, `build_compare_plan`.
  - `run_id` xuyên suốt `job_start`/`attempt`/`cell_start`/`cell_result`; cell có `session_ids`.
- `vote/app.py`:
  - Mode compare chạy được; nhập K vote/profile; bảng per-profile + campaign summary; export CSV + JSONL.
  - Disable compare nếu chỉ có baseline hoặc tổng vượt cap; hiển thị control Δ đầu/cuối.
- `vote/config.py`: `DEFAULT_COMPARE_VOTES` / `MOTM_COMPARE_VOTES` (mặc định 3).
- Test compare unit + mock WebSocket; full suite 98 OK; AppTest 0 exception.
- Integration `485511`: 5 cell × 3 vote, control + 3 profile, tất cả `+3`, verdict `NOT_DETECTED`, total `70 → 85`, log `20261206-143336-e10d4851-485511.jsonl`.

---

*Phase 0–6 đã hoàn tất. Phase 7 là bước tiếp theo.*
