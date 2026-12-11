# MVP Predictor — Android (internal)

App Android nội bộ dùng Jetpack Compose. Không phát hành lên store; APK được build
và cài trực tiếp cho team.

## Trạng thái

- **M0 hoàn tất**: Gradle scaffold, theme, app icon, bottom navigation 3 tab,
  `AppContainer` và màn hình shell.
- **M1 hoàn tất**: domain stats, NDJSON file store, seed importer, repository,
  parity fixture khớp Python và unit test.
- **M2 hoàn tất**: Players dashboard với chọn season/team, MVP card, sort,
  player detail và compare 2–3 cầu thủ.
- **M3 hoàn tất**: Matches browser theo team, card trận có Home/Away và MOTM,
  match detail với tổng vote và breakdown từng cầu thủ.
- **M4 hoàn tất**: fetch pipeline với OkHttp (retry/backoff, skip trận đã có,
  force refresh, cancel), Data tab hiển thị tiến độ/summary/trận lỗi, lịch sử
  lần fetch cuối, reset về seed và pull-to-refresh ở Matches.
- **M5 hoàn tất (0.6.0)**: top bar/team selector mới, app icon mới, ảnh cầu thủ
  bằng Coil trong player detail + MVP/MOTM card, gộp tên theo
  `player_registry.json`, parity fixture và test cập nhật.
- Build 0.6.0 đã cài đè trên `R5GL41MZQ1Z`; unit test và 16 UI test pass.
- Quy tắc parity nằm tại [`plans/PARITY.md`](plans/PARITY.md).

## Tech stack hiện tại

- Kotlin 2.3.20, Jetpack Compose (BOM 2026.03.01), Material 3
- AGP 9.2.1, Gradle 9.5.1, compileSdk/targetSdk 36, minSdk 26
- OkHttp 4.12 (CDN), DataStore Preferences (lịch sử fetch)
- Coil 3.4.0 (`coil-compose`, `coil-network-okhttp`) cho ảnh cầu thủ + cache offline
- Package: `com.nhatrongbp.eplmvp`
- App name: `MVP Predictor`, version 0.6.0

## Build, test & cài máy thật

Từ thư mục `android/`:

```powershell
.\gradlew.bat :app:testDebugUnitTest
.\gradlew.bat :app:connectedDebugAndroidTest
.\gradlew.bat :app:assembleDebug
adb -s R5GL41MZQ1Z install -r .\app\build\outputs\apk\debug\app-debug.apk
adb -s R5GL41MZQ1Z shell am start -n com.nhatrongbp.eplmvp/.MainActivity
```

APK debug nằm tại:

```text
android/app/build/outputs/apk/debug/app-debug.apk
```

Android SDK đang dùng: `C:\Android` (khai báo trong `local.properties`, không commit).

## Dữ liệu

Seed snapshot được đóng gói trong APK:

```text
app/src/main/assets/seed/2025-2026.json
app/src/main/assets/seed/2026-2027.json
app/src/main/assets/logos/*.png
app/src/main/assets/player_registry.json
```

Lần đầu mở app, seed được copy vào internal storage:

```text
filesDir/matches/{season}.json
```

Mỗi dòng là một match NDJSON giống desktop. App không ghi đè season đã có dữ
liệu khi cập nhật.

Cập nhật seed/logo/registry từ project Python trước khi build:

```powershell
..\venv\Scripts\python.exe .\tools\build-player-registry.py
.\tools\sync-desktop-assets.ps1
```

`build-player-registry.py` cần mạng để đọc 518 `history.json` (có cache trong
`android/.cache/player-registry/`). Registry sinh ra ở `data/player_registry.json`,
được copy vào asset APK và test fixture; script `sync-desktop-assets.ps1` cũng
copy lại để tránh quên.

## Kiểm thử parity

`ParityTest` đọc full season 2025-2026 và so sánh từng field thống kê với kết
quả sinh từ Python. Test cũng đọc `player_registry.json` để chuẩn hóa tên giống
desktop trước khi tính stats. Khi dữ liệu, registry hoặc quy tắc desktop thay
đổi, regenerate fixture:

```powershell
..\venv\Scripts\python.exe .\tools\build-player-registry.py
..\venv\Scripts\python.exe .\tools\generate-parity-fixture.py
```

Fixture nằm tại `app/src/test/resources/fixtures/`. Python chỉ cần khi phát
triển; Android build/test không phụ thuộc runtime vào project Python.

## Ảnh cầu thủ và gộp tên (M5)

- `data/player_registry.json` gom toàn bộ biến thể tên theo `playerId`, chọn
  `display_name` ngắn nhất, lưu `image_url` (500×500) và `stat_image_url`
  (portrait crop). Android đọc bản copy trong assets; Python đọc bản trong
  `data/`.
- Row cũ trong seed không có `player_id` vẫn được gộp nhờ tra registry theo
  tên. Row mới fetch lưu `player_id`, `image_url`, `stat_image_url` nên tự gộp
  kể cả khi registry chưa có player đó.
- `MatchRepository` chuẩn hóa match ngay khi load, nên Players, Matches và
  Match Detail luôn dùng cùng một tên hiển thị.
