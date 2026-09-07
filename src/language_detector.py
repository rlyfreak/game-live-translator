"""Legacy tiny experiment; not used by the current small CUDA live pipeline."""
import time

import numpy as np
from faster_whisper import WhisperModel


class AudioLanguageDetector:
    """
    Локальный language gate перед основным English-only STT.

    Multilingual Whisper tiny используется только для
    определения языка аудио. Полная транскрипция здесь
    не выполняется.
    """

    def __init__(
        self,
        model_name: str = "tiny",
        cpu_threads: int = 2,
    ):
        print(
            f"[LANG] Loading detector: "
            f"{model_name} / CPU INT8 / "
            f"{cpu_threads} threads..."
        )

        started = time.perf_counter()

        self.model = WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",
            cpu_threads=cpu_threads,
            num_workers=1,
            local_files_only=True,
        )

        elapsed = (
            time.perf_counter()
            - started
        )

        print(
            f"[LANG] Detector ready in "
            f"{elapsed:.2f}s"
        )

    def detect(
        self,
        audio: np.ndarray,
    ) -> dict:
        """
        Определяет язык аудиосегмента.

        audio:
            mono float32
            16 kHz

        Возвращает:
            language
            probability
            en_probability
            ru_probability
            time
        """

        if (
            audio is None
            or len(audio) == 0
        ):
            return {
                "language": "unknown",
                "probability": 0.0,
                "en_probability": 0.0,
                "ru_probability": 0.0,
                "time": 0.0,
            }

        audio = np.asarray(
            audio,
            dtype=np.float32,
        )

        started = time.perf_counter()

        language, probability, all_probs = (
            self.model.detect_language(
                audio=audio,
                vad_filter=False,
                language_detection_segments=1,
                language_detection_threshold=0.0,
            )
        )

        elapsed = (
            time.perf_counter()
            - started
        )

        probabilities = dict(
            all_probs
        )

        return {
            "language": language,
            "probability": float(
                probability
            ),
            "en_probability": float(
                probabilities.get(
                    "en",
                    0.0,
                )
            ),
            "ru_probability": float(
                probabilities.get(
                    "ru",
                    0.0,
                )
            ),
            "time": elapsed,
        }

    @staticmethod
    def route(result: dict, duration: float) -> str:
        """Low English probability is uncertainty, not proof of Russian."""
        if duration >= 1.5:
            if result["language"] == "ru" and result["ru_probability"] >= 0.90:
                return "drop_ru"
            if result["language"] == "en" and result["en_probability"] >= 0.65:
                return "english"
        return "verify"

    def should_block_non_english(self, result: dict, duration: float) -> bool:
        # Compatibility: only confidently Russian long segments are blocked.
        return self.route(result, duration) == "drop_ru"
