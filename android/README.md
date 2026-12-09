# MVP Predictor — Android (internal)

App Android nội bộ dùng Jetpack Compose. Không phát hành lên store; APK được build
và cài trực tiếp cho team.

## Trạng thái

- **M0 hoàn tất**: Gradle scaffold, theme, app icon, bottom navigation 3 tab,
  `AppContainer` và màn hình shell.
- M1–M4: xem kế hoạch tại [`plans/KE-HOACH-ANDROID-APP.md`](plans/KE-HOACH-ANDROID-APP.md).

## Tech stack hiện tại

- Kotlin 2.3.20, Jetpack Compose (BOM 2026.03.01), Material 3
- AGP 9.2.1, Gradle 9.5.1, compileSdk/targetSdk 36, minSdk 26
- Package: `com.nhatrongbp.eplmvp`
- App name: `MVP Predictor`

## Build & cài máy thật

Từ thư mục `android/`:

```powershell
.\gradlew.bat :app:assembleDebug
adb -s R5GL41MZQ1Z install -r .\app\build\outputs\apk\debug\app-debug.apk
adb -s R5GL41MZQ1Z shell am start -n com.nhatrongbp.eplmvp/.MainActivity
```

APK debug nằm tại:

```text
android/app/build/outputs/apk/debug/app-debug.apk
```

Android SDK đang dùng: `C:\Android` (khai báo trong `local.properties`, không commit).

## Cấu trúc chính

```text
app/src/main/kotlin/com/nhatrongbp/eplmvp/
  App.kt                 Application + AppContainer
  MainActivity.kt        Entry point Compose
  di/AppContainer.kt     Manual DI, application scope
  ui/nav/AppNav.kt       Bottom navigation 3 tab
  ui/players/            Players tab (M0 shell)
  ui/matches/            Matches tab (placeholder M3)
  ui/data/               Data tab (placeholder M4)
  ui/components/         AppMark, PlaceholderScreen
  ui/theme/              Material 3 theme + typography
```

## App icon

Icon được generate từ `../assets/logo_cursed.png` bằng:

```powershell
.\tools\generate_app_icons.ps1
```

Script tạo adaptive icon foreground, legacy mipmap icons và bản logo dùng trong UI.