- Ảnh chỉ có trên Android; web không thêm ảnh nhưng vẫn gộp tên qua registry.
  Coil tải `imageUrl` ở player detail sheet và `statImageUrl` ở góc bottom-right
  của Suggested MVP card + MOTM card. Ảnh lỗi/offline/chưa cache sẽ fallback về
  logo đội. Disk cache 64 MB.
- Player list, match list và vote breakdown không thêm ảnh.

## Players dashboard (M2)

- `DashboardViewModel` giữ season/team/sort và danh sách trận dùng chung cho
  Players và Matches.
- Season dropdown đọc danh sách file season; team picker là bottom sheet 4 cột
  với logo từ assets và fallback `NONE.png`.
- MVP card luôn lấy `mvp_count` cao nhất, tie-break `total_votes`, không phụ
  thuộc sort hiện tại.
- Sort 5 chỉ số kèm toggle tăng/giảm; danh sách player hiển thị rank, MOTM,
  số trận ≥10%, tổng vote, avg % và progress bar.
- Compare mode chọn tối đa 3 cầu thủ và mở bottom sheet so sánh song song.
- Tap player mở bottom sheet chi tiết; có empty/loading/error state.

## Matches browser (M3)

- Matches dùng chung `DashboardViewModel` với Players nên season/team luôn đồng
  bộ; team picker và season dropdown là component dùng chung.
- Danh sách trận mới nhất trước; card hiển thị ngày `dd/MM/yyyy`, Home/Away,
  logo + tên hai đội, MOTM và % vote.
- Tap card mở match detail dạng screen riêng: header hai đội, tổng vote, MOTM
  hero card và breakdown toàn bộ cầu thủ (vote giảm dần, progress bar %).
- Winner luôn lấy theo `mvp_index`; nếu index không hợp lệ thì hiển thị
  "No MOTM recorded".
- Bottom navigation được ẩn ở match detail; nút back nằm trên app bar.
- UI test nằm ở `app/src/androidTest/` (Players, Matches, Match detail, Data) và
  chạy bằng `:app:connectedDebugAndroidTest`.

## Data tab và fetch (M4)

- `FetchManager` chạy ở application scope nên tiến độ không mất khi đổi tab,
  xoay máy hoặc rời màn hình. Mỗi trận được upsert ngay sau khi tải xong;
  app bị kill giữa chừng vẫn giữ các trận đã ghi, lần fetch sau tự skip.
- **Fetch new matches**: tải listings, bỏ qua `config_id` đã có trong file
  season, chỉ tải detail của trận mới.
- Retry: listings 8 lần, detail 3 lần; backoff `2^attempt + random(2..4)` giây.
  Lỗi một trận không dừng job; trận lỗi hiện `config_id` + tên trong Data tab.
- Lần fetch gần nhất được lưu bằng DataStore và hiển thị cùng summary, season
  bị ảnh hưởng và danh sách trận lỗi.
- Local data card hiển thị số trận, khoảng ngày và dung lượng từng season.
- Players/Matches tự reload khi `MatchRepository.dataVersion` tăng sau fetch.
- UI test của Data tab nằm ở
  `app/src/androidTest/kotlin/com/nhatrongbp/eplmvp/ui/data/DataScreenTest.kt`.

## Cấu trúc chính

```text
app/src/main/kotlin/com/nhatrongbp/eplmvp/
  App.kt                 Application + seed import + Coil ImageLoader
  MainActivity.kt        Entry point Compose
  di/AppContainer.kt     Manual DI, shared storage mutex, fetch manager
  domain/                Season, team codes, Match, PlayerStats, PlayerRegistry, MatchVotes, MatchDates
  data/api/              Monterosa client, JSON models, fetch transform/mapper
  data/fetch/            FetchManager, fetch state, summary, failed matches
  data/registry/         Asset player registry provider
  data/prefs/            DataStore-backed last-fetch history
  data/store/            MatchFileStore NDJSON + atomic write + cache
  data/seed/             SeedSource, AssetSeedSource, SeedImporter
  data/repo/             MatchRepository, SeasonData, SeasonOverview
  ui/nav/                Bottom navigation + match detail route
  ui/dashboard/          DashboardViewModel dùng chung Players/Matches
  ui/format/             Format số vote, %, season, ngày fetch, dung lượng
  ui/players/            Players dashboard, sort, compare, player detail
  ui/matches/            Matches browser + match detail
  ui/data/               Data tab: fetch, progress, history, about
  ui/components/         TeamLogo, PlayerPhoto, top bar selectors, screen states
  ui/theme/              Material 3 theme + typography
app/src/test/kotlin/     Unit test, API/mapper/fetch tests + parity test
app/src/test/resources/  Fixture JSON sinh từ Python
app/src/androidTest/     Compose UI test cho Players, Matches, detail, Data
```

## App icon

Icon được generate từ `../assets/logo_cursed.png` bằng:

```powershell
.\tools\generate_app_icons.ps1
```

Script tạo adaptive icon foreground và legacy mipmap icons với nền gradient EPL green → cyan.
