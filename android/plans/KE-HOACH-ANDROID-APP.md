# Kế hoạch Android app — MVP Predictor (nội bộ)

- Ngày lập: 2026-12-09
- Trạng thái: M0–M5 hoàn tất (2026-12-10); bản 0.6.0 có ảnh cầu thủ + gộp tên
- Build M4 (0.5.0) đã cài và chạy trên thiết bị `R5GL41MZQ1Z`; seed import đủ 518 trận
- Build M5 (0.6.0) đã cài đè, unit/UI test pass; player registry 549 người / 570 tên
- Vị trí dự án dự kiến: `android/`
- Tài liệu tham chiếu: `README.md`, `views/dashboard.py`, `fetch_data.py`, `data_store.py`, `player_stats.py`, `seasons.py`

---

## 1. Mục tiêu và quyết định đã chốt

### 1.1 Mục tiêu

- Tạo app Android native bằng **Kotlin + Jetpack Compose** để xem thống kê MOTM và dữ liệu vote của Premier League.
- **Điện thoại gánh toàn bộ logic**: gọi trực tiếp API Monterosa, lưu dữ liệu local, tự tính thống kê và hiển thị.
- **Không cần server riêng**, không backend, không proxy, không đồng bộ với bản Streamlit trên máy tính.
- App hoạt động offline với dữ liệu đã lưu; chỉ cần Internet khi tải trận mới.
- Thiết kế lại giao diện cho phù hợp màn hình điện thoại, không bê nguyên layout desktop.

### 1.2 Quyết định đã chốt

| Hạng mục | Quyết định |
|---|---|
| Đối tượng dùng | Nội bộ team, không phát hành Google Play/App Store |
| Vị trí code | `android/` trong repo hiện tại, build Gradle độc lập |
| Phạm vi V1 | Dashboard + Fetch dữ liệu; **không** port Vote Tool |
| UI | Jetpack Compose + Material 3 |
| Dữ liệu ban đầu | Đóng gói seed snapshot trong APK + logo đội |
| Ngôn ngữ | Song ngữ Anh/Việt, mặc định theo ngôn ngữ hệ thống |
| Package mặc định | `com.nhatrongbp.eplmvp` |
| Tên app mặc định | MVP Predictor |
| minSdk / targetSdk | 26 / 36 |

### 1.3 Hệ quả của việc "hai project độc lập"

- Project Python giữ nguyên, không bị ảnh hưởng.
- Android không đọc file từ máy tính lúc chạy; seed chỉ là bản copy tại thời điểm build APK.
- Logic bị duplicate ở hai nơi. Khi sửa quy tắc tính điểm, season, team map... phải sửa cả hai project.
- Giảm rủi ro lệch logic bằng:
  - Tài liệu `android/plans/PARITY.md` liệt kê các quy tắc phải giống desktop.
  - Test đối chiếu toàn bộ một season với kết quả sinh từ Python.

---

## 2. Hiện trạng project tham chiếu

### 2.1 Các file quan trọng

| File | Vai trò |
|---|---|
| `fetch_data.py` | Gọi listings/detail API, transform dữ liệu, upsert vào NDJSON |
| `data_store.py` | Đọc/ghi `data/matches/{season}.json`, dedupe, atomic write |
| `seasons.py` | Quy tắc chia season và kiểm tra match MOTM hợp lệ |
| `player_stats.py` | Team map và công thức tổng hợp thống kê player |
| `views/dashboard.py` | Logic filter, sort, MVP suggestion, compare, match browser |
| `assets/` | Logo các đội |
| `vote/` | Vote QA Tool riêng, không nằm trong phạm vi Android V1 |

### 2.2 Dữ liệu hiện có

- `data/matches/2025-2026.json`: 380 trận.
- `data/matches/2026-2027.json`: 138 trận.
- Tổng khoảng 518 trận, ~423 KB.
- `data/player_registry.json`: 549 playerId / 570 tên, ~190 KB.
- 23 logo đội + `NONE.png`, tổng ~350 KB.
- Listing API hiện trả khoảng 501 event; mỗi match detail có 10 player.

---

## 3. Phạm vi

### 3.1 Trong phạm vi V1

