from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path


class AudioPlayer:
    """Thread-safe audio player backed by ffplay or mpv."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._seq = 0

    def next_sequence(self) -> int:
        """Stop any active playback and return a fresh playback sequence token."""
        with self._lock:
            self._seq += 1
            self._terminate_locked()
            return self._seq

    def is_current(self, seq: int) -> bool:
        with self._lock:
            return seq == self._seq

    def stop(self) -> None:
        self.next_sequence()

    def play_blocking(self, audio_path: Path, seq: int | None = None) -> bool:
        """Play audio_path and wait until finished. Returns False if superseded."""
        cmd = self._build_command(audio_path)
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with self._lock:
            if seq is not None and seq != self._seq:
                proc.terminate()
                return False
            self._proc = proc

        proc.wait()

        with self._lock:
            if self._proc is proc:
                self._proc = None
            return seq is None or seq == self._seq

    def _terminate_locked(self) -> None:
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except OSError:
                pass
        self._proc = None

    @staticmethod
    def _build_command(audio_path: Path) -> list[str]:
        if shutil.which("ffplay"):
            return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(audio_path)]
        if shutil.which("mpv"):
            return ["mpv", "--no-video", "--really-quiet", str(audio_path)]
        raise RuntimeError("Nenhum player encontrado (instale ffplay ou mpv).")
