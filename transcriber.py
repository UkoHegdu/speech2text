import threading

import numpy as np

import config


class Transcriber:
    """Wraps the active STT engine (faster-whisper or Parakeet via onnx-asr).

    The model for config.STT_ENGINE is loaded lazily on first use. If the
    engine setting changes, the old model is dropped and the new one loaded on
    the next call. A lock keeps a reload from racing a running transcription.
    """

    def __init__(self) -> None:
        self._model = None
        self._engine: str | None = None
        self._lock = threading.Lock()

    def _ensure_loaded(self) -> None:
        engine = config.STT_ENGINE
        if self._model is not None and self._engine == engine:
            return
        self._model = None  # free the previous engine before loading the next
        if engine == "parakeet":
            self._model = self._load_parakeet()
        else:
            self._model = self._load_whisper()
        self._engine = engine

    @staticmethod
    def _cuda_available() -> bool:
        try:
            import ctranslate2
            return ctranslate2.get_cuda_device_count() > 0
        except Exception:
            return False

    @classmethod
    def _load_whisper(cls):
        device = config.WHISPER_DEVICE
        if device == "auto":
            device = "cuda" if cls._cuda_available() else "cpu"
        try:
            return cls._load_whisper_on(device)
        except Exception as exc:
            if device != "cuda":
                raise
            # Typical cause on Windows: CUDA/cuDNN DLLs (cublas64_12.dll, cudnn*) missing.
            print(f"[Transcriber] CUDA failed ({exc}). Falling back to CPU.")
            return cls._load_whisper_on("cpu", force_compute_type="int8")

    @staticmethod
    def _load_whisper_on(device: str, force_compute_type: str | None = None):
        from faster_whisper import WhisperModel
        compute_type = force_compute_type or config.WHISPER_COMPUTE_TYPE
        if compute_type == "auto":
            compute_type = "float16" if device == "cuda" else "int8"
        print(f"[Transcriber] Loading Whisper '{config.WHISPER_MODEL_SIZE}' on {device} ({compute_type})…")
        model = WhisperModel(config.WHISPER_MODEL_SIZE, device=device, compute_type=compute_type)
        if device == "cuda":
            # Run one tiny pass now: missing CUDA libraries often only fail on first use.
            segments, _ = model.transcribe(np.zeros(16000, dtype=np.float32), language="en")
            list(segments)
        print(f"[Transcriber] Model ready on {device.upper()} ({compute_type}).")
        return model

    @staticmethod
    def _load_parakeet():
        import onnx_asr
        quant = config.PARAKEET_QUANTIZATION or None
        print(f"[Transcriber] Loading Parakeet '{config.PARAKEET_MODEL}' ({quant or 'full precision'})… "
              "first run downloads the model.")
        model = onnx_asr.load_model(
            config.PARAKEET_MODEL,
            quantization=quant,
            providers=["CPUExecutionProvider"],
        )
        print("[Transcriber] Model ready.")
        return model

    @property
    def engine_name(self) -> str:
        if config.STT_ENGINE == "parakeet":
            return "Parakeet v3"
        return f"Whisper {config.WHISPER_MODEL_SIZE}"

    def preload(self) -> None:
        """Load the active engine now so the first transcription isn't slow."""
        with self._lock:
            self._ensure_loaded()

    def transcribe(self, audio: np.ndarray, vocab_terms: list[str] | None = None) -> str:
        """Return a transcript string from a float32 audio array.

        vocab_terms: domain-specific words/phrases appended to Whisper's initial
        prompt so it biases toward their spelling (e.g. 'Kalman filter').
        Ignored by Parakeet, which has no prompt input.
        """
        with self._lock:
            self._ensure_loaded()
            if self._engine == "parakeet":
                return self._model.recognize(
                    audio.astype(np.float32, copy=False),
                    sample_rate=config.SAMPLE_RATE,
                ).strip()

            prompt = config.WHISPER_INITIAL_PROMPT
            if vocab_terms:
                prompt += " " + ", ".join(vocab_terms) + "."
            segments, _ = self._model.transcribe(
                audio,
                beam_size=5,
                language=config.WHISPER_LANGUAGE,
                vad_filter=config.WHISPER_VAD_FILTER,
                initial_prompt=prompt,
            )
            return " ".join(seg.text.strip() for seg in segments).strip()