- Chọn season, chọn đội.
- Bảng thống kê player theo đội và season.
- Gợi ý MVP.
- Sort theo 5 chỉ số.
- So sánh 2–3 player.
- Danh sách trận của đội, mới nhất trước.
- Chi tiết trận: MOTM, tổng vote, toàn bộ player và % vote.
- Tải trận mới từ CDN.
- Ảnh cầu thủ trong player detail, Suggested MVP card và MOTM card.
- Gộp biến thể tên theo `playerId` bằng player registry dùng chung với desktop.
- Tải lại toàn bộ dữ liệu (force refresh) khi cần chốt vote.
- Tiến độ fetch, summary, danh sách trận lỗi.
- Lưu thời điểm fetch gần nhất.
- Reset dữ liệu về seed.
- Song ngữ Anh/Việt.
- Đóng gói APK để team cài trực tiếp.

### 3.2 Ngoài phạm vi V1

- Vote Tool, live poll monitor, gửi vote, WebSocket, Playwright, proxy.
- Server/backend/proxy.
- Đồng bộ dữ liệu với desktop.
- Tài khoản, đăng nhập, cloud sync.
- Phát hành store.
- Tự động fetch nền khi app đóng.
- Push notification.
- Ảnh cầu thủ trên bản web Streamlit.
- Tablet layout hai pane (có thể bổ sung sau).
- Export/import dữ liệu qua file (có thể bổ sung sau).

---

## 4. Kiến trúc và tech stack

### 4.1 Tech stack

| Thành phần | Lựa chọn |
|---|---|
| UI | Jetpack Compose + Material 3 |
| Ngôn ngữ | Kotlin 2.x |
| Build | Gradle Kotlin DSL, version catalog, Android Studio mới nhất |
| Async | Coroutines + StateFlow |
| Network | OkHttp + kotlinx.serialization |
| Local storage | File NDJSON trong `filesDir/matches/` |
| Preferences | DataStore Preferences |
| Navigation | Navigation Compose |
| DI | Manual `AppContainer` |
| Test | JUnit4, kotlinx-coroutines-test, MockWebServer, Compose UI Test |
| Ảnh/logo | Logo từ assets, cache bitmap trong bộ nhớ; ảnh cầu thủ qua Coil 3.4.0 |

**Không dùng Room.** Lý do:

- Dữ liệu nhỏ (~0.4 MB), chỉ đọc/ghi theo season.
- Giữ đúng format NDJSON của desktop, dễ copy seed và đối chiếu.
- Không cần schema, migration, DAO.
- Các thao tác filter/sort/aggregate diễn ra trong bộ nhớ với vài trăm trận, không cần query database.

Nếu sau này dữ liệu lớn hơn hoặc cần query phức tạp mới cân nhắc chuyển sang Room.

### 4.2 Kiến trúc lớp

```
┌─────────────────────────────────────────────┐
│ Compose UI                                  │
│ Players / Matches / Data / Components       │
└──────────────────────┬──────────────────────┘
                       │ StateFlow, events
┌──────────────────────▼──────────────────────┐
│ ViewModel                                   │
│ DashboardViewModel, MatchesViewModel,       │
│ DataViewModel                               │
└──────────────────────┬──────────────────────┘
                       │ suspend functions / Flow
┌──────────────────────▼──────────────────────┐
│ Repository                                  │
│ MatchRepository, FetchManager, Settings     │
└───────────────┬──────────────────┬──────────┘
                │                  │
┌───────────────▼──────────┐  ┌────▼─────────────────┐
│ MatchFileStore           │  │ MonterosaApi         │
│ NDJSON local + seed      │  │ OkHttp + serialization│
└──────────────────────────┘  └──────────────────────┘
```

### 4.3 Trách nhiệm từng lớp

- **UI**: chỉ render state và gửi event; không chứa business logic.
- **ViewModel**: giữ UI state, gọi repository, xử lý loading/error.
- **Repository**: điều phối store, API, tính toán domain; cache season trong bộ nhớ.
- **MatchFileStore**: đọc/ghi NDJSON, atomic write, seed import.
- **FetchManager**: chạy fetch, phát progress, cancel, summary.
- **AppContainer**: tạo singleton API/store/repository/settings; không dùng Hilt để giảm độ phức tạp.

---

## 5. Tầng dữ liệu

### 5.1 Local store

- Đường dẫn: `filesDir/matches/{season}.json`.
- Mỗi dòng là một JSON object match, giống desktop.
- Không xin quyền storage; dùng internal app storage.

Ví dụ một dòng:

