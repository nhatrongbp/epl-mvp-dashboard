# MVP Predictor — Android (internal)

App Android nội bộ dùng Jetpack Compose. Không phát hành lên store; APK được build
và cài trực tiếp cho team.

## Trạng thái

- **M0 hoàn tất**: Gradle scaffold, theme, app icon, bottom navigation 3 tab,
  `AppContainer` và màn hình shell.
- **M1 hoàn tất**: domain stats, NDJSON file store, seed importer, repository,
  parity fixture khớp Python và unit test.
- M2–M4: xem kế hoạch tại [`plans/KE-HOACH-ANDROID-APP.md`](plans/KE-HOACH-ANDROID-APP.md).
  Quy tắc parity nằm tại [`plans/PARITY.md`](plans/PARITY.md).

## Tech stack hiện tại

- Kotlin 2.3.20, Jetpack Compose (BOM 2026.03.01), Material 3
- AGP 9.2.1, Gradle 9.5.1, compileSdk/targetSdk 36, minSdk 26
- Package: `com.nhatrongbp.eplmvp`
- App name: `MVP Predictor`, version 0.2.0

## Build, test & cài máy thật

Từ thư mục `android/`:

```powershell
.\gradlew.bat :app:testDebugUnitTest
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
```

Lần đầu mở app, seed được copy vào internal storage:

```text
filesDir/matches/{season}.json
```

Mỗi dòng là một match NDJSON giống desktop. App không ghi đè season đã có dữ
liệu khi cập nhật; sau này nút reset sẽ dùng chế độ overwrite của importer.

Cập nhật seed/logo từ project Python trước khi build:

```powershell
.\tools\sync-desktop-assets.ps1
```

## Kiểm thử parity

`ParityTest` đọc full season 2025-2026 và so sánh từng field thống kê với kết
quả sinh từ Python. Khi dữ liệu hoặc quy tắc desktop thay đổi, regenerate
fixture:

```powershell
python .\tools\generate-parity-fixture.py
```

Fixture nằm tại `app/src/test/resources/fixtures/`. Python chỉ cần khi phát
triển; Android build/test không phụ thuộc runtime vào project Python.

## Cấu trúc chính

```text
app/src/main/kotlin/com/nhatrongbp/eplmvp/
  App.kt                 Application + seed import lúc khởi động
  MainActivity.kt        Entry point Compose
  di/AppContainer.kt     Manual DI, shared storage mutex
  domain/                Season, team codes, Match, PlayerStats, MatchDates
  data/store/            MatchFileStore NDJSON + atomic write + cache
  data/seed/             SeedSource, AssetSeedSource, SeedImporter
  data/repo/             MatchRepository, SeasonData
  ui/nav/                Bottom navigation 3 tab
  ui/players/            Players tab (M0/M1 shell, M2 dashboard)
  ui/matches/            Matches tab (placeholder M3)
  ui/data/               Data tab (placeholder M4)
  ui/components/         AppMark, PlaceholderScreen
  ui/theme/              Material 3 theme + typography
app/src/test/kotlin/     Unit test + parity test
app/src/test/resources/  Fixture JSON sinh từ Python
```

## App icon

Icon được generate từ `../assets/logo_cursed.png` bằng:

```powershell
.\tools\generate_app_icons.ps1
```

Script tạo adaptive icon foreground, legacy mipmap icons và bản logo dùng trong UI.
