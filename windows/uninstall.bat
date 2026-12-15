@echo off
cd /d "%~dp0"
python aether_win.py --quit 2>nul
del /f /q "%USERPROFILE%\Desktop\Aether Kontrol Merkezi.lnk" 2>nul
echo Aether masaustu kisayolu kaldirildi ve arka plan sureci durduruldu.
echo Ayarlariniz korundu: %APPDATA%\Aether
pause