```json
{"opta_id":"2561896","config_id":"77ee6b70-...","start_at_iso":"2025-08-16T13:25:17Z","season":"2025-2026","name":"MOTM: Aston Villa vs Newcastle United 2025-08-16 12:30:00","teamA":"Aston Villa","teamB":"Newcastle United","mvp_index":0,"players":[{"name":"Marco Bizot","votes":44,"percentage":42}]}
```

### 5.2 Quy tắc đọc/ghi

- Đọc: bỏ qua dòng trống, JSON hỏng, object không có `config_id`.
- Ghi:
  - Dedupe theo `config_id`.
  - Sort theo `start_at_iso`, sau đó `config_id`.
  - Ghi file tạm cùng thư mục.
  - Rename/replace để tránh file hỏng khi app bị kill.
- Bọc thao tác ghi bằng `Mutex` để tránh 2 coroutine ghi cùng lúc.
- Cache danh sách match theo season trong bộ nhớ; invalidate sau fetch/reset.

### 5.3 Season

- Danh sách season lấy từ tên file trong `filesDir/matches/`.
- Sort mới nhất trước.
- `unknown` luôn nằm cuối.
- Hiển thị dạng `2025/2026`; `unknown` hiển thị `Unknown`.

### 5.4 Seed dữ liệu

- Copy vào APK:
  - `app/src/main/assets/seed/2025-2026.json`
  - `app/src/main/assets/seed/2026-2027.json`
- Copy logo:
  - `app/src/main/assets/logos/{TEAM_CODE}.png`
  - fallback `NONE.png`
- Copy player registry:
  - `app/src/main/assets/player_registry.json`
  - Sinh từ `data/matches/*.json` bằng `android/tools/build-player-registry.py`.
  - Dùng để gộp biến thể tên và lấy ảnh cho row seed cũ chưa có `player_id`.
- Lần đầu mở app:
  - Nếu chưa có file season local, copy từ assets.
- Khi update app:
  - Chỉ import season file còn thiếu.
  - Không overwrite season đã có dữ liệu người dùng fetch.
- Script tiện dụng khi release:
  - `android/tools/sync-desktop-assets.ps1`
  - Copy `../data/matches/*.json`, logo từ `../assets/` và `data/player_registry.json` vào Android assets.
  - Chỉ dùng lúc build/release, không phải runtime dependency.
- Có thể thêm `seed_version` trong DataStore để log/version seed đã import.

### 5.5 Vòng đời dữ liệu

1. Cài app.
2. Seed importer copy dữ liệu.
3. App đọc season mới nhất, hiển thị dashboard.
4. Người dùng fetch trận mới.
5. FetchManager ghi từng trận vào file.
6. UI reload season và cập nhật thống kê.
7. Reset dữ liệu: xoá file local, import lại seed (có xác nhận).

---

## 6. Network và fetch pipeline

### 6.1 API

```text
GET https://cdn.monterosa.cloud/projects/0e/0ece2d8f-52d8-4b3d-a409-36bac21f2280/listings.json
GET https://cdn.monterosa.cloud/events/{config_id[:2]}/{config_id}/history.json
```

- Chỉ dùng HTTPS.
- Không cần auth.
- Có thể set User-Agent riêng cho app; nếu CDN chặn thì kiểm tra header.

### 6.2 Luồng fetch

1. Tải listings.
2. Lọc event có `name.startsWith("MOTM")`.
3. Với mỗi event:
   - Lấy `config_id`.
   - Tính season từ `start_at_iso`; thiếu thì `unknown`.
   - Nếu đã có trong season và không force → skip.
   - Tải detail với retry.
   - Validate `options.all` và `results` cùng độ dài.
   - Tạo player list: `name`, `votes`, `percentage`.
   - `mvp_index` = index của player có votes lớn nhất; ties lấy index đầu tiên.
   - Tạo match object và upsert vào season file.
4. Phát progress sau mỗi event.
5. Kết thúc: summary.

### 6.3 Retry và timeout

- Listing: tối đa 8 lần thử.
- Detail: tối đa 3 lần thử.
- Backoff: `2^attempt + random(2..4)` giây.
- Connect/read timeout: khoảng 10 giây.
- Lỗi một trận không dừng toàn bộ job; ghi vào `failed_matches`.

### 6.4 Chế độ fetch

- **Tải trận mới**:
  - Bỏ qua `config_id` đã có.
  - Dùng hàng ngày sau mỗi vòng đấu.
