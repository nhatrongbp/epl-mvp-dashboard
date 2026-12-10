param(
    [string]$Source,
    [string]$ResDir
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

if (-not $Source) {
    $Source = Join-Path $PSScriptRoot "..\..\assets\logo_cursed.png"
}
if (-not $ResDir) {
    $ResDir = Join-Path $PSScriptRoot "..\app\src\main\res"
}

$sourcePath = [System.IO.Path]::GetFullPath($Source)
$resPath = [System.IO.Path]::GetFullPath($ResDir)
if (-not (Test-Path $sourcePath)) {
    throw "Logo source not found: $sourcePath"
}

function New-LogoIcon {
    param(
        [int]$Size,
        [string]$OutputPath,
        [bool]$Round,
        [bool]$Transparent,
        [double]$Scale
    )

    $bitmap = New-Object System.Drawing.Bitmap -ArgumentList $Size, $Size, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    try {
        $graphics.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
        $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $graphics.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
        $graphics.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality

        if ($Round) {
            $clip = New-Object System.Drawing.Drawing2D.GraphicsPath
            $clip.AddEllipse(0, 0, $Size, $Size)
            $graphics.SetClip($clip)
        }

        if (-not $Transparent) {
            $green = [System.Drawing.Color]::FromArgb(255, 0, 255, 135)
            $cyan = [System.Drawing.Color]::FromArgb(255, 4, 245, 255)
            $brush = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
                (New-Object System.Drawing.Point 0, 0),
                (New-Object System.Drawing.Point $Size, $Size),
                $green,
                $cyan
            )
            try {
                $graphics.FillRectangle($brush, 0, 0, $Size, $Size)
            }
            finally {
                $brush.Dispose()
            }
        }

        $logo = [System.Drawing.Image]::FromFile($sourcePath)
        try {
            $targetHeight = [int]($Size * $Scale)
            $targetWidth = [int]($targetHeight * $logo.Width / $logo.Height)
            $x = [int](($Size - $targetWidth) / 2)
            $y = [int](($Size - $targetHeight) / 2)
            $rect = New-Object System.Drawing.Rectangle -ArgumentList $x, $y, $targetWidth, $targetHeight
            $graphics.DrawImage($logo, $rect)
        }
        finally {
            $logo.Dispose()
        }

        $outputDir = Split-Path -Parent $OutputPath
        New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
        $bitmap.Save($OutputPath, [System.Drawing.Imaging.ImageFormat]::Png)
    }
    finally {
        $graphics.Dispose()
        $bitmap.Dispose()
    }
}

$densitySizes = [ordered]@{
    "mipmap-mdpi" = 48
    "mipmap-hdpi" = 72
    "mipmap-xhdpi" = 96
    "mipmap-xxhdpi" = 144
    "mipmap-xxxhdpi" = 192
}

foreach ($entry in $densitySizes.GetEnumerator()) {
    $dir = Join-Path $resPath $entry.Key
    New-LogoIcon -Size $entry.Value -OutputPath (Join-Path $dir "ic_launcher.png") -Round $false -Transparent $false -Scale 0.84
    New-LogoIcon -Size $entry.Value -OutputPath (Join-Path $dir "ic_launcher_round.png") -Round $true -Transparent $false -Scale 0.78
}

New-LogoIcon -Size 432 -OutputPath (Join-Path $resPath "drawable-nodpi\ic_launcher_foreground.png") -Round $false -Transparent $true -Scale 0.70

Write-Host "Generated launcher icons in $resPath"
