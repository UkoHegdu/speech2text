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
1. Hold Ctrl+Win — recording starts, tray turns red
2. Speak
3. Release either key — recording stops, tray turns yellow
4. If the recording is silent (dead mic), USB auto-recovery is triggered instead — see below
5. Whisper transcribes the audio locally (GPU if available, else CPU), biased by the vocabulary for the active window
6. Regex cleaner removes filler words and stutters
7. Text is copied to clipboard and pasted at the cursor via Ctrl+V

## Regex cleaning
Runs automatically after every transcription. Removes:
- **Filler words**: um, uh, ah, er, hmm, mhm, huh, you know, i mean, so, basically, literally, right, okay, ok, actually, honestly, obviously, clearly, anyway
- **Stutters**: immediate word repetition ("the the cat" → "the cat")

## Key files
| File | Role |
|---|---|
| `config.py` | All defaults — engine, model size, device, language |
| `main.py` | App entry point; wires all components together |
| `state.py` | Thread-safe state machine: IDLE → RECORDING → PROCESSING → IDLE |
| `transcriber.py` | STT wrapper — faster-whisper or Parakeet (onnx-asr) |
| `settings.py` | Persisted user settings (`~/.speech2text/settings.json`) |
| `regex_cleaner.py` | Filler word and stutter removal |
| `output_handler.py` | Clipboard write + Ctrl+V paste simulation |
| `tray_icon.py` | System tray icon with colour-coded status |
| `hotkey_listener.py` | Push-to-talk: Ctrl+Win hold/release detection |
| `window_tracker.py` | Detects the active VS Code project / Claude window |
| `vocab_manager.py` | Loads and opens the per-project vocabulary files |
| `usb_recovery.py` | Triggers the USB hub restart task when the mic is dead |
| `scripts/usb_recover.ps1` | The hub restart itself (run elevated by the scheduled task) |

## Architecture note
`pystray` owns the main thread (Windows requirement). Whisper transcription runs on a daemon worker thread spawned per recording. The hotkey listener runs on its own daemon thread.

## Per-window vocabulary
Whisper gets a list of domain terms (project names, libraries, jargon) appended to its
`initial_prompt`, so it spells them correctly. Which list is used depends on the window in
focus when you start recording:

| Foreground window | Vocab file used (in `~/.speech2text/vocab/`) |
|---|---|
| VS Code | `<project>.txt` — project name taken from the window title |
| Claude desktop (`claude.exe`) | `claude.txt` (`config.CLAUDE_VOCAB_PROJECT`), or `<name>.txt` if the title is "&lt;name&gt; - Claude" |
| Anything else | none |

`_global.txt` is always added on top. Format: one term per line, `#` for comments.

Tray → **Edit vocabulary for '&lt;project&gt;'** creates the file if missing and opens it in
Notepad. The tray remembers the last editor project for 5 minutes, since the editor loses
focus when you click the tray. Edits apply from the next recording, no restart needed.
Vocab files are ignored by Parakeet (no prompt input).

## USB mic auto-recovery (PC-specific)
Built for one PC where the webcam mic sits behind a monitor's USB hub chain and sometimes
goes dead (records pure silence) until the USB hub is restarted.

1. After each recording, if the audio RMS is below `SILENCE_RMS_THRESHOLD`, it's treated as a
   dead mic: nothing is transcribed and a tray notification is shown.
2. `usb_recovery.py` runs the scheduled task `Speech2Text_USBRecover`, which runs
   `scripts/usb_recover.ps1` with admin rights (no UAC prompt each time).
3. The script runs `pnputil /restart-device` on the USB Root Hub feeding the mic. This briefly
   disconnects every device on that controller, not just the mic.
4. A 10 s cooldown stops repeated attempts from restarting the hub mid-recovery. Wait a few
   seconds and record again.

**Setting it up on another PC** (optional — without the task, you just get a "recovery failed"
notification):
- Find your mic's hub in Device Manager → View → Devices by connection, and put its instance ID
  (Details → Device instance path) into `scripts/usb_recover.ps1`.
- Create the task once from an **elevated** prompt:
  ```
  schtasks /create /tn Speech2Text_USBRecover /sc once /st 00:00 /rl highest /tr "powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"<repo path>\scripts\usb_recover.ps1\""
  ```

## Speech engine (Whisper or Parakeet)
> Parakeet was added to try speech models other than Whisper. Whisper stays the default;
> Parakeet is there for comparing accuracy and speed, and as a CPU option for laptops.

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