- **Tải lại toàn bộ**:
  - Fetch lại tất cả match MOTM.
  - Dùng khi cần cập nhật vote cuối.
  - Có dialog xác nhận vì tốn thời gian và request.

### 6.5 FetchManager

- Scope Application, chạy coroutine trên `Dispatchers.IO`.
- Expose `StateFlow<FetchState>`.
- Các state:
  - `Idle`
  - `Running(stage, message, position, total, saved, skipped, failed)`
  - `Done(summary)`
  - `Error(message)`
- Có thể cancel; dữ liệu đã ghi vẫn giữ nguyên.
- Rời màn hình hoặc xoay máy không làm mất tiến độ.
- V1 không dùng WorkManager. Nếu app bị kill, lần fetch sau sẽ skip các trận đã lưu.
- Nếu sau này cần fetch khi app đóng hẳn, nâng cấp lên WorkManager.

### 6.6 Xử lý lỗi

- Lỗi listings: hiển thị lỗi, giữ nguyên dữ liệu cũ.
- Lỗi detail: đánh dấu trận failed, tiếp tục các trận khác.
- Lỗi ghi file: hiển thị lỗi, không làm hỏng file cũ.
- UI có nút thử lại.
- Danh sách failed hiển thị `config_id` + tên trận.

---

## 7. Logic parity với desktop

Các quy tắc sau phải giống hệt bản Python. Ghi lại trong `android/plans/PARITY.md` khi bắt đầu code.

### 7.1 Season

- Parse `start_at_iso` theo offset trong chuỗi, giống `datetime.fromisoformat(...)`.
- Nếu tháng >= 6: `start_year = year`; ngược lại `start_year = year - 1`.
- Season: `"{start_year}-{start_year + 1}"`.
- Test biên: 31/05 và 01/06.

### 7.2 Match hợp lệ

- `name.startsWith("MOTM")`.
- Phân biệt hoa/thường giống Python (case-sensitive).

### 7.3 Team code

- Dùng đúng `TEAM_NAME_MAP` hiện tại, gồm 23 đội.
- Fallback: `teamName.take(3)`.
- Khi có đội thăng hạng/xuống hạng, cập nhật map + logo ở cả 2 project.

### 7.4 Thống kê player

Với từng match hợp lệ:

- Bỏ qua player có `percentage < 10`.
- Team xác định theo vị trí:
  - `index * 2 < players.size` → teamA.
  - Ngược lại → teamB.
  - Cách viết này tương đương `index < len(players) / 2` của Python, kể cả số lẻ.
- Key player: `"{team_code} {player_name}"`.
- Cộng dồn:
  - `total_votes` (dùng Long).
  - `total_percentage`.
  - `over_10_pct_matches`.
- Nếu `mvp_index == index` → `mvp_count++`.
- `avg_pct = round(total_percentage / over_10_pct_matches, 2)`.

### 7.4.1 Gộp tên theo playerId

- Registry dùng chung: `data/player_registry.json`; Android đọc bản copy trong
  `assets`, Python đọc bản desktop.
- Identity: `player_id` có sẵn trong row → registry tra theo tên → fallback tên.
- Gom theo `(team_code, identity)`, không gộp khác đội.
- Tên hiển thị: `display_name` trong registry (biến thể ngắn nhất, chọn một lần
  khi sinh registry); nếu chưa có thì lấy biến thể ngắn nhất quan sát được.
- Key vẫn là `"{team_code} {display_name}"`.
- Match detail dùng cùng tên chuẩn với bảng stats.
- Row fetch mới lưu `player_id`, `image_url`, `stat_image_url` (snake_case,
  không ghi field rỗng) để tự gộp và hiển thị ảnh kể cả khi registry chưa cập
  nhật. Row seed cũ vẫn gộp nhờ tra tên.

### 7.4.2 Ảnh cầu thủ

- Chỉ Android; web Streamlit không hiển thị ảnh.
- Player detail sheet dùng `image_url` (500×500).
- Suggested MVP card và MOTM card dùng `stat_image_url` (portrait crop) ở góc
  bottom-right, giữ watermark logo đội.
- Coil cache ảnh đã xem để dùng offline; ảnh lỗi/thiếu fallback về logo đội.

### 7.5 Danh sách team

- Lấy từ player stats của season (giống desktop).
- Sort theo team code.

### 7.6 Sort

