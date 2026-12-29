from __future__ import annotations

import threading
from typing import Callable

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from tech_english.config import (
    DEFAULT_OBSIDIAN_FOLDER,
    EDGE_VOICES,
    GEMINI_VOICES,
    OBSIDIAN_NOTE_MODES,
    SPEECH_RATES,
    AppConfig,
)
from tech_english.phrases import GeminiPhraseGenerator, PhraseRepository
from tech_english.tts import AudioPlayer, TTSService


class _PreviewSignals(QObject):
    update_status = Signal(str)
    done = Signal()


class SettingsDialog(QDialog):
    """Dialog to configure interval, TTS engine/voice/rate, audio cache, and Gemini API key."""

    def __init__(
        self,
        config: AppConfig,
        tts_service: TTSService,
        audio_player: AudioPlayer,
        on_save: Callable[[AppConfig], None],
    ):
        super().__init__()
        self.config = config
        self.tts_service = tts_service
        self.audio_player = audio_player
        self.on_save = on_save
        self._closed = False
        self._selected_voices = {
            "edge": config.edge_voice,
            "gemini": config.gemini_voice,
        }
        self._signals = _PreviewSignals(self)
        self._signals.update_status.connect(self._on_preview_status)
        self._signals.done.connect(self._on_preview_done)
        self.finished.connect(self._on_dialog_finished)

        self._init_ui()

    def _init_ui(self) -> None:
        self.setWindowTitle("Configurações (Intervalo, Voz, IA e Obsidian)")
        self.setMinimumWidth(500)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.spin_interval = QSpinBox()
        self.spin_interval.setRange(1, 240)
        self.spin_interval.setValue(self.config.interval_min)
        form.addRow("Intervalo (minutos):", self.spin_interval)

        self.engine_combo = QComboBox()
        self.engine_combo.addItem("Edge TTS (MultilingualNeural · Grátis)", "edge")
        self.engine_combo.addItem("Gemini TTS (IA Ultra-realista · Requer chave)", "gemini")
        engine_idx = self.engine_combo.findData(self.config.tts_engine)
        if engine_idx >= 0:
            self.engine_combo.setCurrentIndex(engine_idx)
        form.addRow("Motor de Voz:", self.engine_combo)

        self.voice_combo = QComboBox()
        form.addRow("Voz:", self.voice_combo)

        self.rate_combo = QComboBox()
        for rate_val, rate_label in SPEECH_RATES:
            self.rate_combo.addItem(rate_label, rate_val)
        rate_idx = self.rate_combo.findData(self.config.speech_rate)
        if rate_idx >= 0:
            self.rate_combo.setCurrentIndex(rate_idx)
        form.addRow("Velocidade:", self.rate_combo)

        # Gemini API Key input (masked with show/hide toggle)
        key_row = QHBoxLayout()
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        self.api_key_input.setText(self.config.gemini_api_key)
        self.api_key_input.setPlaceholderText("Cole sua GEMINI_API_KEY (ou use .env / ambiente)")
        key_row.addWidget(self.api_key_input)

        self.btn_toggle_key = QPushButton("Mostrar")
        self.btn_toggle_key.setFixedWidth(74)
        self.btn_toggle_key.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self.btn_toggle_key)
        form.addRow("Chave API Gemini:", key_row)

        # Separator for Obsidian section
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setFrameShadow(QFrame.Sunken)
        form.addRow(sep)

        obsidian_header = QLabel("<b>Obsidian (Notas e Links de Estudo)</b>")
        form.addRow(obsidian_header)

        self.obsidian_vault_input = QLineEdit()
        self.obsidian_vault_input.setText(self.config.obsidian_vault_name)
        self.obsidian_vault_input.setPlaceholderText("Ex: Estudos (opcional se informar a pasta)")
        form.addRow("Nome do Vault:", self.obsidian_vault_input)

        vault_path_row = QHBoxLayout()
        self.obsidian_path_input = QLineEdit()
        self.obsidian_path_input.setText(self.config.obsidian_vault_path)
        self.obsidian_path_input.setPlaceholderText("Ex: /home/usuario/Obsidian/Estudos")
        vault_path_row.addWidget(self.obsidian_path_input)

        btn_browse_vault = QPushButton("Procurar...")
        btn_browse_vault.setFixedWidth(86)
        btn_browse_vault.clicked.connect(self._browse_obsidian_vault)
        vault_path_row.addWidget(btn_browse_vault)
        form.addRow("Pasta do Vault:", vault_path_row)

        self.obsidian_folder_input = QLineEdit()
        self.obsidian_folder_input.setText(self.config.obsidian_folder or DEFAULT_OBSIDIAN_FOLDER)
        self.obsidian_folder_input.setPlaceholderText("Tech English")
        form.addRow("Subpasta das Notas:", self.obsidian_folder_input)

        self.obsidian_mode_combo = QComboBox()
        for mode_val, mode_label in OBSIDIAN_NOTE_MODES:
            self.obsidian_mode_combo.addItem(mode_label, mode_val)
        mode_idx = self.obsidian_mode_combo.findData(self.config.obsidian_note_mode)
        if mode_idx >= 0:
            self.obsidian_mode_combo.setCurrentIndex(mode_idx)
        form.addRow("Organização:", self.obsidian_mode_combo)

        layout.addLayout(form)

        key_source = self.config.gemini_key_source()
        self.key_hint_label = QLabel(
            f"Origem atual da chave Gemini: {key_source} · Salva localmente em ~/.config/tech-eng-popup/config.json"
        )
        self.key_hint_label.setWordWrap(True)
        self.key_hint_label.setStyleSheet("color: #718096; font-size: 11px;")
        layout.addWidget(self.key_hint_label)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #4a5568; font-size: 11px;")
        layout.addWidget(self.status_label)

        self.engine_combo.currentIndexChanged.connect(self._populate_voices)
        self.voice_combo.currentIndexChanged.connect(self._on_voice_changed)
        self._populate_voices()

        # Preview & cache controls
        tools_box = QHBoxLayout()
        self.btn_test = QPushButton("▶ Testar Voz")
        self.btn_test.clicked.connect(self._test_voice)
        tools_box.addWidget(self.btn_test)

        self.btn_clear_cache = QPushButton("")
        self.btn_clear_cache.clicked.connect(self._clear_cache)
        tools_box.addWidget(self.btn_clear_cache)
        layout.addLayout(tools_box)
        self._refresh_cache_button()

        # Save / Cancel
        btn_box = QHBoxLayout()
        btn_save = QPushButton("Salvar")
        btn_cancel = QPushButton("Cancelar")
        btn_save.clicked.connect(self._save_and_close)
        btn_cancel.clicked.connect(self.reject)
        btn_box.addWidget(btn_save)
        btn_box.addWidget(btn_cancel)
        layout.addLayout(btn_box)

    def _toggle_key_visibility(self) -> None:
        if self.api_key_input.echoMode() == QLineEdit.Password:
            self.api_key_input.setEchoMode(QLineEdit.Normal)
            self.btn_toggle_key.setText("Ocultar")
        else:
            self.api_key_input.setEchoMode(QLineEdit.Password)
            self.btn_toggle_key.setText("Mostrar")

    def _populate_voices(self) -> None:
        engine = self.engine_combo.currentData()
        self.voice_combo.blockSignals(True)
        self.voice_combo.clear()
        voices = GEMINI_VOICES if engine == "gemini" else EDGE_VOICES
        for voice_id, label in voices:
            self.voice_combo.addItem(label, voice_id)
        target = self._selected_voices.get(engine)
        idx = self.voice_combo.findData(target)
        self.voice_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.voice_combo.blockSignals(False)

        preview_cfg = self._build_config_from_inputs()
        if engine == "gemini" and not preview_cfg.resolve_gemini_api_key():
            self.status_label.setText(
                "Dica: informe sua Chave API Gemini acima (ou via .env / GEMINI_API_KEY) para ativar o Gemini TTS."
            )
        else:
            self.status_label.setText("")

    def _on_voice_changed(self) -> None:
        engine = self.engine_combo.currentData()
        self._selected_voices[engine] = self.voice_combo.currentData()

    def _browse_obsidian_vault(self) -> None:
        current = self.obsidian_path_input.text().strip() or ""
        folder = QFileDialog.getExistingDirectory(
            self, "Selecionar pasta do Vault do Obsidian", current
        )
        if folder:
            self.obsidian_path_input.setText(folder)
            if not self.obsidian_vault_input.text().strip():
                from pathlib import Path
                self.obsidian_vault_input.setText(Path(folder).name)

    def _build_config_from_inputs(self) -> AppConfig:
        return AppConfig(
            interval_min=self.spin_interval.value(),
            tts_engine=self.engine_combo.currentData(),
            edge_voice=self._selected_voices["edge"],
            gemini_voice=self._selected_voices["gemini"],
            speech_rate=self.rate_combo.currentData(),
            gemini_api_key=self.api_key_input.text().strip(),
            obsidian_vault_name=self.obsidian_vault_input.text().strip(),
            obsidian_vault_path=self.obsidian_path_input.text().strip(),
            obsidian_folder=self.obsidian_folder_input.text().strip() or DEFAULT_OBSIDIAN_FOLDER,
            obsidian_note_mode=self.obsidian_mode_combo.currentData(),
        )

    def _refresh_cache_button(self) -> None:
        count = self.tts_service.cache.count()
        self.btn_clear_cache.setText(f"Limpar Cache ({count})")

    def _clear_cache(self) -> None:
        self.tts_service.cache.clear()
        self._refresh_cache_button()
        self.status_label.setText("Cache de áudio limpo.")

    def _test_voice(self) -> None:
        self.btn_test.setEnabled(False)
        self.status_label.setText("Gerando prévia da voz...")
        preview_cfg = self._build_config_from_inputs()
        sample = "We designed an API-led architecture to decouple core systems and improve resilience."
        seq = self.audio_player.next_sequence()

        def _worker() -> None:
            try:
                result = self.tts_service.synthesize(sample, preview_cfg)
                if self._closed or not self.audio_player.is_current(seq):
                    return
                self._signals.update_status.emit(result.warning or "Reproduzindo prévia...")
                finished = self.audio_player.play_blocking(result.audio_path, seq=seq)
                if finished and not self._closed and not result.warning:
                    self._signals.update_status.emit("Prévia concluída.")
            except Exception as e:
                if not self._closed:
                    self._signals.update_status.emit(f"Erro ao testar voz: {e}")
            finally:
                if not self._closed:
                    self._signals.done.emit()

        threading.Thread(target=_worker, daemon=True).start()

    def _on_preview_status(self, message: str) -> None:
        if not self._closed:
            self.status_label.setText(message)

    def _on_preview_done(self) -> None:
        if not self._closed:
            self.btn_test.setEnabled(True)
            self._refresh_cache_button()

    def _on_dialog_finished(self) -> None:
        self._closed = True
        self.audio_player.stop()

    def _save_and_close(self) -> None:
        new_config = self._build_config_from_inputs()
        self.on_save(new_config)
        self.accept()


