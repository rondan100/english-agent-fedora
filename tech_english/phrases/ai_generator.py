from __future__ import annotations

import json
import urllib.request

from .models import Phrase


class GeminiPhraseGenerator:
    """Generates technical interview phrases using the Gemini REST API."""

    MODEL_NAME = "gemini-2.5-flash"

    def generate(self, api_key: str, theme: str) -> dict[str, str]:
        if not api_key.strip():
            raise ValueError(
                "Chave da API Gemini não configurada. Adicione em Configurações ou no arquivo .env."
            )

        clean_theme = theme.strip() or "MuleSoft / Architecture"
        prompt = (
            f"Generate a professional, natural 1-2 sentence English statement (~15-25 words) "
            f"for an international senior tech interview about '{clean_theme}'. "
            "Return ONLY a JSON object with keys: category, english, translation, tip. "
            "translation in Portuguese, tip in Portuguese."
        )
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.MODEL_NAME}:generateContent?key={api_key}"
        )
        req_data = {"contents": [{"parts": [{"text": prompt}]}]}
        req = urllib.request.Request(
            url,
            data=json.dumps(req_data).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            res_json = json.loads(resp.read().decode("utf-8"))

        text_content = res_json["candidates"][0]["content"]["parts"][0]["text"]
        text_content = text_content.replace("```json", "").replace("```", "").strip()
        new_item = json.loads(text_content)

        return {
            "category": str(new_item.get("category", clean_theme)),
            "english": str(new_item.get("english", "")),
            "translation": str(new_item.get("translation", "")),
            "tip": str(new_item.get("tip", "")),
        }