Các field:

- `mvp_count`
- `over_10_pct_matches`
- `total_votes`
- `total_percentage`
- `avg_pct`

- Mặc định: `mvp_count`, giảm dần.
- Có toggle ascending.
- Thêm tie-break theo tên player để kết quả ổn định.

### 7.7 MVP suggestion

- Cải thiện so với desktop: card MVP luôn lấy player có `mvp_count` cao nhất, tie-break `total_votes`.
- Không phụ thuộc vào sort hiện tại.
- Bảng player bên dưới vẫn sort theo lựa chọn của người dùng.

### 7.8 Ngày tháng

- Hiển thị `dd/MM/yyyy`.
- Format theo offset trong ISO, không đổi sang múi giờ điện thoại.
- Mục đích: giữ ngày giống desktop.

### 7.9 Match browser

- Chỉ lấy match hợp lệ của đội đang chọn.
- So khớp `team_code` với teamA/teamB.
- Sort mới nhất trước.
- Home/Away xác định theo teamA.
- Tổng vote = tổng votes của tất cả player.
- Winner lấy theo `mvp_index`; nếu index không hợp lệ thì không có winner.

### 7.10 Parity test

- Dùng full file `2025-2026.json` làm fixture.
- Sinh expected stats từ Python một lần, lưu JSON.
- Test Kotlin đọc cùng fixture, tính stats và so sánh:
  - Số player.
  - Từng field.
  - Sai số `avg_pct` <= 0.01.
- Đây là bài test bắt buộc trước khi release.

---

## 8. Thiết kế UI/UX mobile

### 8.1 Điều hướng

Bottom navigation 3 tab:

| Tab | Nội dung |
|---|---|
| Players | Bảng thống kê, MVP, sort, compare |
| Matches | Danh sách trận, chi tiết vote |
| Data | Fetch, tiến độ, lịch sử, reset, about |

- Màn hình Match Detail là screen riêng, có nút back.
- Bottom bar ẩn ở Match Detail nếu cần tối đa không gian.
- Season/team đang chọn dùng chung giữa Players và Matches.

### 8.2 Players screen

- Top app bar:
  - Tên app.
  - Icon refresh/fetch.
- Season selector:
  - Dropdown hoặc chip mở menu.
  - Hiển thị `2026/2027`.
- Team selector:
  - Card logo lớn + team code.
  - Tap mở bottom sheet grid logo 4 cột.
  - Có fallback `NONE.png`.
- MVP hero card:
  - Ảnh cutout `statImageUrl` ở góc bottom-right, giữ watermark logo đội.
  - Tên player, team code.
  - MVP count, total votes, avg % bố trí lệch trái để ảnh không che số liệu.
  - Gradient theo palette EPL.
- Sort chips:
  - MOTM, ≥10%, Votes, Σ%, Avg%.
  - Nút đổi chiều sort.
- Player list:
  - Rank.
  - Tên + team code/logo.
  - MOTM count, matches ≥10%, total votes, avg %.
  - Progress bar avg %.
  - Tap mở chi tiết player (bottom sheet): ảnh `imageUrl` 96–112dp cạnh tên,
  metric grid bên dưới; sheet scroll được khi font scale lớn.
- Compare:
  - Nút Compare trên app bar hoặc floating action.
  - Chọn tối đa 3 player.
  - Bottom action bar hiển thị số player đã chọn.
  - Bottom sheet so sánh song song các chỉ số.
- Empty state:
  - Không có dữ liệu → CTA fetch.
  - Không có player cho team → thông báo.

### 8.3 Matches screen

- Danh sách card trận của đội:
  - Ngày.
  - Home/Away.
  - Logo + tên 2 đội.
  - MOTM winner + %.
- Tap card → Match Detail.
- Pull-to-refresh để fetch trận mới (làm ở M4 cùng FetchManager).
- Empty state nếu chưa có trận.

### 8.4 Match Detail

- Header:
  - 2 đội, logo, ngày.
  - Tổng vote.
- MOTM card:
  - Tên, team, votes, %.
  - Ảnh cutout `statImageUrl` góc bottom-right, giữ watermark logo đội; metrics
    lệch trái để không bị ảnh che.
- Danh sách player:
  - Tên, team code.
  - Votes.
  - Progress bar %.
  - Highlight winner.
- Có thể sort theo votes giảm dần để dễ đọc trên mobile.

