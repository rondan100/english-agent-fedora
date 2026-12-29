from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import urllib.parse
import urllib.request
import wave
from pathlib import Path

from .base import TTSProvider


class EdgeTTSProvider(TTSProvider):
    """Microsoft Edge Neural TTS provider (free, MultilingualNeural voices)."""

    name = "edge"
    file_extension = "mp3"

    def synthesize(self, text: str, voice: str, rate: str, output_path: Path) -> None:
        import edge_tts

        tmp_path = output_path.with_suffix(".tmp.mp3")
        if tmp_path.exists():
            tmp_path.unlink()

        async def _run() -> None:
            communicate = edge_tts.Communicate(text, voice, rate=rate, pitch="+0Hz")
            await communicate.save(str(tmp_path))

        asyncio.run(_run())
        if not tmp_path.exists() or tmp_path.stat().st_size <= 1000:
            if tmp_path.exists():
                tmp_path.unlink()
            raise RuntimeError("Arquivo de áudio inválido gerado pelo edge-tts.")
        os.replace(tmp_path, output_path)


class GeminiTTSProvider(TTSProvider):
    """Google Gemini native TTS provider (studio-grade natural speech)."""

    name = "gemini"
    file_extension = "wav"
    MODEL_NAME = "gemini-2.5-flash-preview-tts"

    def __init__(self, api_key: str):
        self.api_key = api_key

    def synthesize(self, text: str, voice: str, rate: str, output_path: Path) -> None:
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
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.MODEL_NAME}:generateContent?key={self.api_key}"
        )
        req_data = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {
                            "voiceName": voice,
                        }
                    }
                },
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(req_data).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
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
            tmp_path.write_bytes(raw_bytes)

        if not tmp_path.exists() or tmp_path.stat().st_size <= 1000:
            if tmp_path.exists():
                tmp_path.unlink()
            raise RuntimeError("Arquivo de áudio inválido retornado pelo Gemini TTS.")
        os.replace(tmp_path, output_path)


class GoogleFallbackProvider(TTSProvider):
    """Last-resort basic TTS fallback via Google Translate endpoint."""

    name = "gtts"
    file_extension = "mp3"

    def synthesize(self, text: str, voice: str, rate: str, output_path: Path) -> None:
        encoded_text = urllib.parse.quote(text)
        url = (
            f"https://translate.google.com/translate_tts?"
            f"ie=UTF-8&q={encoded_text}&tl=en&client=tw-ob"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            audio_data = resp.read()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(audio_data)
