from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2]
PHRASES_PATH = APP_DIR / "phrases.json"
ENV_FILE = APP_DIR / ".env"

CONFIG_DIR = Path.home() / ".config" / "tech-eng-popup"
CONFIG_FILE = CONFIG_DIR / "config.json"
AUDIO_CACHE_DIR = CONFIG_DIR / "audio_cache"

DEFAULT_INTERVAL_MIN = 25
DEFAULT_TTS_ENGINE = "edge"
DEFAULT_EDGE_VOICE = "en-US-AndrewMultilingualNeural"
DEFAULT_GEMINI_VOICE = "Charon"
DEFAULT_SPEECH_RATE = "+0%"
DEFAULT_OBSIDIAN_FOLDER = "Tech English"
DEFAULT_OBSIDIAN_NOTE_MODE = "category"

OBSIDIAN_NOTE_MODES: list[tuple[str, str]] = [
    ("category", "Por categoria + Study Hub (Recomendado)"),
    ("phrase", "Uma nota por frase + Study Hub"),
]

EDGE_VOICES: list[tuple[str, str]] = [
    ("en-US-AndrewMultilingualNeural", "Andrew (US · Masculina · Natural)"),
    ("en-US-AvaMultilingualNeural", "Ava (US · Feminina · Expressiva)"),
    ("en-US-EmmaMultilingualNeural", "Emma (US · Feminina · Natural)"),
    ("en-US-BrianMultilingualNeural", "Brian (US · Masculina · Clara)"),
    ("en-GB-RyanNeural", "Ryan (UK · Masculina)"),
    ("en-GB-SoniaNeural", "Sonia (UK · Feminina)"),
    ("random", "Aleatória (Alternar vozes/sotaques)"),
]

GEMINI_VOICES: list[tuple[str, str]] = [
    ("Charon", "Charon (Masculina · Calma e Profissional)"),
    ("Kore", "Kore (Feminina · Firme e Clara)"),
    ("Puck", "Puck (Masculina · Natural e Dinâmica)"),
    ("Aoede", "Aoede (Feminina · Conversacional)"),
    ("Fenrir", "Fenrir (Masculina · Grave e Confiante)"),
    ("random", "Aleatória (Alternar vozes Gemini)"),
]

SPEECH_RATES: list[tuple[str, str]] = [
    ("-15%", "0.85x (Mais devagar)"),
    ("-10%", "0.90x (Levemente lenta)"),
    ("-5%", "0.95x (Entrevista clara)"),
    ("+0%", "1.00x (Natural)"),
    ("+5%", "1.05x (Um pouco mais rápida)"),
    ("+10%", "1.10x (Rápida)"),
]


def _read_env_file_key(env_path: Path, key: str) -> str:
    if not env_path.exists():
        return ""
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == key:
                return v.strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


@dataclass
class AppConfig:
    interval_min: int = DEFAULT_INTERVAL_MIN
    tts_engine: str = DEFAULT_TTS_ENGINE
    edge_voice: str = DEFAULT_EDGE_VOICE
    gemini_voice: str = DEFAULT_GEMINI_VOICE
    speech_rate: str = DEFAULT_SPEECH_RATE
    gemini_api_key: str = ""
    obsidian_vault_name: str = ""
    obsidian_vault_path: str = ""
    obsidian_folder: str = DEFAULT_OBSIDIAN_FOLDER
    obsidian_note_mode: str = DEFAULT_OBSIDIAN_NOTE_MODE

    def resolve_obsidian_vault_name(self) -> str:
        if self.obsidian_vault_name.strip():
            return self.obsidian_vault_name.strip()
        if self.obsidian_vault_path.strip():
            return Path(self.obsidian_vault_path.strip()).name
        return ""

    def resolve_gemini_api_key(self, env_path: Path = ENV_FILE) -> str:
        """Resolve API key with priority: saved config > env var > project .env file."""
        if self.gemini_api_key.strip():
            return self.gemini_api_key.strip()
        env_val = os.environ.get("GEMINI_API_KEY", "").strip()
        if env_val:
            return env_val
        return _read_env_file_key(env_path, "GEMINI_API_KEY")

    def gemini_key_source(self, env_path: Path = ENV_FILE) -> str:
        if self.gemini_api_key.strip():
            return "config.json (salva no app)"
        if os.environ.get("GEMINI_API_KEY", "").strip():
            return "variável de ambiente GEMINI_API_KEY"
        if _read_env_file_key(env_path, "GEMINI_API_KEY"):
            return "arquivo .env do projeto"
        return "não configurada"


class ConfigRepository:
    """Persists user preferences in ~/.config/tech-eng-popup/config.json."""

    def __init__(self, config_file: Path = CONFIG_FILE):
        self.config_file = config_file

    def load(self) -> AppConfig:
        if not self.config_file.exists():
            return AppConfig()
        try:
            data = json.loads(self.config_file.read_text(encoding="utf-8"))
            return AppConfig(
                interval_min=int(data.get("interval_min", DEFAULT_INTERVAL_MIN)),
                tts_engine=str(data.get("tts_engine", DEFAULT_TTS_ENGINE)),
                edge_voice=str(data.get("edge_voice", DEFAULT_EDGE_VOICE)),
                gemini_voice=str(data.get("gemini_voice", DEFAULT_GEMINI_VOICE)),
                speech_rate=str(data.get("speech_rate", DEFAULT_SPEECH_RATE)),
                gemini_api_key=str(data.get("gemini_api_key", "")),
                obsidian_vault_name=str(data.get("obsidian_vault_name", "")),
                obsidian_vault_path=str(data.get("obsidian_vault_path", "")),
                obsidian_folder=str(data.get("obsidian_folder", DEFAULT_OBSIDIAN_FOLDER)),
                obsidian_note_mode=str(data.get("obsidian_note_mode", DEFAULT_OBSIDIAN_NOTE_MODE)),
            )
        except Exception:
            return AppConfig()

    def save(self, config: AppConfig) -> None:
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(config), indent=2, ensure_ascii=False)
        self.config_file.write_text(payload, encoding="utf-8")
        try:
            os.chmod(self.config_file, 0o600)
        except OSError:
            pass
