from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from tech_english.config import AppConfig
from tech_english.phrases import Phrase
from .builder import ObsidianLinkBuilder, ObsidianNoteBuilder, sanitize_note_name


@dataclass
class ObsidianActionResult:
    uri: str
    wikilink: str
    markdown_link: str
    note_file: Path | None
    opened: bool
    message: str


@dataclass
class ObsidianExportResult:
    hub_file: Path
    hub_uri: str
    notes_written: int
    phrases_exported: int


class ObsidianService:
    """Creates Obsidian study links, writes Markdown notes to a local vault, and launches obsidian:// URIs."""

    def build_links_for_phrase(self, phrase: Phrase, config: AppConfig) -> tuple[str, str, str]:
        """Return (obsidian_uri, wikilink, markdown_link) for a phrase."""
        vault_name = config.resolve_obsidian_vault_name()
        rel_path = ObsidianLinkBuilder.note_relative_path(
            phrase, config.obsidian_folder, config.obsidian_note_mode
        )
        uri = ObsidianLinkBuilder.build_open_uri(vault_name, rel_path)
        heading = (
            ObsidianNoteBuilder.phrase_heading(phrase)
            if config.obsidian_note_mode == "category"
            else None
        )
        alias = f"{phrase.category} · #{phrase.id}"
        wikilink = ObsidianLinkBuilder.build_wikilink(rel_path, heading=heading, alias=alias)
        markdown_link = ObsidianLinkBuilder.build_markdown_link(alias, uri)
        return uri, wikilink, markdown_link

    def format_clipboard_payload(self, phrase: Phrase, config: AppConfig) -> str:
        """Build a clean study snippet with Wikilink + Obsidian URI ready to paste."""
        uri, wikilink, markdown_link = self.build_links_for_phrase(phrase, config)
        return (
            f"{wikilink}\n"
            f"{markdown_link}\n"
            f"> {phrase.english}"
        )

    def open_or_create_study_note(
        self,
        phrase: Phrase,
        config: AppConfig,
        all_phrases: list[Phrase] | None = None,
        launch: bool = True,
    ) -> ObsidianActionResult:
        """Save note to local vault (when configured) and open in Obsidian via obsidian:// URI."""
        vault_name = config.resolve_obsidian_vault_name()
        rel_path = ObsidianLinkBuilder.note_relative_path(
            phrase, config.obsidian_folder, config.obsidian_note_mode
        )
        open_uri, wikilink, md_link = self.build_links_for_phrase(phrase, config)
        vault_path_str = config.obsidian_vault_path.strip()

        if vault_path_str:
            vault_dir = Path(vault_path_str).expanduser()
            if not vault_dir.exists() or not vault_dir.is_dir():
                raise ValueError(f"Pasta do Vault Obsidian não encontrada: {vault_dir}")

            note_file = self._upsert_phrase_in_vault(vault_dir, phrase, vault_name, config)
            if all_phrases:
                self._write_hub_in_vault(vault_dir, all_phrases, vault_name, config)

            opened = self._launch_uri(open_uri) if launch else False
            msg = (
                f"Nota salva e aberta no Obsidian: {note_file.name}"
                if opened
                else f"Nota salva no vault: {note_file}"
            )
            return ObsidianActionResult(
                uri=open_uri,
                wikilink=wikilink,
                markdown_link=md_link,
                note_file=note_file,
                opened=opened,
                message=msg,
            )

        # Fallback when no local vault folder is configured: use obsidian://new URI directly
        block = ObsidianNoteBuilder.render_phrase_block(phrase, vault_name, rel_path)
        new_uri = ObsidianLinkBuilder.build_new_note_uri(
            vault_name=vault_name,
            relative_note_path=rel_path,
            content=block.lstrip("\n"),
            append=True,
        )
        opened = self._launch_uri(new_uri) if launch else False
        msg = (
            "Abrindo nota de estudo no Obsidian via URI..."
            if opened
            else "Link Obsidian gerado (configure o Obsidian/xdg-open para abrir automaticamente)."
        )
        return ObsidianActionResult(
            uri=new_uri,
            wikilink=wikilink,
            markdown_link=md_link,
            note_file=None,
            opened=opened,
            message=msg,
        )

    def export_all_phrases(
        self,
        phrases: list[Phrase],
        config: AppConfig,
        open_hub: bool = True,
    ) -> ObsidianExportResult:
        """Export every phrase in the bank to the local Obsidian vault + generate Study Hub."""
        vault_path_str = config.obsidian_vault_path.strip()
        if not vault_path_str:
            raise ValueError(
                "Configure a Pasta local do Vault Obsidian em Configurações antes de exportar todo o banco."
            )

        vault_dir = Path(vault_path_str).expanduser()
        if not vault_dir.exists() or not vault_dir.is_dir():
            raise ValueError(f"Pasta do Vault Obsidian não encontrada: {vault_dir}")

        vault_name = config.resolve_obsidian_vault_name()
        touched_files: set[Path] = set()
        for phrase in phrases:
            note_file = self._upsert_phrase_in_vault(vault_dir, phrase, vault_name, config)
            touched_files.add(note_file)

        hub_file = self._write_hub_in_vault(vault_dir, phrases, vault_name, config)
        hub_rel = ObsidianLinkBuilder.hub_relative_path(config.obsidian_folder)
        hub_uri = ObsidianLinkBuilder.build_open_uri(vault_name, hub_rel)

        if open_hub:
            self._launch_uri(hub_uri)

        return ObsidianExportResult(
            hub_file=hub_file,
            hub_uri=hub_uri,
            notes_written=len(touched_files) + 1,
            phrases_exported=len(phrases),
        )

    def _upsert_phrase_in_vault(
        self,
        vault_dir: Path,
        phrase: Phrase,
        vault_name: str,
        config: AppConfig,
    ) -> Path:
        rel_path = ObsidianLinkBuilder.note_relative_path(
            phrase, config.obsidian_folder, config.obsidian_note_mode
        )
        note_file = vault_dir / f"{rel_path}.md"
        note_file.parent.mkdir(parents=True, exist_ok=True)

        marker = ObsidianNoteBuilder.phrase_marker(phrase.id)
        block = ObsidianNoteBuilder.render_phrase_block(phrase, vault_name, rel_path)

        if note_file.exists():
            existing = note_file.read_text(encoding="utf-8")
            if marker in existing:
                return note_file
            updated = existing.rstrip() + "\n" + block
            note_file.write_text(updated, encoding="utf-8")
            return note_file

        title = (
            f"Phrase #{phrase.id} — {sanitize_note_name(phrase.category)}"
            if config.obsidian_note_mode == "phrase"
            else sanitize_note_name(phrase.category)
        )
        header = ObsidianNoteBuilder.render_note_header(title, phrase.category, config.obsidian_folder)
        note_file.write_text(header + block, encoding="utf-8")
        return note_file

    def _write_hub_in_vault(
        self,
        vault_dir: Path,
        phrases: list[Phrase],
        vault_name: str,
        config: AppConfig,
    ) -> Path:
        hub_rel = ObsidianLinkBuilder.hub_relative_path(config.obsidian_folder)
        hub_file = vault_dir / f"{hub_rel}.md"
        hub_file.parent.mkdir(parents=True, exist_ok=True)
        content = ObsidianNoteBuilder.render_hub_note(
            phrases=phrases,
            vault_name=vault_name,
            folder=config.obsidian_folder,
            note_mode=config.obsidian_note_mode,
        )
        hub_file.write_text(content, encoding="utf-8")
        return hub_file

    @staticmethod
    def _launch_uri(uri: str) -> bool:
        opener = shutil.which("xdg-open") or shutil.which("gio")
        if not opener:
            return False
        cmd = [opener, "open", uri] if Path(opener).name == "gio" else [opener, uri]
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            return False
