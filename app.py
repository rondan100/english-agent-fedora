#!/usr/bin/env python3
import sys
import os
import json
import random
import threading
import time
import subprocess
import urllib.request
import urllib.parse
import hashlib
import base64
import wave
import re
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QSystemTrayIcon, QMenu, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QPushButton, QFrame, QDialog, QSpinBox,
    QMessageBox, QLineEdit, QTextEdit, QFormLayout, QComboBox
)
from PySide6.QtCore import Qt, QTimer, QPoint, Signal, QObject
from PySide6.QtGui import QIcon, QFont, QColor, QPalette, QAction

CONFIG_DIR = Path.home() / ".config" / "tech-eng-popup"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_FILE = CONFIG_DIR / "config.json"
AUDIO_CACHE_DIR = CONFIG_DIR / "audio_cache"
AUDIO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
PHRASES_PATH = Path(__file__).parent / "phrases.json"

DEFAULT_INTERVAL_MIN = 25
DEFAULT_TTS_ENGINE = "edge"
DEFAULT_EDGE_VOICE = "en-US-AndrewMultilingualNeural"
DEFAULT_GEMINI_VOICE = "Charon"
DEFAULT_SPEECH_RATE = "+0%"

EDGE_VOICES = [
    ("en-US-AndrewMultilingualNeural", "Andrew (US · Masculina · Natural)"),
    ("en-US-AvaMultilingualNeural", "Ava (US · Feminina · Expressiva)"),
    ("en-US-EmmaMultilingualNeural", "Emma (US · Feminina · Natural)"),
    ("en-US-BrianMultilingualNeural", "Brian (US · Masculina · Clara)"),
    ("en-GB-RyanNeural", "Ryan (UK · Masculina)"),
    ("en-GB-SoniaNeural", "Sonia (UK · Feminina)"),
    ("random", "Aleatória (Alternar vozes/sotaques)"),
]

GEMINI_VOICES = [
    ("Charon", "Charon (Masculina · Calma e Profissional)"),
    ("Kore", "Kore (Feminina · Firme e Clara)"),
    ("Puck", "Puck (Masculina · Natural e Dinâmica)"),
    ("Aoede", "Aoede (Feminina · Conversacional)"),
    ("Fenrir", "Fenrir (Masculina · Grave e Confiante)"),
    ("random", "Aleatória (Alternar vozes Gemini)"),
]

SPEECH_RATES = [
    ("-15%", "0.85x (Mais devagar)"),
    ("-10%", "0.90x (Levemente lenta)"),
    ("-5%", "0.95x (Entrevista clara)"),
    ("+0%", "1.00x (Natural)"),
    ("+5%", "1.05x (Um pouco mais rápida)"),
    ("+10%", "1.10x (Rápida)"),
]


def resolve_voice(engine, voice_setting):
    if engine == "gemini":
        pool = [v for v, _ in GEMINI_VOICES if v != "random"]
        return random.choice(pool) if voice_setting == "random" else (voice_setting or DEFAULT_GEMINI_VOICE)
    pool = [v for v, _ in EDGE_VOICES if v != "random"]
    return random.choice(pool) if voice_setting == "random" else (voice_setting or DEFAULT_EDGE_VOICE)


def _generate_edge_audio(text, voice, rate, output_path):
    import asyncio
    import edge_tts

    tmp_path = output_path.with_suffix(".tmp.mp3")
    if tmp_path.exists():
        tmp_path.unlink()

    async def _run():
        communicate = edge_tts.Communicate(text, voice, rate=rate, pitch="+0Hz")
        await communicate.save(str(tmp_path))

    asyncio.run(_run())
    if not tmp_path.exists() or tmp_path.stat().st_size <= 1000:
        if tmp_path.exists():
            tmp_path.unlink()
        raise RuntimeError("Arquivo de áudio inválido gerado pelo edge-tts.")
    os.replace(tmp_path, output_path)


