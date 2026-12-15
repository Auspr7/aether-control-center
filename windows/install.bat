@echo off
setlocal
cd /d "%~dp0"
echo === Aether v1.1.0 Windows Kurulumu ===
where python >nul 2>nul
if errorlevel 1 (
    echo [HATA] Python 3.10+ bulunamadi! Winget ile kuruluyor...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
)

echo.
echo [1/2] Python kutuphaneleri kuruluyor (PySide6, psutil)...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo.
echo [2/2] Masaustu kisayolu olusturuluyor...
powershell -NoProfile -Command "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\Aether Kontrol Merkezi.lnk'); $s.TargetPath = 'wscript.exe'; $s.Arguments = '\"%~dp0launch_silent.vbs\"'; $s.WorkingDirectory = '%~dp0'; $s.Description = 'Aether Gaming & Stealth Control Center'; $s.Save()"

echo.
echo Kurulum tamamlandi! Masaustundeki 'Aether Kontrol Merkezi' kisayoluyla veya launch.bat ile baslatabilirsiniz.
pause
