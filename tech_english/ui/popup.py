from __future__ import annotations

import threading
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tech_english.config import AppConfig
from tech_english.phrases import Phrase
from tech_english.tts import AudioPlayer, TTSService


class PopupWidget(QWidget):
    """Frameless dark-mode floating card for studying one technical English phrase."""

    audio_state_changed = Signal(str, str)

    def __init__(
        self,
        phrase: Phrase,
        tts_service: TTSService,
        audio_player: AudioPlayer,
        config_provider: Callable[[], AppConfig],
        on_repeat: Callable[[Phrase], None],
    ):
        super().__init__()
        self.phrase = phrase
        self.tts_service = tts_service
        self.audio_player = audio_player
        self.config_provider = config_provider
        self.on_repeat = on_repeat
        self.audio_state_changed.connect(self._on_audio_state_changed)
        self._init_ui()

    def _init_ui(self) -> None:
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setFixedWidth(420)

        self.setStyleSheet("""
            QWidget {
                background-color: #1a202c;
                color: #e2e8f0;
                font-family: sans-serif;
                border-radius: 12px;
                border: 1px solid #4a5568;
            }
            QLabel {
                background: transparent;
            }
            QPushButton {
                background-color: #2b6cb0;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #3182ce;
            }
            QPushButton#secondary {
                background-color: #4a5568;
            }
            QPushButton#secondary:hover {
                background-color: #718096;
            }
            QPushButton#play {
                background-color: #2f855a;
            }
            QPushButton#play:hover {
                background-color: #38a169;
            }
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # Top row: category tag & close button
        top_layout = QHBoxLayout()
        cat_label = QLabel(f"🏷️ {self.phrase.category}")
        cat_label.setStyleSheet("color: #63b3ed; font-size: 11px; font-weight: bold;")
        top_layout.addWidget(cat_label)
        top_layout.addStretch()

        btn_close = QPushButton("×")
        btn_close.setFixedSize(28, 28)
        btn_close.setStyleSheet(
            "background: transparent; color: #a0aec0; font-size: 18px; font-weight: bold;"
        )
        btn_close.clicked.connect(self.close)
        top_layout.addWidget(btn_close)
        main_layout.addLayout(top_layout)

        # English phrase
        self.eng_label = QLabel(self.phrase.english)
        self.eng_label.setWordWrap(True)
        self.eng_label.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #f7fafc; line-height: 1.4;"
        )
        main_layout.addWidget(self.eng_label)

        # Collapsible translation & tip panel
        self.details_frame = QFrame()
        self.details_frame.setStyleSheet(
            "background-color: #2d3748; border-radius: 8px; padding: 10px;"
        )
        details_layout = QVBoxLayout(self.details_frame)
        details_layout.setContentsMargins(8, 8, 8, 8)
        details_layout.setSpacing(6)

        trans_title = QLabel("<b>Tradução:</b>")
        trans_title.setStyleSheet("color: #a0aec0; font-size: 11px;")
        details_layout.addWidget(trans_title)

        self.trans_label = QLabel(self.phrase.translation)
        self.trans_label.setWordWrap(True)
        self.trans_label.setStyleSheet("color: #edf2f7; font-size: 13px;")
        details_layout.addWidget(self.trans_label)

        tip_title = QLabel("<b>Dica de Uso / Pronúncia:</b>")
        tip_title.setStyleSheet("color: #a0aec0; font-size: 11px; margin-top: 4px;")
        details_layout.addWidget(tip_title)

        self.tip_label = QLabel(self.phrase.tip)
        self.tip_label.setWordWrap(True)
        self.tip_label.setStyleSheet("color: #f6e05e; font-size: 12px; font-style: italic;")
        details_layout.addWidget(self.tip_label)

        self.details_frame.hide()
        main_layout.addWidget(self.details_frame)

        # Primary actions
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(8)

        self.btn_play = QPushButton("▶ Ouvir")
        self.btn_play.setObjectName("play")
        self.btn_play.clicked.connect(self.play_audio)
        actions_layout.addWidget(self.btn_play)

        self.btn_translate = QPushButton("💡 Traduzir / Dica")
        self.btn_translate.setObjectName("secondary")
        self.btn_translate.clicked.connect(self.toggle_details)
        actions_layout.addWidget(self.btn_translate)

        main_layout.addLayout(actions_layout)

        # Subtle audio warning/status label (shown only on fallback or error)
        self.audio_status_label = QLabel("")
        self.audio_status_label.setWordWrap(True)
        self.audio_status_label.setStyleSheet("color: #f6ad55; font-size: 11px;")
        self.audio_status_label.hide()
        main_layout.addWidget(self.audio_status_label)

        # Bottom controls
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(8)

        btn_repeat = QPushButton("Repetir Depois")
        btn_repeat.setObjectName("secondary")
        btn_repeat.clicked.connect(self.repeat_later)
        bottom_layout.addWidget(btn_repeat)

        btn_next = QPushButton("Entendi (Próximo)")
        btn_next.clicked.connect(self.close)
        bottom_layout.addWidget(btn_next)

        main_layout.addLayout(bottom_layout)

        # Position in top-right corner of screen (Wayland compatible via screen geometry)
        screen = QApplication.primaryScreen().geometry()
        self.adjustSize()
        self.move(screen.width() - self.width() - 24, 48)

    def toggle_details(self) -> None:
        self.details_frame.setVisible(not self.details_frame.isVisible())
        self.adjustSize()

    def _on_audio_state_changed(self, button_text: str, warning_text: str) -> None:
        self.btn_play.setText(button_text)
        if warning_text:
            self.audio_status_label.setText(f"⚠️ {warning_text}")
            self.audio_status_label.show()
        else:
            self.audio_status_label.hide()
        self.adjustSize()

    def closeEvent(self, event) -> None:
        self.audio_player.stop()
        super().closeEvent(event)

    def play_audio(self) -> None:
        config = self.config_provider()
        seq = self.audio_player.next_sequence()
        threading.Thread(
            target=self._speak_worker,
            args=(self.phrase.english, config, seq),
            daemon=True,
        ).start()

    def _speak_worker(self, text: str, config: AppConfig, seq: int) -> None:
        try:
            self.audio_state_changed.emit("⏳ Gerando...", "")
            result = self.tts_service.synthesize(text, config)
            if not self.audio_player.is_current(seq):
                return
            self.audio_state_changed.emit("🔊 Ouvindo...", result.warning or "")

            finished_normally = self.audio_player.play_blocking(result.audio_path, seq=seq)
            if finished_normally and self.audio_player.is_current(seq):
                self.audio_state_changed.emit("▶ Ouvir", result.warning or "")
        except Exception as e:
            print(f"Audio playback error: {e}")
            if self.audio_player.is_current(seq):
                self.audio_state_changed.emit("▶ Ouvir", f"Erro de áudio: {e}")

    def repeat_later(self) -> None:
        self.on_repeat(self.phrase)
        self.close()