def _generate_gemini_audio(text, voice, rate, api_key, output_path):
    pace_hint = ""
    if rate in ("-15%", "-10%"):
        pace_hint = " at a slightly slower, very clear pace"
    elif rate == "-5%":
        pace_hint = " at a calm, clear pace"
    elif rate in ("+5%", "+10%"):
        pace_hint = " at a brisk, fluent pace"

    prompt = (
        f"Speak the following sentence naturally like a senior software architect "
        f"in a calm, confident international tech interview{pace_hint}. "
        f"Read ONLY the sentence verbatim without adding any extra words:\n\n{text}"
    )
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash-preview-tts:generateContent?key={api_key}"
    )
    req_data = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": voice
                    }
                }
            }
        }
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(req_data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        res_json = json.loads(resp.read().decode("utf-8"))

    part = res_json["candidates"][0]["content"]["parts"][0]
    inline = part["inlineData"]
    raw_bytes = base64.b64decode(inline["data"])
    mime_type = inline.get("mimeType", "audio/L16;codec=pcm;rate=24000")

    tmp_path = output_path.with_suffix(".tmp.wav")
    if tmp_path.exists():
        tmp_path.unlink()

    if "pcm" in mime_type.lower() or "l16" in mime_type.lower():
        rate_match = re.search(r"rate=(\d+)", mime_type)
        sample_rate = int(rate_match.group(1)) if rate_match else 24000
        with wave.open(str(tmp_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(raw_bytes)
    else:
        with open(tmp_path, "wb") as f:
            f.write(raw_bytes)

    if not tmp_path.exists() or tmp_path.stat().st_size <= 1000:
        if tmp_path.exists():
            tmp_path.unlink()
        raise RuntimeError("Arquivo de áudio inválido retornado pelo Gemini TTS.")
    os.replace(tmp_path, output_path)


def _generate_gtts_fallback(text, output_path):
    encoded_text = urllib.parse.quote(text)
    url = f"https://translate.google.com/translate_tts?ie=UTF-8&q={encoded_text}&tl=en&client=tw-ob"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        audio_data = resp.read()
    with open(output_path, "wb") as f:
        f.write(audio_data)


def synthesize_audio(text, tts_config):
    """Return (audio_path, warning_message_or_None) using local cache when available."""
    engine = tts_config.get("tts_engine", DEFAULT_TTS_ENGINE)
    rate = tts_config.get("speech_rate", DEFAULT_SPEECH_RATE)
    warning = None

    if engine == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY")
        voice = resolve_voice("gemini", tts_config.get("gemini_voice", DEFAULT_GEMINI_VOICE))
        if api_key:
            cache_key = hashlib.sha256(f"gemini|{voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:24]
            cache_path = AUDIO_CACHE_DIR / f"gemini_{cache_key}.wav"
            if cache_path.exists() and cache_path.stat().st_size > 1000:
                return cache_path, None
            try:
                _generate_gemini_audio(text, voice, rate, api_key, cache_path)
                return cache_path, None
            except Exception as e:
                print(f"Gemini TTS fallback warning: {e}")
                warning = "Gemini TTS indisponível; usando Edge Neural."
        else:
            warning = "GEMINI_API_KEY não definida; usando Edge Neural."

    # Edge TTS (default or fallback from Gemini)
    edge_voice = resolve_voice("edge", tts_config.get("edge_voice", DEFAULT_EDGE_VOICE))
    cache_key = hashlib.sha256(f"edge|{edge_voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:24]
    cache_path = AUDIO_CACHE_DIR / f"edge_{cache_key}.mp3"
    if cache_path.exists() and cache_path.stat().st_size > 1000:
        return cache_path, warning

    try:
        _generate_edge_audio(text, edge_voice, rate, cache_path)
        return cache_path, warning
    except Exception as e:
        print(f"edge-tts fallback warning: {e}")
        fallback_path = CONFIG_DIR / "temp_speech_fallback.mp3"
        _generate_gtts_fallback(text, fallback_path)
        return fallback_path, "Edge TTS falhou; usando voz básica (fallback)."


def start_audio_player(audio_path):
    if subprocess.run(["which", "ffplay"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).returncode == 0:
        return subprocess.Popen(
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(audio_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    if subprocess.run(["which", "mpv"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).returncode == 0:
        return subprocess.Popen(
            ["mpv", "--no-video", "--really-quiet", str(audio_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    raise RuntimeError("Nenhum player encontrado (instale ffplay ou mpv).")

class SignalBridge(QObject):
    show_popup_signal = Signal()

class TechEnglishPopupApp:
    def __init__(self):
        self.app = QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)

        self.load_config()
        self.load_phrases()

        self.bridge = SignalBridge()
        self.bridge.show_popup_signal.connect(self.trigger_popup)

        self.setup_tray()
        self.setup_timer()

        self.popup = None
        self.paused = False

    def load_config(self):
        self.interval_min = DEFAULT_INTERVAL_MIN
        self.tts_engine = DEFAULT_TTS_ENGINE
        self.edge_voice = DEFAULT_EDGE_VOICE
        self.gemini_voice = DEFAULT_GEMINI_VOICE
        self.speech_rate = DEFAULT_SPEECH_RATE
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.interval_min = data.get("interval_min", DEFAULT_INTERVAL_MIN)
                    self.tts_engine = data.get("tts_engine", DEFAULT_TTS_ENGINE)
                    self.edge_voice = data.get("edge_voice", DEFAULT_EDGE_VOICE)
                    self.gemini_voice = data.get("gemini_voice", DEFAULT_GEMINI_VOICE)
                    self.speech_rate = data.get("speech_rate", DEFAULT_SPEECH_RATE)
            except Exception:
                pass

    def get_tts_config(self):
        return {
            "tts_engine": self.tts_engine,
            "edge_voice": self.edge_voice,
            "gemini_voice": self.gemini_voice,
            "speech_rate": self.speech_rate,
        }

    def save_config(self):
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "interval_min": self.interval_min,
                    "tts_engine": self.tts_engine,
                    "edge_voice": self.edge_voice,
                    "gemini_voice": self.gemini_voice,
                    "speech_rate": self.speech_rate,
                }, f, indent=2)
        except Exception:
            pass

    def load_phrases(self):
        self.phrases = []
        if PHRASES_PATH.exists():
            try:
                with open(PHRASES_PATH, "r", encoding="utf-8") as f:
                    self.phrases = json.load(f)
            except Exception:
                pass
        if not self.phrases:
            self.phrases = [{
                "id": 1,
                "category": "Architecture",
                "english": "We implemented API-led connectivity across all microservices.",
                "translation": "Implementamos conectividade orientada a API em todos os microsserviços.",
                "tip": "Use 'API-led connectivity' para entrevistas MuleSoft."
            }]
        self.queue = list(self.phrases)
        random.shuffle(self.queue)

    def setup_tray(self):
        self.tray_icon = QSystemTrayIcon()
        
        # Create a simple tray icon dynamically
        from PySide6.QtGui import QPixmap, QPainter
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

        act_config = QAction("Configurações (Intervalo e Voz)...", self.app)
        act_config.triggered.connect(self.open_config_dialog)
        menu.addAction(act_config)

        act_ai = QAction("Gerar Frase com Gemini (IA)", self.app)
        act_ai.triggered.connect(self.open_ai_dialog)
        menu.addAction(act_ai)

        menu.addSeparator()

        act_quit = QAction("Sair", self.app)
        act_quit.triggered.connect(self.app.quit)
        menu.addAction(act_quit)

        self.tray_icon.setContextMenu(menu)
        self.tray_icon.show()

    def setup_timer(self):
        self.timer = QTimer()
        self.timer.timeout.connect(self.on_timer_tick)
        self.restart_timer()

    def restart_timer(self):
        ms = self.interval_min * 60 * 1000
        self.timer.start(ms)

    def on_timer_tick(self):
        if not self.paused:
            self.bridge.show_popup_signal.emit()

    def toggle_pause(self):
        if self.paused:
            self.paused = False
            self.act_pause.setText("Pausar por 1 hora")
            self.tray_icon.showMessage("Tech English", "Aplicativo retomado!", QSystemTrayIcon.Information, 2000)
        else:
            self.paused = True
            self.act_pause.setText("Retomar Notificações")
            self.tray_icon.showMessage("Tech English", "Pausado por 1 hora.", QSystemTrayIcon.Information, 2000)
            # Auto resume after 1 hour
            QTimer.singleShot(3600 * 1000, self.auto_resume)

    def auto_resume(self):
        if self.paused:
            self.paused = False
            self.act_pause.setText("Pausar por 1 hora")

    def show_next_phrase(self):
        self.bridge.show_popup_signal.emit()

    def open_config_dialog(self):
        dialog = QDialog()
        dialog.setWindowTitle("Configurações (Intervalo e Voz)")
        dialog.setMinimumWidth(420)

        layout = QVBoxLayout(dialog)
        form = QFormLayout()

        spin = QSpinBox()
        spin.setRange(1, 240)
        spin.setValue(self.interval_min)
        form.addRow("Intervalo (minutos):", spin)

        engine_combo = QComboBox()
        engine_combo.addItem("Edge TTS (MultilingualNeural · Grátis)", "edge")
        engine_combo.addItem("Gemini TTS (IA Ultra-realista · GEMINI_API_KEY)", "gemini")
        engine_idx = engine_combo.findData(self.tts_engine)
        if engine_idx >= 0:
            engine_combo.setCurrentIndex(engine_idx)
        form.addRow("Motor de Voz:", engine_combo)

        voice_combo = QComboBox()
        form.addRow("Voz:", voice_combo)

        rate_combo = QComboBox()
        for rate_val, rate_label in SPEECH_RATES:
            rate_combo.addItem(rate_label, rate_val)
        rate_idx = rate_combo.findData(self.speech_rate)
        if rate_idx >= 0:
            rate_combo.setCurrentIndex(rate_idx)
        form.addRow("Velocidade:", rate_combo)

        layout.addLayout(form)

        status_label = QLabel("")
        status_label.setWordWrap(True)
        status_label.setStyleSheet("color: #718096; font-size: 11px;")
        layout.addWidget(status_label)

        selected_voices = {
            "edge": self.edge_voice,
            "gemini": self.gemini_voice,
        }

        def populate_voices():
            current_engine = engine_combo.currentData()
            voice_combo.blockSignals(True)
            voice_combo.clear()
            voices = GEMINI_VOICES if current_engine == "gemini" else EDGE_VOICES
            for v_id, v_label in voices:
                voice_combo.addItem(v_label, v_id)
            target = selected_voices.get(current_engine)
            idx = voice_combo.findData(target)
            voice_combo.setCurrentIndex(idx if idx >= 0 else 0)
            voice_combo.blockSignals(False)
            if current_engine == "gemini" and not os.environ.get("GEMINI_API_KEY"):
                status_label.setText("Dica: defina GEMINI_API_KEY no ambiente para ativar o Gemini TTS.")
            else:
                status_label.setText("")

        def on_voice_changed():
            current_engine = engine_combo.currentData()
            selected_voices[current_engine] = voice_combo.currentData()

        engine_combo.currentIndexChanged.connect(populate_voices)
        voice_combo.currentIndexChanged.connect(on_voice_changed)
        populate_voices()

        # Preview & cache controls
        tools_box = QHBoxLayout()
        btn_test = QPushButton("▶ Testar Voz")
        btn_clear_cache = QPushButton("Limpar Cache")

        class PreviewSignals(QObject):
            update_status = Signal(str)
            done = Signal()

        preview_signals = PreviewSignals(dialog)
        preview_state = {"proc": None, "closed": False}

        def update_cache_btn():
            cached = list(AUDIO_CACHE_DIR.glob("*.*"))
            btn_clear_cache.setText(f"Limpar Cache ({len(cached)})")

        def on_preview_status(msg):
            if not preview_state["closed"]:
                status_label.setText(msg)

        def on_preview_done():
            if not preview_state["closed"]:
                btn_test.setEnabled(True)
                update_cache_btn()

        preview_signals.update_status.connect(on_preview_status)
        preview_signals.done.connect(on_preview_done)

        def stop_preview():
            preview_state["closed"] = True
            proc = preview_state["proc"]
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass

        dialog.finished.connect(stop_preview)

        update_cache_btn()

        def clear_cache():
            for f in AUDIO_CACHE_DIR.glob("*.*"):
                try:
                    f.unlink()
                except Exception:
                    pass
            update_cache_btn()
            status_label.setText("Cache de áudio limpo.")

        def test_voice():
            btn_test.setEnabled(False)
            status_label.setText("Gerando prévia da voz...")
            cfg = {
                "tts_engine": engine_combo.currentData(),
                "edge_voice": selected_voices["edge"],
                "gemini_voice": selected_voices["gemini"],
                "speech_rate": rate_combo.currentData(),
            }
            sample = "We designed an API-led architecture to decouple core systems and improve resilience."

            def _run_preview():
                try:
                    audio_path, warn = synthesize_audio(sample, cfg)
                    if preview_state["closed"]:
                        return
                    preview_signals.update_status.emit(warn or "Reproduzindo prévia...")
                    proc = start_audio_player(audio_path)
                    preview_state["proc"] = proc
                    proc.wait()
                    if not preview_state["closed"] and not warn:
                        preview_signals.update_status.emit("Prévia concluída.")
                except Exception as e:
                    if not preview_state["closed"]:
                        preview_signals.update_status.emit(f"Erro ao testar voz: {e}")
                finally:
                    if not preview_state["closed"]:
                        preview_signals.done.emit()

            threading.Thread(target=_run_preview, daemon=True).start()

        btn_test.clicked.connect(test_voice)
        btn_clear_cache.clicked.connect(clear_cache)
        tools_box.addWidget(btn_test)
        tools_box.addWidget(btn_clear_cache)
        layout.addLayout(tools_box)

        btn_box = QHBoxLayout()
        btn_save = QPushButton("Salvar")
        btn_cancel = QPushButton("Cancelar")

        def save_and_close():
            self.interval_min = spin.value()
            self.tts_engine = engine_combo.currentData()
            self.edge_voice = selected_voices["edge"]
            self.gemini_voice = selected_voices["gemini"]
            self.speech_rate = rate_combo.currentData()
            self.save_config()
            self.restart_timer()
            dialog.accept()

        btn_save.clicked.connect(save_and_close)
        btn_cancel.clicked.connect(dialog.reject)
        btn_box.addWidget(btn_save)
        btn_box.addWidget(btn_cancel)
        layout.addLayout(btn_box)

        dialog.exec()

    def open_ai_dialog(self):
        dialog = QDialog()
        dialog.setWindowTitle("Gerar Nova Frase (Gemini AI)")
        dialog.setFixedSize(400, 200)

        layout = QVBoxLayout(dialog)
        form = QFormLayout()

        cat_input = QLineEdit()
        cat_input.setPlaceholderText("Ex: MuleSoft API-led, Security, SAP CPI...")
        form.addRow("Categoria:", cat_input)

        status_label = QLabel("Insira o tema e clique em Gerar.")
        layout.addLayout(form)
        layout.addWidget(status_label)

        btn_box = QHBoxLayout()
        btn_gen = QPushButton("Gerar com IA")
        btn_close = QPushButton("Fechar")

        def generate_ai():
            api_key = os.environ.get("GEMINI_API_KEY")
            if not api_key:
                status_label.setText("Erro: Variável GEMINI_API_KEY não definida no ambiente.")
                return
            
            theme = cat_input.text().strip() or "MuleSoft / Architecture"
            status_label.setText("Gerando frase via Gemini...")
            
            threading.Thread(target=self._call_gemini_api, args=(api_key, theme, dialog, status_label), daemon=True).start()

        btn_gen.clicked.connect(generate_ai)
        btn_close.clicked.connect(dialog.reject)
        btn_box.addWidget(btn_gen)
        btn_box.addWidget(btn_close)
        layout.addLayout(btn_box)

        dialog.exec()

    def _call_gemini_api(self, api_key, theme, dialog, status_label):
        try:
            prompt = (
                f"Generate a professional, natural 1-2 sentence English statement (~15-25 words) for an international senior tech interview about '{theme}'. "
                "Return ONLY a JSON object with keys: category, english, translation, tip. "
                "translation in Portuguese, tip in Portuguese."
            )
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
            req_data = {
                "contents": [{"parts": [{"text": prompt}]}]
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(req_data).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                res_json = json.loads(resp.read().decode("utf-8"))
                text_content = res_json["candidates"][0]["content"]["parts"][0]["text"]
                # clean markdown if present
                text_content = text_content.replace("```json", "").replace("```", "").strip()
                new_item = json.loads(text_content)
                
                # Append to phrases.json
                self.phrases.append({
                    "id": len(self.phrases) + 1,
                    "category": new_item.get("category", theme),
                    "english": new_item.get("english", ""),
                    "translation": new_item.get("translation", ""),
                    "tip": new_item.get("tip", "")
                })
                with open(PHRASES_PATH, "w", encoding="utf-8") as f:
                    json.dump(self.phrases, f, indent=2, ensure_ascii=False)
                
                self.queue.append(self.phrases[-1])
                status_label.setText("Frase gerada e salva com sucesso!")
                QTimer.singleShot(1500, dialog.accept)
        except Exception as e:
            status_label.setText(f"Erro ao chamar API: {str(e)}")

    def trigger_popup(self):
        if self.popup:
            self.popup.close()

        if not self.queue:
            self.queue = list(self.phrases)
            random.shuffle(self.queue)

        phrase_data = self.queue.pop(0)
        self.popup = PopupWidget(phrase_data, self.queue, self.get_tts_config)
        self.popup.show()


class PopupWidget(QWidget):
    audio_state_changed = Signal(str, str)

    def __init__(self, phrase_data, queue, tts_config_provider):
        super().__init__()
        self.phrase_data = phrase_data
        self.queue = queue
        self.tts_config_provider = tts_config_provider
        self._audio_proc = None
        self._audio_lock = threading.Lock()
        self._play_seq = 0
        self.audio_state_changed.connect(self._on_audio_state_changed)
        self.init_ui()

    def init_ui(self):
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setFixedWidth(420)

        # Dark mode styling (opaque background)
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

        # Top row: Category tag & Close button
        top_layout = QHBoxLayout()
        cat_label = QLabel(f"🏷️ {self.phrase_data.get('category', 'Technical English')}")
        cat_label.setStyleSheet("color: #63b3ed; font-size: 11px; font-weight: bold;")
        top_layout.addWidget(cat_label)
        top_layout.addStretch()

        btn_close = QPushButton("×")
        btn_close.setFixedSize(28, 28)
        btn_close.setStyleSheet("background: transparent; color: #a0aec0; font-size: 18px; font-weight: bold;")
        btn_close.clicked.connect(self.close)
        top_layout.addWidget(btn_close)
        main_layout.addLayout(top_layout)

        # English Phrase
        self.eng_label = QLabel(self.phrase_data.get('english', ''))
        self.eng_label.setWordWrap(True)
        self.eng_label.setStyleSheet("font-size: 15px; font-weight: bold; color: #f7fafc; line-height: 1.4;")
        main_layout.addWidget(self.eng_label)

        # Translation & Tip container (collapsible)
        self.details_frame = QFrame()
        self.details_frame.setStyleSheet("background-color: #2d3748; border-radius: 8px; padding: 10px;")
        details_layout = QVBoxLayout(self.details_frame)
        details_layout.setContentsMargins(8, 8, 8, 8)
        details_layout.setSpacing(6)

        trans_title = QLabel("<b>Tradução:</b>")
        trans_title.setStyleSheet("color: #a0aec0; font-size: 11px;")
        details_layout.addWidget(trans_title)

        self.trans_label = QLabel(self.phrase_data.get('translation', ''))
        self.trans_label.setWordWrap(True)
        self.trans_label.setStyleSheet("color: #edf2f7; font-size: 13px;")
        details_layout.addWidget(self.trans_label)

        tip_title = QLabel("<b>Dica de Uso / Pronúncia:</b>")
        tip_title.setStyleSheet("color: #a0aec0; font-size: 11px; margin-top: 4px;")
        details_layout.addWidget(tip_title)

        self.tip_label = QLabel(self.phrase_data.get('tip', ''))
        self.tip_label.setWordWrap(True)
        self.tip_label.setStyleSheet("color: #f6e05e; font-size: 12px; font-style: italic;")
        details_layout.addWidget(self.tip_label)

        self.details_frame.hide()
        main_layout.addWidget(self.details_frame)

        # Action Buttons Layout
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

        # Bottom Controls Layout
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
        x = screen.width() - self.width() - 24
        y = 48
        self.move(x, y)

    def toggle_details(self):
        if self.details_frame.isVisible():
            self.details_frame.hide()
        else:
            self.details_frame.show()
        self.adjustSize()

    def _on_audio_state_changed(self, button_text, warning_text):
        self.btn_play.setText(button_text)
        if warning_text:
            self.audio_status_label.setText(f"⚠️ {warning_text}")
            self.audio_status_label.show()
        else:
            self.audio_status_label.hide()
        self.adjustSize()

    def _stop_current_audio(self):
        with self._audio_lock:
            self._play_seq += 1
            if self._audio_proc and self._audio_proc.poll() is None:
                try:
                    self._audio_proc.terminate()
                except Exception:
                    pass
            self._audio_proc = None
            return self._play_seq

    def closeEvent(self, event):
        self._stop_current_audio()
        super().closeEvent(event)

    def play_audio(self):
        text = self.phrase_data.get('english', '')
        tts_config = self.tts_config_provider()
        seq = self._stop_current_audio()
        threading.Thread(target=self._speak_text, args=(text, tts_config, seq), daemon=True).start()

    def _speak_text(self, text, tts_config, seq):
        try:
            self.audio_state_changed.emit("⏳ Gerando...", "")
            audio_path, warning = synthesize_audio(text, tts_config)
            with self._audio_lock:
                if seq != self._play_seq:
                    return
            self.audio_state_changed.emit("🔊 Ouvindo...", warning or "")

            proc = start_audio_player(audio_path)
            with self._audio_lock:
                if seq != self._play_seq:
                    proc.terminate()
                    return
                self._audio_proc = proc
            proc.wait()

            with self._audio_lock:
                if seq != self._play_seq:
                    return
            self.audio_state_changed.emit("▶ Ouvir", warning or "")
        except Exception as e:
            print(f"Audio playback error: {e}")
            with self._audio_lock:
                if seq != self._play_seq:
                    return
            self.audio_state_changed.emit("▶ Ouvir", f"Erro de áudio: {e}")

    def repeat_later(self):
        # Put back into queue
        self.queue.append(self.phrase_data)
        self.close()


def main():
    app_instance = TechEnglishPopupApp()
    sys.exit(app_instance.app.exec())

if __name__ == "__main__":
    main()