### 8.5 Data screen

- Trạng thái fetch:
  - Stage hiện tại.
  - Progress `x/y`.
  - Saved/skipped/failed.
  - Nút Cancel.
- Hành động:
  - Tải trận mới.
  - Tải lại toàn bộ (xác nhận).
  - Reset về seed (xác nhận).
- Lịch sử:
  - Lần fetch cuối.
  - Summary gần nhất.
  - Danh sách trận lỗi.
- Thông tin dữ liệu:
  - Số trận từng season.
  - Khoảng ngày.
  - Dung lượng ước tính.
- About:
  - Nguồn dữ liệu.
  - Version app.
  - Ghi chú nội bộ.

### 8.6 Design system

- Material 3.
- Palette EPL:
  - Purple `#37003C`
  - Green `#00FF87`
  - Pink `#E90052`
  - Cyan `#04F5FF`
- Light/dark theo hệ thống.
- Dynamic color: tắt để giữ nhận diện thương hiệu.
- Font mặc định; ưu tiên khả năng đọc số liệu.
- Card thay cho bảng nhiều cột.
- Bottom sheet cho filter/compare/team picker.
- Touch target >= 48dp.
- Edge-to-edge.
- Hỗ trợ font scale.
- Content description cho logo/icon.
- Không dùng màu làm tín hiệu duy nhất (winner có cả icon + text).

### 8.7 Song ngữ

- `res/values/strings.xml`: tiếng Anh.
- `res/values-vi/strings.xml`: tiếng Việt.
- Tên riêng, team code, MOTM, MVP giữ nguyên.
- Format ngày theo `dd/MM/yyyy`; số vote dùng locale-aware formatting.
- Không hardcode text trong Compose.

---

## 9. Cấu trúc thư mục dự kiến

```text
android/
  plans/
    KE-HOACH-ANDROID-APP.md
    PARITY.md                  # bổ sung khi bắt đầu code
  tools/
    sync-desktop-assets.ps1    # copy seed/logo/registry từ project Python
    build-player-registry.py   # sinh data/player_registry.json từ history API
    generate-parity-fixture.py # sinh fixture/thống kê từ Python
  settings.gradle.kts
  build.gradle.kts
  gradle/
    libs.versions.toml
  app/
    build.gradle.kts
    src/main/
      AndroidManifest.xml
      assets/
        seed/
          2025-2026.json
          2026-2027.json
        logos/
          ARS.png
          ...
          NONE.png
        player_registry.json
      java/com/nhatrongbp/eplmvp/
        App.kt
        MainActivity.kt
        di/AppContainer.kt
        data/
          registry/AssetPlayerRegistryProvider.kt
          api/MonterosaApi.kt
          api/dto/...
          store/MatchFileStore.kt
          seed/SeedImporter.kt
          repo/MatchRepository.kt
          fetch/FetchManager.kt
          prefs/SettingsStore.kt
        domain/
          Season.kt
          TeamCodes.kt
          PlayerStats.kt
          PlayerRegistry.kt
          Match.kt
        ui/
          nav/AppNav.kt
          dashboard/DashboardViewModel.kt
          format/Formatters.kt
          players/...
          matches/...
          data/...
          components/...
          theme/...
    src/test/
      kotlin/...               # unit test, parity test
      resources/...            # fixture JSON
```

---

## 10. Kiểm thử và tiêu chí nghiệm thu

### 10.1 Unit test

- `SeasonTest`
  - 31/05 vs 01/06.
  - ISO có `Z`.
  - ISO có offset khác.
  - Timestamp thiếu → `unknown`.
- `MatchFilterTest`
  - `MOTM...` hợp lệ.
  - Tên khác không hợp lệ.
- `PlayerStatsTest`
  - Player dưới 10% bị loại.
  - Team chia đúng midpoint, kể cả số lẻ.
  - MVP count.
  - Avg pct.
- `MatchFileStoreTest`
  - Dedupe.
  - Sort.
  - Atomic write.
  - Dòng hỏng không crash.
  - Đọc season list đúng thứ tự.
- `SeedImporterTest`
  - Import lần đầu.
  - Không overwrite season đã có.
- `MonterosaMapperTest`
  - Parse listing/detail mẫu.
  - Parse `playerId`, `imageUrl`, `statImageUrl`; thiếu field vẫn map được.
  - Options/results lệch → fail.
  - Thiếu `config_id` → fail.
