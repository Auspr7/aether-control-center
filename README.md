# Aether — Evrensel Linux Oyun & Performans Kontrol Merkezi

**Aether**, Linux masaüstü ve dizüstü bilgisayarlar (CachyOS/Arch, Fedora, Ubuntu/Debian — **KDE Plasma** & **Hyprland**) için GTK4 + `gtk4-layer-shell` ile yazılmış modern, hafif ve gerçek donanım kontrollü bir oyun kontrol merkezidir.

> **Universal Linux Gaming Control Center** — Automatically adapts to your CPU, GPU (NVIDIA / AMD / Intel), RAM, monitor resolution/Hz, desktop environment (KDE Plasma / Hyprland), and laptop/PC hardware on first launch.

---

## Öne Çıkan Özellikler

- **İlk Açılış Sistem Taraması & İsteğe Bağlı Otomatik Paket Kurucu:**
  - Bilgisayarınızdaki **CPU, GPU (NVIDIA / AMD / Intel), VRAM, RAM, Ekran Çözünürlüğü/Hz, Dağıtım (pacman/paru/yay/dnf/apt) ve Masaüstü Ortamını (KDE Plasma / Hyprland)** otomatik tanır.
  - Eksik yardımcı araçlar (`mangohud`, `gamescope`, `vkbasalt`, `gamemode`, `gpu-screen-recorder` vb.) varsa sayfa açılışında **şeffaf kurulum penceresi (Evet, Kur / Hayır)** üzerinden tek tıkla kurulum sunar.
- **7 Performans Kipi + SCX & Güç Yönetimi:**
  - *Uzun Pil, Sessiz, Default, Normal, Performans, Az Düşük FPS, Ultra*
  - `asusctl` algılanırsa tam ASUS ROG/TUF kontrolü (Fan Eğrisi, Aura RGB, Direkt AC Pil Bypass, Panel Overdrive); diğer Linux PC/laptoplarda `powerprofilesctl` + `scxctl` (`lavd`, `bpfland`, `rusty`) evrensel kontrolü.
- **Ekran & 8 Resmi GameVisual Kipi:**
  - *Default, Racing, Scenery, RTS/RPG, FPS, Cinema, Eye Care, Vivid* + Renk Sıcaklığı kaydırıcısı (KDE Plasma `kscreen-doctor` ICC + VCGT / Hyprland GLSL).
  - Panel tazeleme hızı algılama (`max_hz` ↔ `low_hz`).
- **Aether Enchant & FPS Motoru:**
  - 5 seviyeli gerçek GPU görsel iyileştirme (`vkBasalt` + Hyprland canlı GLSL 300 ES shader), Anti-Aliasing (FXAA/SMAA/DLAA), 16x Anisotropic Filtering, Gamescope FSR ölçekleme ve FPS sınırlayıcı.
- **Akıllı Oyun Optimizasyonu (NVIDIA App / Adrenalin Tarzı):**
  - Steam kütüphanesi, Minecraft ve diğer oyunları tarar; donanımınıza ve 5 kademeli Performans↔Kalite sürgüsüne göre oyun türüne özel ayar önerisi sunar.
- **Minecraft Shader Merkezi (Fabric Modrinth Entegrasyonu):**
  - VulkanMod (saf FPS) ↔ Sodium + Iris + Complementary Shaders + Euphoria Patches arası tek tıkla geçiş ve kurulum.
- **DLSS 4 / OptiScaler / Lossless Scaling (`lsfg-vk`):**
  - NVIDIA kartlarda DLSS 4 Transformer (Preset K) / Multi Frame Gen env oluşturucu; AMD/Intel kartlarda otomatik OptiScaler + FSR 3 / XeSS + `lsfg-vk` profil yöneticisi.
- **Oyun İçi Wayland HUD (`Alt+Z`) & Nişangah (Crosshair) Katmanı:**
  - `gtk4-layer-shell` ile doğrudan oyun üstüne binen saydam 3 sekmeli HUD ve tıklama geçiren Crosshair katmanı.
