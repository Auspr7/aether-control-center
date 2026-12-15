# Aether v1.1.0 — Windows 10 / 11 Sürümü

**Aether Windows**, Linux sürümündeki tüm kontrol merkezi, GameVisual, Enchant, DLSS 4, Minecraft Shaders, HUD, Nişangah, Oturum Raporları, Tema Stüdyosu ve Gizlilik/Anonimlik (Stealth) özelliklerini doğal **Windows 10/11** API'leri üzerine kurulmuş modern bir PySide6 uygulamasıyla sunar.

## Özellikler
- **Otomatik Donanım Algılama & İlk Açılış Kurulumu:** CPU, GPU (NVIDIA/AMD/Intel + VRAM), RAM, ekran çözünürlüğü ve tazeleme hızını algılar; eksik araçları (`WireGuard`, `Tor Browser`, `RTSS`) tek tıkla `winget` üzerinden kurar.
- **7 Performans Kipi:** `powercfg` ile gerçek Windows Güç Planları (Power Saver, Dengeli, Yüksek Performans, Nihai Performans), Windows Oyun Modu kayıt defteri kontrolü ve otomatik oyun algılama.
- **8 Resmi GameVisual Kipi:** Windows `SetDeviceGammaRamp` ile oyuna yeniden başlatma gerektirmeden anında canlı renk kalibrasyonu ve Mavi Işık Filtresi (`Default, Racing, Scenery, RTS/RPG, FPS, Cinema, Eye Care, Vivid`) + Renk Sıcaklığı ve panel Hz değiştirici.
- **Oyun İçi HUD (`Alt+Z`) & Crosshair:** Tüm pencerelerin üstünde çalışan `Alt+Z` global kısayollu 3 sekmeli HUD + tıklama geçiren nişangah katmanı.
- **Aether Enchant, Minecraft Shaders & DLSS 4:** ReShade preset oluşturucu (`%APPDATA%\Aether\AetherEnchant.ini`), `%APPDATA%\.minecraft` Modrinth Complementary + Euphoria Patches 1-tık kurucu ve Shader Önbellek Temizleyici (`DXCache` / `AMD DxCache` / `D3DSCache`).
- **Gizlilik & Anonimlik Merkezi (Stealth Engine):** Günlük Mod, WireGuard VPN + Windows Firewall Kill-Switch, Tor SOCKS5 sistem proxy ve tek kullanımlık İzole Tarayıcı.
- **Sistem Tepsisi & Tek Örnek:** Sağ altta tepsi simgesi, sağ tık menüsünde **Tamamen Kapat (Çıkış)** ve `aether_win.py --quit` desteği.

## Kurulum (Windows 10 / 11)
1. `aether-v1.1.0-windows.zip` dosyasını bir klasöre çıkarın.
2. **`install.bat`** dosyasına çift tıklayın (Python kütüphanelerini kurar ve Masaüstüne `Aether Kontrol Merkezi` kısayolu oluşturur).
3. Masaüstündeki kısayoldan başlatın. (`Alt+Z` ile oyun içi HUD'u açabilirsiniz; WireGuard/Kill-Switch için Yönetici olarak çalıştırın.)