- `PlayerRegistryTest`
  - Decode payload, resolve theo id/tên.
  - Gộp 2 biến thể tên, giữ URL ảnh của row.
  - Unknown id không fallback sang tên của id khác.
  - Name/display-name conflict bị từ chối.
- `MatchFileStoreTest`
  - Row cũ không có `player_id`/ảnh vẫn đọc được.
  - Field null không bị ghi vào NDJSON.
  - Field ảnh/id có giá trị được giữ nguyên.
- `PlayerStatsTest`
  - Row cùng `playerId` nhưng khác tên được gộp.
  - Tên hiển thị fallback ngắn nhất khi không có registry.
- `FetchManagerTest`
  - Skip existing.
  - Force refresh.
  - Retry.
  - Một trận lỗi không dừng job.
  - Cancel giữ dữ liệu đã ghi.
- `ParityTest`
  - So stats Kotlin với expected stats từ Python sau khi resolve registry.

### 10.2 UI test

- Chọn season/team.
- Mở team picker.
- Sort.
- Chọn player để compare.
- Mở match detail.
- Fetch progress state hiển thị đúng.
- Player photo với URL null hiển thị fallback (không gọi mạng).

### 10.3 Kiểm thử thủ công

- Cài mới trên máy thật.
- Bật airplane mode, mở app: seed hiển thị đủ.
- Chuyển season/team.
- Fetch trận mới khi có mạng.
- Force refresh.
- Kill app giữa fetch, mở lại.
- Reset về seed.
- Dark mode, font scale lớn.
- Xoay màn hình.
- Cài đè bản mới, dữ liệu giữ nguyên.

### 10.4 Tiêu chí nghiệm thu

- [ ] App cài được trên Android 8+.
- [ ] Không cần server/account; chỉ xin quyền Internet.
- [ ] Mở offline có dữ liệu seed.
- [ ] Stats khớp bản Python với fixture 2025-2026.
- [ ] Season/team/sort/compare hoạt động.
- [ ] Match list + detail đúng.
- [ ] Fetch trận mới, skip trận đã có, không duplicate.
- [ ] Force refresh hoạt động.
- [ ] Progress + summary + failed list.
- [ ] Kill app giữa fetch không làm hỏng file.
- [ ] Song ngữ hoạt động.
- [ ] Unit test pass.
- [ ] APK release nội bộ cài đè được bản cũ.

---

## 11. Build và phân phối nội bộ

### 11.1 Cấu hình build

- `compileSdk = 36`
- `targetSdk = 36`
- `minSdk = 26`
- Java/Kotlin toolchain theo Android Studio mới nhất.
- Bật R8/minify cho release.
- Giữ rules cho kotlinx.serialization và Coil.
- `versionCode` tăng mỗi bản phát hành nội bộ.
- `versionName` dạng `0.6.0`, `0.6.1`...

### 11.2 Signing

- Tạo keystore riêng cho app nội bộ.
- Không commit keystore, password, `keystore.properties`.
- Có file mẫu `keystore.properties.example`.
- Backup keystore cẩn thận.
- Nếu mất keystore, phải gỡ app để cài bản mới → mất dữ liệu local.

### 11.3 Kênh phân phối

App chỉ dùng nội bộ, không lên store. Các phương án:

| Phương án | Ưu điểm | Nhược điểm |
|---|---|---|
| APK qua shared drive/Teams/OneDrive | Đơn giản, không cần setup | Cập nhật thủ công, dễ lẫn version |
| GitHub Releases (repo private) | Có version, changelog, link tải | Team cần quyền repo |
| Firebase App Distribution | Quản lý tester, update dễ | Cần setup Firebase/Google account |

Đề xuất V1: build signed APK, đặt tên có version, upload lên kênh nội bộ của team kèm changelog. Nếu team dùng Google Workspace và cần update thường xuyên, cân nhắc Firebase App Distribution ở giai đoạn sau.

### 11.4 Quy trình release nội bộ

1. Chạy test.
2. (Tuỳ chọn) chạy `sync-desktop-assets.ps1` để cập nhật seed mới nhất.
3. Build release APK.
4. Cài thử trên máy sạch + cài đè máy cũ.
5. Ghi changelog + version.
6. Upload APK lên kênh nội bộ.
7. Thông báo team cài đè (`adb install -r` hoặc mở file APK).

### 11.5 CI (tuỳ chọn)

