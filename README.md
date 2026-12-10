# speech2text

Local, zero-cost, system-wide speech-to-text for Windows.
Hold a hotkey → speak → cleaned text is pasted at the cursor.

## Stack
- **faster-whisper** — local STT (Whisper small; GPU/float16 if available, else CPU/int8)
- **onnx-asr** — optional Parakeet TDT 0.6B v3 engine (CPU, 25 European languages incl. Latvian)
- **pynput** — global hotkey (Ctrl+Win) + Ctrl+V paste simulation
- **pystray** — system tray icon (green=idle, red=recording, yellow=processing)

## Usage
```
python main.py
```
| Action | Result |
|---|---|
| Hold Ctrl+Win | Start recording (tray → red) |
| Release either key | Stop + process (tray → yellow) |
| Done | Text pasted at cursor; also in clipboard as fallback |
| Tray → Quit | Exit |

## Setup
```
pip install -r requirements.txt
```
Requires Python 3.10+.

## How it works
1. Hold Ctrl+Win — recording starts, tray turns red, beep sounds
2. Speak
3. Release either key — recording stops, tray turns yellow
4. Whisper transcribes the audio locally on CPU
5. Regex cleaner removes filler words and stutters
6. Text is copied to clipboard and pasted at the cursor via Ctrl+V

## Regex cleaning
Runs automatically after every transcription. Removes:
- **Filler words**: um, uh, ah, er, hmm, mhm, huh, you know, i mean, so, basically, literally, right, okay, ok, actually, honestly, obviously, clearly, anyway
- **Stutters**: immediate word repetition ("the the cat" → "the cat")

## Key files
| File | Role |
|---|---|
| `config.py` | All settings — model size, language, beep tones |
| `main.py` | App entry point; wires all components together |
| `state.py` | Thread-safe state machine: IDLE → RECORDING → PROCESSING → IDLE |
| `transcriber.py` | STT wrapper — faster-whisper or Parakeet (onnx-asr) |
| `settings.py` | Persisted user settings (`~/.speech2text/settings.json`) |
| `regex_cleaner.py` | Filler word and stutter removal |
| `output_handler.py` | Clipboard write + Ctrl+V paste simulation |
| `tray_icon.py` | System tray icon with colour-coded status |
| `hotkey_listener.py` | Push-to-talk: Ctrl+Win hold/release detection |

## Architecture note
`pystray` owns the main thread (Windows requirement). Whisper transcription runs on a daemon worker thread spawned per recording. The hotkey listener runs on its own daemon thread.

## Speech engine (Whisper or Parakeet)
Tray → **Speech engine** switches between:
- **Whisper** — uses the `initial_prompt` and per-project vocab files. Best with a GPU.
- **Parakeet v3** — runs on CPU (laptops). Auto-detects language (25 European languages incl. Latvian).
  No prompt input, so vocab files are ignored.

The choice is saved to `~/.speech2text/settings.json` and used on the next start
(`config.STT_ENGINE` is only the default). The Parakeet model (~0.7 GB, int8) downloads
from Hugging Face on first use and is cached in the Hugging Face cache folder.
If it fails to load, the app falls back to Whisper.

## GPU or CPU (per PC)
`WHISPER_DEVICE = "auto"` (default) uses an NVIDIA GPU if CUDA works, otherwise CPU.
The console says which one is used: `Model ready on CUDA (float16)` or `on CPU (int8)`.
If CUDA fails to load (e.g. missing cuBLAS/cuDNN DLLs), it falls back to CPU and prints why.

To force a device on one PC only, without touching `config.py`, add to `~/.speech2text/settings.json`:
```json
{"whisper_device": "cuda", "whisper_compute_type": "float16"}
```

## Changing the model
Edit `config.py`:
- `WHISPER_MODEL_SIZE` — `tiny` / `base` / `small` / `medium` / `large-v3`
- `WHISPER_LANGUAGE` — set to `None` for auto-detect (slower)
