from __future__ import annotations

import re
import unicodedata
import urllib.parse
from datetime import date
from pathlib import PurePosixPath

from tech_english.phrases import Phrase


HUB_NOTE_NAME = "Tech English Hub"


def sanitize_note_name(raw: str, max_len: int = 72) -> str:
    """Convert arbitrary text into a clean Obsidian-safe filename (without .md)."""
    text = raw.replace("/", " - ").replace("\\", " - ")
    text = re.sub(r'[:*?"<>|#^[\]]+', "", text)
    text = re.sub(r"\s+", " ", text).strip(" .-_")
    if not text:
        return "Untitled"
    return text[:max_len].rstrip(" .-_")


def sanitize_folder_path(folder: str) -> str:
    """Normalize a vault-relative folder path using POSIX slashes."""
    parts = [sanitize_note_name(p) for p in folder.replace("\\", "/").split("/") if p.strip()]
    return "/".join(parts)


def slugify_tag(raw: str) -> str:
    """Produce a valid Obsidian tag segment (letters, numbers, hyphens)."""
    normalized = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return slug or "general"


class ObsidianLinkBuilder:
    """Builds obsidian:// deep links, wikilinks, and markdown links."""

    @staticmethod
    def note_relative_path(phrase: Phrase, folder: str, note_mode: str = "category") -> str:
        clean_folder = sanitize_folder_path(folder)
        if note_mode == "phrase":
            short_snippet = sanitize_note_name(phrase.english, max_len=44)
            note_name = f"Phrase {phrase.id:02d} - {short_snippet}"
        else:
            note_name = sanitize_note_name(phrase.category)
        return str(PurePosixPath(clean_folder) / note_name) if clean_folder else note_name

    @staticmethod
    def hub_relative_path(folder: str) -> str:
        clean_folder = sanitize_folder_path(folder)
        return str(PurePosixPath(clean_folder) / HUB_NOTE_NAME) if clean_folder else HUB_NOTE_NAME

    @staticmethod
    def build_open_uri(vault_name: str, relative_note_path: str) -> str:
        params: dict[str, str] = {"file": relative_note_path}
        if vault_name.strip():
            params["vault"] = vault_name.strip()
        query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        return f"obsidian://open?{query}"

    @staticmethod
    def build_new_note_uri(
        vault_name: str,
        relative_note_path: str,
        content: str,
        append: bool = True,
    ) -> str:
        params: dict[str, str] = {
            "file": relative_note_path,
            "content": content,
        }
        if vault_name.strip():
            params["vault"] = vault_name.strip()
        if append:
            params["append"] = "true"
        query = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        return f"obsidian://new?{query}"

    @staticmethod
    def build_wikilink(relative_note_path: str, heading: str | None = None, alias: str | None = None) -> str:
        target = f"{relative_note_path}#{heading}" if heading else relative_note_path
        if alias:
            return f"[[{target}|{alias}]]"
        return f"[[{target}]]"

    @staticmethod
    def build_markdown_link(label: str, uri: str) -> str:
        return f"[{label}]({uri})"


class ObsidianNoteBuilder:
    """Formats Obsidian-native Markdown study notes with collapsible active-recall callouts."""

    @staticmethod
    def phrase_marker(phrase_id: int) -> str:
        return f"<!-- phrase-id: {phrase_id} -->"

    @staticmethod
    def phrase_heading(phrase: Phrase) -> str:
        return f"Phrase #{phrase.id}"

    @classmethod
    def render_note_header(cls, title: str, category: str, folder: str) -> str:
        hub_path = ObsidianLinkBuilder.hub_relative_path(folder)
        cat_tag = slugify_tag(category)
        today = date.today().isoformat()
        return (
            "---\n"
            f'title: "{title}"\n'
            f'category: "{category}"\n'
            f"updated: {today}\n"
            "tags:\n"
            "  - english/interview\n"
            f"  - tech-english/{cat_tag}\n"
            "---\n\n"
            f"# {title}\n\n"
            f"← Voltar para {ObsidianLinkBuilder.build_wikilink(hub_path, alias='Tech English Study Hub')}\n"
        )

    @classmethod
    def render_phrase_block(
        cls,
        phrase: Phrase,
        vault_name: str,
        relative_note_path: str,
    ) -> str:
        heading = cls.phrase_heading(phrase)
        marker = cls.phrase_marker(phrase.id)
        open_uri = ObsidianLinkBuilder.build_open_uri(vault_name, relative_note_path)
        return (
            f"\n{marker}\n"
            f"## {heading}\n\n"
            f"> [!quote] English\n"
            f"> **{phrase.english}**\n\n"
            f"> [!note]- Tradução (clique para revelar)\n"
            f"> {phrase.translation}\n\n"
            f"> [!tip]- Dica de Uso / Pronúncia\n"
            f"> {phrase.tip}\n\n"
            f"- [ ] Ouvir e repetir em voz alta (shadowing)\n"
            f"- [ ] Usar esta expressão em uma resposta simulada de entrevista\n"
            f"- **Link Obsidian:** {ObsidianLinkBuilder.build_markdown_link(f'{phrase.category} · {heading}', open_uri)}\n"
        )

    @classmethod
    def render_hub_note(
        cls,
        phrases: list[Phrase],
        vault_name: str,
        folder: str,
        note_mode: str = "category",
    ) -> str:
        today = date.today().isoformat()
        grouped: dict[str, list[Phrase]] = {}
        for p in phrases:
            grouped.setdefault(p.category, []).append(p)

        lines = [
            "---",
            f'title: "{HUB_NOTE_NAME}"',
            f"updated: {today}",
            "tags:",
            "  - english/interview",
            "  - tech-english/hub",
            "---",
            "",
            f"# 📚 {HUB_NOTE_NAME}",
            "",
            "Índice central de estudo gerado pelo **Tech English Interview Trainer**.",
            "",
            f"**Total de frases:** {len(phrases)} · **Categorias:** {len(grouped)}",
            "",
            "## Categorias e Links de Estudo",
            "",
        ]

        for category in sorted(grouped.keys()):
            items = grouped[category]
            if note_mode == "category":
                rel_path = ObsidianLinkBuilder.note_relative_path(items[0], folder, "category")
                wikilink = ObsidianLinkBuilder.build_wikilink(rel_path, alias=category)
                open_uri = ObsidianLinkBuilder.build_open_uri(vault_name, rel_path)
                lines.append(f"### {wikilink} ({len(items)} frases) · [Abrir nota]({open_uri})")
                for item in items:
                    heading = cls.phrase_heading(item)
                    deep_wikilink = ObsidianLinkBuilder.build_wikilink(
                        rel_path, heading=heading, alias=f"#{item.id}"
                    )
                    lines.append(f"- {deep_wikilink} — {item.english}")
                lines.append("")
            else:
                lines.append(f"### {category} ({len(items)} frases)")
                for item in items:
                    rel_path = ObsidianLinkBuilder.note_relative_path(item, folder, "phrase")
                    wikilink = ObsidianLinkBuilder.build_wikilink(
                        rel_path, alias=f"#{item.id} · {item.english}"
                    )
                    open_uri = ObsidianLinkBuilder.build_open_uri(vault_name, rel_path)
                    lines.append(f"- {wikilink} · [URI]({open_uri})")
                lines.append("")

        return "\n".join(lines).rstrip() + "\n"