- GitHub Actions chạy unit test + assembleDebug khi push.
- Chưa cần CI cho release nội bộ V1.

---

## 12. Mốc triển khai

| Mốc | Nội dung | Kết quả | Ước lượng |
|---|---|---|---|
| M0 | Scaffold Android, Gradle, theme, navigation, AppContainer | App rỗng chạy được | 0.5 ngày |
| M1 | Domain logic, file store, seed importer, parity test | Đọc seed, tính stats khớp Python | 1–1.5 ngày |
| M2 | Players screen, team picker, sort, MVP, compare | Dashboard dùng được | 1.5 ngày |
| M3 | Matches screen, match detail | Xem trận + vote đầy đủ | 1 ngày |
| M4 | FetchManager, Data screen, progress, summary, reset | Cập nhật dữ liệu từ CDN | 1–1.5 ngày |
| M5 | Polish UI, ảnh cầu thủ, gộp tên, test, build APK, tài liệu | APK nội bộ 0.6.0 hoàn chỉnh | 2–3 ngày |

Tổng dự kiến: **7–9 ngày** cho 1 dev, chưa tính thời gian review/chờ phản hồi.

---

## 13. Rủi ro và cách xử lý

| Rủi ro | Ảnh hưởng | Cách xử lý |
|---|---|---|
| CDN chặn/ratelimit | Fetch lỗi | User-Agent hợp lý, retry, không gọi song song, hiển thị lỗi rõ |
| Lần đầu fetch ~500 trận | Chậm, tốn pin | Seed sẵn; chỉ fetch trận mới; force refresh có xác nhận |
| App bị kill giữa fetch | Mất tiến độ | Ghi từng trận, atomic write, chạy lại skip trận đã có |
| Lệch logic so với desktop | Số liệu khác nhau | `PARITY.md`, full-season parity test |
| Đội thăng/xuống hạng | Thiếu logo/code | Cập nhật map + logo cả 2 project |
| Mất keystore | Không update được | Backup keystore, không commit |
| Dung lượng APK | Tải/cài chậm | Seed ~0.8 MB; R8; theo dõi APK size |
| Người dùng quên update | Dùng dữ liệu cũ | Hiển thị last fetch; nhắc fetch trước khi chốt vote |
| API thay đổi format | Fetch fail | Parser có validate, báo lỗi; cập nhật app |
| Vote Tool bị kỳ vọng port | Scope creep | Ghi rõ ngoài phạm vi; tách project nếu cần |

---

## 14. Hướng phát triển sau V1

- WorkManager để fetch nền khi app đóng.
- Prefetch ảnh top player khi online để offline đẹp hơn; nút xoá image cache.
- Biểu đồ top player theo vote/avg %.
- Export/import dữ liệu JSON qua SAF.
- Layout tablet 2 pane.
- Widget màn hình chính.
- Thông báo có trận mới.
- Tự động kiểm tra update APK nội bộ.
- Vote Tool Android riêng (nếu thực sự cần).

---

## 15. Definition of Done

- [ ] Có project Android build độc lập trong `android/`.
- [ ] Không có dependency runtime vào project Python.
- [ ] Seed + logo nằm trong APK.
- [ ] Dashboard đầy đủ: season, team, stats, MVP, sort, compare.
- [ ] Tên cầu thủ được gộp theo playerId, không còn row trùng biến thể.
- [ ] Ảnh cầu thủ hiển thị ở player detail, MVP card, MOTM card; có fallback.
- [ ] Match browser + detail.
- [ ] Fetch mới/force, progress, summary, retry, failed list.
- [ ] Dữ liệu local bền vững, ghi atomic.
- [ ] Song ngữ Anh/Việt.
- [ ] Unit test + parity test pass.
- [ ] APK release nội bộ ký, cài đè được.
- [ ] Tài liệu build/release nội bộ trong `android/README.md` (bổ sung khi code).

---

## 16. Việc cần chốt ở M0

Các mục nhỏ có thể đổi nhanh khi bắt đầu code:

- Tên app hiển thị: `MVP Predictor` (mặc định).
- Package: `com.nhatrongbp.eplmvp` (mặc định).
- App icon: dùng logo hiện có hay thiết kế icon riêng.
- Kênh phân phối nội bộ chính thức: shared drive/Teams hay GitHub Releases.
- Có cần giữ seed refresh trước mỗi release hay không.
