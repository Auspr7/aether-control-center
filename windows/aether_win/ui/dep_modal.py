"""Translucent overlay modal for First-Launch System Check and On-Demand Winget Installer."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from aether_win.deps import DepSpec, install_deps_async
from aether_win.sysinfo import SystemProfile


class TranslucentModalOverlay(QFrame):
    """Centered translucent card over dimmed backdrop inside AetherMainWindow."""

    _log_sig = Signal(str)
    _done_sig = Signal(bool, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ModalBackdrop")
        self.setVisible(False)
        self._deps_to_install: list[DepSpec] = []
        self._on_dismiss: Callable[[], None] | None = None
        self._installing = False
        self._log_lines: list[str] = []

        self._log_sig.connect(self._append_log)
        self._done_sig.connect(self._finish_install)

        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.card = QFrame()
        self.card.setObjectName("ModalCard")
        self.card.setFixedWidth(560)
        card_lay = QVBoxLayout(self.card)
        card_lay.setContentsMargins(22, 20, 22, 20)
        card_lay.setSpacing(12)

        hdr = QHBoxLayout()
        self.title_lbl = QLabel("")
        self.title_lbl.setObjectName("SectionTitle")
        self.badge_lbl = QLabel("")
        self.badge_lbl.setObjectName("Pill")
        hdr.addWidget(self.title_lbl, 1)
        hdr.addWidget(self.badge_lbl)
        card_lay.addLayout(hdr)

        self.subtitle_lbl = QLabel("")
        self.subtitle_lbl.setObjectName("MutedLabel")
        self.subtitle_lbl.setWordWrap(True)
        card_lay.addWidget(self.subtitle_lbl)

        self.body_widget = QWidget()
        self.body_lay = QVBoxLayout(self.body_widget)
        self.body_lay.setContentsMargins(0, 0, 0, 0)
        self.body_lay.setSpacing(8)
        card_lay.addWidget(self.body_widget)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFixedHeight(120)
        self.log_box.setVisible(False)
        card_lay.addWidget(self.log_box)

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setVisible(False)
        card_lay.addWidget(self.status_lbl)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.no_btn = QPushButton("Hayır, Geç")
        self.no_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.no_btn.clicked.connect(self._close)

        self.yes_btn = QPushButton("Evet, Kur")
        self.yes_btn.setObjectName("ActionBtn")
        self.yes_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.yes_btn.clicked.connect(self._start_install)

        btn_row.addWidget(self.no_btn)
        btn_row.addWidget(self.yes_btn)
        card_lay.addLayout(btn_row)

        outer.addWidget(self.card)

    def _clear_body(self) -> None:
        while self.body_lay.count():
            item = self.body_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _reset_common(self) -> None:
        self._clear_body()
        self._installing = False
        self._log_lines.clear()
        self.log_box.clear()
        self.log_box.setVisible(False)
        self.status_lbl.setText("")
        self.status_lbl.setVisible(False)
        self.yes_btn.setEnabled(True)
        self.no_btn.setEnabled(True)

    def _add_dep_rows(self, deps: list[DepSpec]) -> None:
        for d in deps:
            row = QFrame()
            row.setObjectName("SubtleCard")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(12, 8, 12, 8)
            left = QVBoxLayout()
            left.setSpacing(2)
            t = QLabel(d.name)
            t.setStyleSheet("font-weight: 700;")
            desc = QLabel(d.desc)
            desc.setObjectName("MutedLabel")
            desc.setWordWrap(True)
            left.addWidget(t)
            left.addWidget(desc)
            pill = QLabel("Eksik")
            pill.setObjectName("PillWarn")
            rl.addLayout(left, 1)
            rl.addWidget(pill)
            self.body_lay.addWidget(row)

    def show_first_launch(
        self,
        profile: SystemProfile,
        missing: list[DepSpec],
        on_finish: Callable[[], None] | None = None,
    ) -> None:
        self._reset_common()
        self._deps_to_install = list(missing)
        self._on_dismiss = on_finish

        self.title_lbl.setText("Aether Windows Sistem Taraması & Hoş Geldin")
        self.badge_lbl.setText(profile.os_name)
        self.subtitle_lbl.setText(
            "Aether bilgisayarını taradı ve tüm oyun ayarlarını aşağıdaki donanım profiline göre otomatik uyarladı:"
        )

        hw = QFrame()
        hw.setObjectName("SubtleCard")
        hl = QVBoxLayout(hw)
        hl.setContentsMargins(12, 10, 12, 10)
        hl.setSpacing(6)
        vram_txt = f" ({profile.gpu_vram_gb} GB VRAM)" if profile.gpu_vram_gb > 0 else ""
        specs = [
            ("Cihaz / İşletim Sistemi", f"{profile.device_model}  •  {profile.os_name}"),
            ("İşlemci (CPU)", f"{profile.cpu_name} ({profile.cpu_cores} Çekirdek)"),
            ("Ekran Kartı (GPU)", f"{profile.gpu_name}{vram_txt}"),
            ("Bellek & Ekran", f"{profile.ram_gb} GB RAM  •  {profile.native_res} @ {profile.max_hz} Hz"),
        ]
        for k, v in specs:
            r = QHBoxLayout()
            kl = QLabel(k)
            kl.setObjectName("MutedLabel")
            kl.setFixedWidth(160)
            vl = QLabel(v)
            vl.setStyleSheet("font-weight: 700;")
            vl.setWordWrap(True)
            r.addWidget(kl)
            r.addWidget(vl, 1)
            hl.addLayout(r)
        self.body_lay.addWidget(hw)

        if missing:
            ml = QLabel(f"Opsiyonel yardımcı araçlardan {len(missing)} tanesi eksik (winget ile kurulabilir):")
            ml.setObjectName("MutedLabel")
            self.body_lay.addWidget(ml)
            self._add_dep_rows(missing)
            self.yes_btn.setText("Evet, Eksikleri Kur")
            self.yes_btn.setVisible(True)
            self.no_btn.setText("Hayır, Şimdilik Geç")
        else:
            ok_box = QFrame()
            ok_box.setObjectName("SubtleCard")
            ol = QHBoxLayout(ok_box)
            ol.setContentsMargins(12, 8, 12, 8)
            ol.addWidget(QLabel("Sistemin hazır! Tüm Windows kontrol modülleri kullanıma açık."), 1)
            p = QLabel("Hazır ✓")
            p.setObjectName("Pill")
            ol.addWidget(p)
            self.body_lay.addWidget(ok_box)
            self.yes_btn.setVisible(False)
            self.no_btn.setText("Başla")

        self.setVisible(True)
        self.raise_()

    def show_feature_prompt(
        self,
        feature_title: str,
        missing: list[DepSpec],
        on_dismiss: Callable[[], None] | None = None,
    ) -> None:
        self._reset_common()
        self._deps_to_install = list(missing)
        self._on_dismiss = on_dismiss

        self.title_lbl.setText(f"{feature_title} — Kurulum Gerekli")
        self.badge_lbl.setText(f"{len(missing)} Eksik")
        self.subtitle_lbl.setText(
            "Bu sayfadaki tüm özellikleri kullanmak için aşağıdaki Windows paketleri eksik. "
            "Winget ile otomatik kurulsun mu?"
        )
        self._add_dep_rows(missing)
        self.yes_btn.setText("Evet, Kur")
        self.yes_btn.setVisible(True)
        self.no_btn.setText("Hayır")
        self.setVisible(True)
        self.raise_()

    def _start_install(self) -> None:
        if self._installing or not self._deps_to_install:
            return
        self._installing = True
        self.yes_btn.setEnabled(False)
        self.no_btn.setEnabled(False)
        self.log_box.setVisible(True)
        self.status_lbl.setVisible(True)
        self.status_lbl.setText("Winget üzerinden kurulum başlatılıyor...")
        install_deps_async(
            self._deps_to_install,
            on_log=lambda ln: self._log_sig.emit(ln),
            on_done=lambda ok, msg: self._done_sig.emit(ok, msg),
        )

    def _append_log(self, line: str) -> None:
        self._log_lines.append(line)
        self.log_box.setPlainText("\n".join(self._log_lines[-30:]))

    def _finish_install(self, ok: bool, msg: str) -> None:
        self._installing = False
        self.no_btn.setEnabled(True)
        self.status_lbl.setText(msg)
        if ok:
            self.yes_btn.setVisible(False)
            self.no_btn.setText("Tamam, Devam Et")
            self.badge_lbl.setText("Kuruldu ✓")
        else:
            self.yes_btn.setEnabled(True)
            self.yes_btn.setText("Tekrar Dene")
            self.no_btn.setText("Kapat")

    def _close(self) -> None:
        if self._installing:
            return
        self.setVisible(False)
        if self._on_dismiss:
            cb = self._on_dismiss
            self._on_dismiss = None
            cb()
