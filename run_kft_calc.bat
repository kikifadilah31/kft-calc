@echo off
setlocal enabledelayedexpansion

:: ============================================================
::  kft-calc - wizard pemasangan dan peluncur aplikasi
::  Setelah terpasang, aplikasi berjalan lokal tanpa internet.
:: ============================================================
set "REPO=https://github.com/kikifadilah31/kft-calc"
set "ZIP_MAIN=%REPO%/archive/refs/heads/main.zip"

echo ============================================
echo   KFT-CALC - Peluncur Aplikasi
echo ============================================
echo.

where uv >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] uv belum terpasang.
    echo Pasang sekali dari https://docs.astral.sh/uv/ , misalnya lewat PowerShell:
    echo   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    echo Lalu tutup dan buka lagi jendela ini.
    echo.
    pause
    exit /b 1
)

set INSTALLED=0
where kft-calc >nul 2>&1
if %errorlevel% equ 0 set INSTALLED=1

echo --------------------------------------------
echo PILIH TINDAKAN
echo --------------------------------------------
if "%INSTALLED%"=="1" (
    for /f "delims=" %%v in ('kft-calc version 2^>nul') do echo Terpasang: %%v
) else (
    echo Status: kft-calc belum terpasang di PC ini.
)
echo.
echo [1] Jalankan aplikasi (versi terpasang, tanpa internet)
echo [2] Pasang / perbarui ke versi terbaru (butuh internet)
echo [3] Pasang versi tertentu, misal v0.2.0 (butuh internet)
echo [4] Jalankan sekali tanpa memasang (butuh internet)
echo.
set /p act="Masukkan pilihan (1-4) [Default: 1]: "
if "%act%"=="" set act=1

if "%act%"=="2" (
    call :install "%ZIP_MAIN%"
    if errorlevel 1 goto :end
    set INSTALLED=1
) else if "%act%"=="3" (
    set /p ver="Masukkan versi (tag, misal v0.2.0): "
    call :install "%REPO%/archive/refs/tags/!ver!.zip"
    if errorlevel 1 goto :end
    set INSTALLED=1
) else if "%act%"=="4" (
    set "RUNNER=uvx --from %ZIP_MAIN% kft-calc"
    goto :choose_module
) else if not "%act%"=="1" (
    echo [WARN] Pilihan tidak valid, menggunakan pilihan 1.
)

if "%INSTALLED%"=="0" (
    echo.
    echo kft-calc belum terpasang. Pasang sekarang? Butuh internet sekali ini saja.
    set /p yn="Pasang versi terbaru (Y/N) [Default: Y]: "
    if "!yn!"=="" set yn=Y
    if /i not "!yn!"=="Y" goto :end
    call :install "%ZIP_MAIN%"
    if errorlevel 1 goto :end
)
set "RUNNER=kft-calc"

:choose_module
echo.
echo --------------------------------------------
echo PILIH MODUL
echo --------------------------------------------
echo [1] Box girder     (kapasitas penampang prategang, satu penampang dan batch)
echo [2] Punching shear (pilecap)
echo [3] Confinement    (pier bundar)
echo.
set /p mod="Masukkan pilihan modul (1-3) [Default: 1]: "
if "%mod%"=="" set mod=1
if "%mod%"=="2" (
    set MODULE=punching-shear
) else if "%mod%"=="3" (
    set MODULE=confinement
) else (
    set MODULE=box-girder
)

echo.
echo ============================================
echo   MEMBUKA: !RUNNER! ui !MODULE!
echo ============================================
echo   Box girder: jendela aplikasi, tutup jendelanya untuk keluar.
echo   Modul lain: tab browser, tutup jendela ini untuk berhenti.
echo.
!RUNNER! ui !MODULE!
goto :end

:: ------------------------------------------------------------
:install
echo.
echo [INFO] Memasang kft-calc dari %~1
uv tool install --force "kft-calc @ %~1"
if errorlevel 1 (
    echo [ERROR] Pemasangan gagal. Periksa koneksi internet atau nomor versi.
    pause
    exit /b 1
)
uv tool update-shell >nul 2>&1
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
echo [OK] kft-calc terpasang.
exit /b 0

:end
echo.
pause
endlocal