- **Anlık Klip (Instant Replay), PipeWire Mikrofon Gürültü Engelleme & Oturum Raporları:**
  - `gpu-screen-recorder` ile düşük FPS kayıplı klip kaydı, PipeWire WebRTC gürültü engelleme + EQ, otomatik Rahatsız Etme (DND) ve oyun oturumu termal/güç kayıtları.
- **Gizlilik & Anonimlik Merkezi (Stealth Engine):**
  - 3 modlu ağ gizliliği (**Günlük Mod**, **Kalkan Modu — WireGuard + Kill-Switch**, **Hayalet Mod — Tor Tüm Sistem + MAC Rastgeleleştirme + DNS/IPv6 Koruması**) ve izole sandbox tarayıcı (`bubblewrap` / `firejail`).
- **8 Dahili Tema:**
  - *Sistem Teması, True OLED (Saf Siyah), Saf Beyaz, Şeffaf Cam, ROG Crimson, Nord Frost, Zümrüt Dark, Obsidyen & Altın* + canlı KDE Plasma / Hyprland tema senkronu.

---

## Hızlı Kurulum (Quick Install)

### 1. Temel Sistem Gereksinimleri (Python & GTK4)

**CachyOS / Arch Linux:**
```bash
sudo pacman -S --needed python python-gobject python-psutil gtk4 gtk4-layer-shell
```

**Fedora:**
```bash
sudo dnf install python3 python3-gobject python3-psutil gtk4 gtk4-layer-shell
```

**Ubuntu / Debian:**
```bash
sudo apt install python3 python3-gi python3-psutil libgtk-4-1 gir1.2-gtk-4.0 libgtk4-layer-shell0
```

> Diğer tüm oyun yardımcı paketlerini (`mangohud`, `gamescope`, `vkbasalt`, `gamemode`, vb.) kurmak zorunda değilsiniz — **Aether ilk açılışta eksikleri size şeffaf pencereden sorup otomatik kuracaktır.**

### 2. Tek Komutla Kurulum (`install.sh`)

```bash
git clone https://github.com/Auspr7/aether-control-center.git
cd aether-control-center
chmod +x install.sh
./install.sh
```

Ardından doğrudan çalıştırın veya uygulama menüsünden **Aether Kontrol Merkezi**'ni açın:
```bash
aether
```

### 3. `.tar.gz` Paketi ile Kurulum

İndirdiğiniz `aether-v1.1.0-linux.tar.gz` arşivini açıp `./install.sh` çalıştırın:
```bash
tar -xzf aether-v1.1.0-linux.tar.gz
cd aether-v1.1.0
./install.sh
```

### 4. Kısayollar

| Kısayol / Komut | İşlev |
|---|---|
| `aether` | Ana Kontrol Merkezi penceresi |
| `Alt+Z` (KDE) / `aether-hud` | Oyun İçi Wayland HUD aç / kapat |
| `aether-crosshair` | Oyun İçi Nişangah katmanı aç / kapat |
| `aether --quit` | Arka plandaki Aether sürecini tamamen kapat |
| `aether run -- %command%` | Steam başlatma sarmalayıcısı |

---

## Windows 10 / 11 Sürümü (v1.1.0)

Windows 10/11 bilgisayarlar için tüm özellikleriyle birebir uyarlanmış PySide6 sürümü [`windows/`](windows/) klasöründe ve [Releases](https://github.com/Auspr7/aether-control-center/releases/tag/v1.1.0) sayfasındaki `aether-v1.1.0-windows.zip` dosyasında yer alır:

1. `aether-v1.1.0-windows.zip` arşivini klasöre çıkarın.
2. `install.bat` dosyasını çalıştırın (PySide6/psutil kurar ve Masaüstüne `Aether Kontrol Merkezi` kısayolu ekler).
3. `Alt+Z` ile tüm Windows oyunları üzerinde çalışan HUD'u açıp kapatabilirsiniz.

Detaylar için: [`windows/README.md`](windows/README.md)

---

## Kaldırma (Uninstall)

```bash
./uninstall.sh
```

## Lisans

[MIT License](LICENSE)