class _AIGenSignals(QObject):
    status_changed = Signal(str)
    succeeded = Signal()
    failed = Signal(str)


class AIGeneratorDialog(QDialog):
    """Dialog to generate and save a new technical interview phrase via Gemini AI."""

    def __init__(
        self,
        config: AppConfig,
        phrase_repo: PhraseRepository,
        generator: GeminiPhraseGenerator,
    ):
        super().__init__()
        self.config = config
        self.phrase_repo = phrase_repo
        self.generator = generator
        self._closed = False

        self._signals = _AIGenSignals(self)
        self._signals.status_changed.connect(self._on_status_changed)
        self._signals.succeeded.connect(self._on_succeeded)
        self._signals.failed.connect(self._on_failed)
        self.finished.connect(self._on_finished)

        self._init_ui()

    def _init_ui(self) -> None:
        self.setWindowTitle("Gerar Nova Frase (Gemini AI)")
        self.setFixedSize(420, 190)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.cat_input = QLineEdit()
        self.cat_input.setPlaceholderText("Ex: MuleSoft API-led, Security, SAP CPI...")
        form.addRow("Categoria:", self.cat_input)

        self.status_label = QLabel("Insira o tema e clique em Gerar.")
        self.status_label.setWordWrap(True)
        layout.addLayout(form)
        layout.addWidget(self.status_label)

        btn_box = QHBoxLayout()
        self.btn_gen = QPushButton("Gerar com IA")
        btn_close = QPushButton("Fechar")
        self.btn_gen.clicked.connect(self._generate)
        btn_close.clicked.connect(self.reject)
        btn_box.addWidget(self.btn_gen)
        btn_box.addWidget(btn_close)
        layout.addLayout(btn_box)

    def _generate(self) -> None:
        api_key = self.config.resolve_gemini_api_key()
        if not api_key:
            self.status_label.setText(
                "Erro: Chave Gemini não encontrada. Configure em Configurações, .env ou GEMINI_API_KEY."
            )
            return

        theme = self.cat_input.text().strip() or "MuleSoft / Architecture"
        self.btn_gen.setEnabled(False)
        self.status_label.setText("Gerando frase via Gemini...")

        def _worker() -> None:
            try:
                data = self.generator.generate(api_key, theme)
                self.phrase_repo.add_phrase(
                    category=data["category"],
                    english=data["english"],
                    translation=data["translation"],
                    tip=data["tip"],
                )
                self._signals.succeeded.emit()
            except Exception as e:
                self._signals.failed.emit(f"Erro ao chamar API: {e}")

        threading.Thread(target=_worker, daemon=True).start()

    def _on_status_changed(self, text: str) -> None:
        if not self._closed:
            self.status_label.setText(text)

    def _on_succeeded(self) -> None:
        if not self._closed:
            self.status_label.setText("Frase gerada e salva com sucesso!")
            QTimer.singleShot(1500, self.accept)

    def _on_failed(self, error_msg: str) -> None:
        if not self._closed:
            self.status_label.setText(error_msg)
            self.btn_gen.setEnabled(True)

    def _on_finished(self) -> None:
        self._closed = True
