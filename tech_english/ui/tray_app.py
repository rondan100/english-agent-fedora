from __future__ import annotations

import sys

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from tech_english.config import AppConfig, ConfigRepository
from tech_english.obsidian import ObsidianService
from tech_english.phrases import GeminiPhraseGenerator, PhraseRepository
from tech_english.tts import AudioPlayer, TTSService
from .dialogs import AIGeneratorDialog, SettingsDialog
from .popup import PopupWidget


class _SignalBridge(QObject):
    show_popup_signal = Signal()


class TechEnglishTrayApp:
    """Application controller & composition root managing tray icon, timer, and dialogs."""

    def __init__(
        self,
        config_repo: ConfigRepository | None = None,
        phrase_repo: PhraseRepository | None = None,
        tts_service: TTSService | None = None,
        audio_player: AudioPlayer | None = None,
        ai_generator: GeminiPhraseGenerator | None = None,
        obsidian_service: ObsidianService | None = None,
    ):
        self.app = QApplication.instance() or QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)

        self.config_repo = config_repo or ConfigRepository()
        self.config: AppConfig = self.config_repo.load()
        self.phrase_repo = phrase_repo or PhraseRepository()
        self.tts_service = tts_service or TTSService()
        self.audio_player = audio_player or AudioPlayer()
        self.ai_generator = ai_generator or GeminiPhraseGenerator()
        self.obsidian_service = obsidian_service or ObsidianService()

        self.bridge = _SignalBridge()
        self.bridge.show_popup_signal.connect(self.trigger_popup)

        self.popup: PopupWidget | None = None
        self.paused = False

        self._setup_tray()
        self._setup_timer()

    def _setup_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon()

        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setBrush(QColor("#2d3748"))
        painter.setPen(QColor("#63b3ed"))
        painter.drawRoundedRect(4, 4, 56, 56, 12, 12)
        painter.setPen(QColor("#ffffff"))
        painter.setFont(QFont("Sans", 16, QFont.Bold))
        painter.drawText(pixmap.rect(), Qt.AlignCenter, "EN")
        painter.end()

        self.tray_icon.setIcon(QIcon(pixmap))
        self.tray_icon.setToolTip("Tech English Interview Trainer")

        menu = QMenu()

        act_next = QAction("Mostrar Próximo Agora", self.app)
        act_next.triggered.connect(self.show_next_phrase)
        menu.addAction(act_next)

        self.act_pause = QAction("Pausar por 1 hora", self.app)
        self.act_pause.triggered.connect(self.toggle_pause)
        menu.addAction(self.act_pause)

        act_config = QAction("Configurações (Intervalo, Voz, IA e Obsidian)...", self.app)
        act_config.triggered.connect(self.open_config_dialog)
        menu.addAction(act_config)

        act_ai = QAction("Gerar Frase com Gemini (IA)", self.app)
        act_ai.triggered.connect(self.open_ai_dialog)
        menu.addAction(act_ai)

        act_obsidian_export = QAction("📚 Exportar Banco para o Obsidian", self.app)
        act_obsidian_export.triggered.connect(self.export_to_obsidian)
        menu.addAction(act_obsidian_export)

        menu.addSeparator()

        act_quit = QAction("Sair", self.app)
        act_quit.triggered.connect(self.app.quit)
        menu.addAction(act_quit)

        self.tray_icon.setContextMenu(menu)
        self.tray_icon.show()

    def _setup_timer(self) -> None:
        self.timer = QTimer()
        self.timer.timeout.connect(self._on_timer_tick)
        self.restart_timer()

    def restart_timer(self) -> None:
        self.timer.start(self.config.interval_min * 60 * 1000)

    def _on_timer_tick(self) -> None:
        if not self.paused:
            self.bridge.show_popup_signal.emit()

    def toggle_pause(self) -> None:
        if self.paused:
            self.paused = False
            self.act_pause.setText("Pausar por 1 hora")
            self.tray_icon.showMessage(
                "Tech English", "Aplicativo retomado!", QSystemTrayIcon.Information, 2000
            )
        else:
            self.paused = True
            self.act_pause.setText("Retomar Notificações")
            self.tray_icon.showMessage(
                "Tech English", "Pausado por 1 hora.", QSystemTrayIcon.Information, 2000
            )
            QTimer.singleShot(3600 * 1000, self._auto_resume)

    def _auto_resume(self) -> None:
        if self.paused:
            self.paused = False
            self.act_pause.setText("Pausar por 1 hora")

    def show_next_phrase(self) -> None:
        self.bridge.show_popup_signal.emit()

    def _apply_config(self, new_config: AppConfig) -> None:
        self.config = new_config
        self.config_repo.save(new_config)
        self.restart_timer()

    def open_config_dialog(self) -> None:
        dialog = SettingsDialog(
            config=self.config,
            tts_service=self.tts_service,
            audio_player=self.audio_player,
            on_save=self._apply_config,
        )
        dialog.exec()

    def open_ai_dialog(self) -> None:
        dialog = AIGeneratorDialog(
            config=self.config,
            phrase_repo=self.phrase_repo,
            generator=self.ai_generator,
        )
        dialog.exec()

    def export_to_obsidian(self) -> None:
        if not self.config.obsidian_vault_path.strip():
            reply = QMessageBox.question(
                None,
                "Configurar Vault do Obsidian",
                "Informe a pasta local do seu Vault do Obsidian nas Configurações para exportar "
                "o Study Hub e todas as notas de estudo.\n\nDeseja abrir as Configurações agora?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                self.open_config_dialog()
            return

        try:
            result = self.obsidian_service.export_all_phrases(
                phrases=self.phrase_repo.phrases,
                config=self.config,
                open_hub=True,
            )
            self.tray_icon.showMessage(
                "Obsidian Exportado",
                f"{result.phrases_exported} frases exportadas em {result.notes_written} notas (Hub aberto no Obsidian).",
                QSystemTrayIcon.Information,
                4000,
            )
        except Exception as e:
            QMessageBox.warning(None, "Erro ao Exportar para o Obsidian", str(e))

    def trigger_popup(self) -> None:
        if self.popup:
            self.popup.close()

        phrase = self.phrase_repo.next_phrase()
        self.popup = PopupWidget(
            phrase=phrase,
            tts_service=self.tts_service,
            audio_player=self.audio_player,
            obsidian_service=self.obsidian_service,
            config_provider=lambda: self.config,
            phrases_provider=lambda: self.phrase_repo.phrases,
            on_repeat=self.phrase_repo.requeue,
        )
        self.popup.show()

    def run(self) -> int:
        return self.app.exec()


def main() -> None:
    app_instance = TechEnglishTrayApp()
    sys.exit(app_instance.run())
