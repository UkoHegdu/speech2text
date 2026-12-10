"""
Speech2Text — local speech-to-text with Whisper + Ollama cleanup.

Hotkey : Hold Ctrl+Win to record; release either key to stop.
Output : cleaned text pasted at cursor via Ctrl+V; also stored in clipboard
Quit   : right-click the system tray icon -> Quit
"""

import sys
import threading
from typing import Optional

import config
import regex_cleaner
import settings
import usb_recovery
import vocab_manager
import window_tracker
from audio_recorder import AudioRecorder
from hotkey_listener import HotkeyListener
from llm_cleaner import LLMCleaner
from output_handler import OutputHandler
from state import AppState, AppStatus
from transcriber import Transcriber
from tray_icon import TrayIcon


class SpeechToTextApp:
    def __init__(self) -> None:
        self.state   = AppState()
        self.recorder = AudioRecorder()
        self.transcriber = Transcriber()
        self.cleaner  = LLMCleaner()
        self.output   = OutputHandler()
        self.tray     = TrayIcon(
            on_quit=self.shutdown,
            on_edit_vocab=self._edit_vocab,
            get_project_name=window_tracker.last_project,  # tray label: recent history is fine
            on_toggle_vad=self._toggle_vad,
            on_set_engine=self._set_engine,
        )
        self.hotkey   = HotkeyListener(on_start=self._start_recording, on_stop=self._stop_and_process)
        self._worker: Optional[threading.Thread] = None

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def run(self) -> None:
        self._startup_checks()
        window_tracker.start()
        print(f"[Speech2Text] Preloading {self.transcriber.engine_name}…")
        try:
            self.transcriber.preload()
        except Exception as exc:
            if config.STT_ENGINE == "whisper":
                raise
            print(f"[Speech2Text] Could not load {self.transcriber.engine_name}: {exc}. "
                  "Falling back to Whisper.")
            settings.set_engine("whisper")
            self.transcriber.preload()
        print("[Speech2Text] Ready.  Hotkey: Hold Ctrl+Win")

        self.hotkey.start()
        self.tray.start()   # Blocks main thread until Quit is clicked

    def shutdown(self) -> None:
        print("[Speech2Text] Shutting down.")
        self.hotkey.stop()
        if self.state.is_recording():
            self.recorder.stop()
        sys.exit(0)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _start_recording(self) -> None:
        if not self.state.transition_to(AppStatus.RECORDING):
            return
        try:
            self.recorder.start()
        except Exception as exc:
            print(f"[Speech2Text] Microphone error: {exc}")
            self.state.transition_to(AppStatus.IDLE)
            self.tray.update(AppStatus.IDLE)
            return

        self.tray.update(AppStatus.RECORDING)
        print("[Speech2Text] Recording…")

    def _stop_and_process(self) -> None:
        if not self.state.transition_to(AppStatus.PROCESSING):
            return
        self.tray.update(AppStatus.PROCESSING)
        print("[Speech2Text] Processing…")

        self._worker = threading.Thread(target=self._worker_fn, daemon=True)
        self._worker.start()

    def _worker_fn(self) -> None:
        try:
            audio = self.recorder.stop()

            if self.recorder.is_silent(audio):
                print("[Speech2Text] Mic captured silence — attempting USB auto-recovery.")
                outcome = usb_recovery.trigger()
                messages = {
                    "triggered": "Recording was silent. Auto-recovery triggered for "
                    "the USB hub — try recording again in a few seconds.",
                    "cooling_down": "Still silent — the last USB hub restart is still "
                    "settling. Wait a few more seconds before trying again.",
                    "failed": "Recording was silent, and auto-recovery failed to "
                    "trigger. Try re-plugging the mic or power-cycling the hub.",
                }
                self.tray.notify(messages[outcome], title="Speech2Text — Mic issue")
                return

            if self.recorder.is_too_short(audio):
                print("[Speech2Text] No audio captured — too short.")
                return

            # Transcribe — inject vocab for the current project
            project = window_tracker.current_project()
            terms = vocab_manager.load_terms(project)
            if terms and config.STT_ENGINE == "whisper":
                print(f"[Speech2Text] Vocab ({project or 'global'}): {terms}")
            print(f"[Speech2Text] Transcribing ({self.transcriber.engine_name})…")
            raw = self.transcriber.transcribe(audio, vocab_terms=terms or None)
            if not raw.strip():
                print("[Speech2Text] Nothing recognised.")
                return
            print(f"[Speech2Text] Raw      : {raw}")

            # Regex pass — fast, always available
            if config.REGEX_CLEAN_ENABLED:
                cleaned = regex_cleaner.clean(raw)
                print(f"[Speech2Text] Regex    : {cleaned}")
            else:
                cleaned = raw

            # LLM pass — optional second pass via Ollama
            if config.LLM_ENABLED:
                print("[Speech2Text] Cleaning with Ollama…")
                cleaned = self.cleaner.clean(cleaned)
                print(f"[Speech2Text] LLM      : {cleaned}")

            # Deliver
            self.output.deliver(cleaned)
            print("[Speech2Text] Pasted ✓")

        except Exception as exc:
            print(f"[Speech2Text] Error: {exc}")

        finally:
            self.state.transition_to(AppStatus.IDLE)
            self.tray.update(AppStatus.IDLE)

    # ------------------------------------------------------------------

    def _edit_vocab(self, project: str) -> None:
        vocab_manager.open_for_editing(project)

    def _set_engine(self, engine: str) -> None:
        if engine == config.STT_ENGINE:
            return
        previous = config.STT_ENGINE
        settings.set_engine(engine)
        print(f"[Speech2Text] Engine: {self.transcriber.engine_name} — loading in background…")
        # Load now so the next recording isn't delayed; the transcriber's lock
        # makes a recording that starts meanwhile wait for the load to finish.
        threading.Thread(target=self._preload_engine, args=(previous,), daemon=True).start()

    def _preload_engine(self, fallback: str) -> None:
        name = self.transcriber.engine_name
        try:
            self.transcriber.preload()
            self.tray.notify(f"Now using {name}.")
        except Exception as exc:
            print(f"[Speech2Text] Could not load {name}: {exc}. Reverting to {fallback}.")
            settings.set_engine(fallback)
            self.tray.notify(f"Could not load {name}: {exc}. Still using {fallback}.",
                             title="Speech2Text — Engine error")
            self.transcriber.preload()

    def _toggle_vad(self) -> None:
        config.WHISPER_VAD_FILTER = not config.WHISPER_VAD_FILTER
        state = "ON" if config.WHISPER_VAD_FILTER else "OFF"
        print(f"[Speech2Text] VAD filter: {state}")

    def _startup_checks(self) -> None:
        if config.LLM_ENABLED:
            if self.cleaner.is_available():
                print(f"[Speech2Text] Ollama OK — model: {config.OLLAMA_MODEL}")
            else:
                print(
                    "[Speech2Text] WARNING: Ollama not reachable at "
                    f"{config.OLLAMA_BASE_URL}. LLM cleanup disabled."
                )
                config.LLM_ENABLED = False


# ----------------------------------------------------------------------

def main() -> None:
    settings.load()
    app = SpeechToTextApp()
    app.run()


if __name__ == "__main__":
    main()
