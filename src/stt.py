from pathlib import Path
from time import perf_counter
from collections import Counter
import re

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from cuda_runtime import configure_cuda_dlls
from valorant_profile import SHORT_CALLOUTS


MODEL_NAME = "small"
COMPUTE_TYPE = "int8_float16"

# Отсекаем очень speech-unlikely результаты.
MAX_NO_SPEECH_PROBABILITY = 0.65

# Очень слабое декодирование.
MIN_AVG_LOGPROB = -1.35


class SpeechRecognizer:
    def __init__(self):
        configure_cuda_dlls()
        started = perf_counter()
        print(f"[STT] Loading {MODEL_NAME} / CUDA / {COMPUTE_TYPE} (offline)")
        self.model = WhisperModel(
            MODEL_NAME, device="cuda", compute_type=COMPUTE_TYPE,
            cpu_threads=2, num_workers=1, local_files_only=True,
        )
        print(f"[STT] Model loaded in {perf_counter()-started:.2f}s")
        # Exercise real kernels before AI-ready, not just model allocation.
        started = perf_counter()
        try:
            warmup = np.zeros(16000, dtype=np.float32)
            self.model.detect_language(audio=warmup, vad_filter=False,
                                       language_detection_threshold=0.0)
            segments, _ = self.model.transcribe(
                warmup, language="en", beam_size=1, temperature=0.0,
                condition_on_previous_text=False, vad_filter=False, max_new_tokens=8)
            list(segments)
        except Exception as exc:
            raise RuntimeError(
                "GPU warmup failed. Check CUDA 12/cuDNN 9 DLLs; "
                "slow CPU fallback is not enabled.") from exc
        print(f"[STT] GPU warmed up in {perf_counter()-started:.2f}s")

    @staticmethod
    def language_route(language, probability, en_probability, duration):
        # English gaming mode. A low/foreign top label is not a reason to drop.
        if language == "ru" and probability >= 0.85 and en_probability <= 0.10:
            return "drop_ru" if duration >= 1.5 else "confirm_ru"
        return "english"

    def _transcribe(self, audio):
        if not isinstance(audio, np.ndarray):
            audio = decode_audio(str(audio), sampling_rate=16000)
        audio = np.asarray(audio, dtype=np.float32)
        duration = len(audio) / 16000
        if audio.ndim != 1 or not len(audio) or not np.isfinite(audio).all():
            raise ValueError("STT requires nonempty finite mono audio at 16 kHz")
        started = perf_counter()
        lang, probability, all_probs = self.model.detect_language(
            audio=audio, vad_filter=False, language_detection_segments=1,
            language_detection_threshold=0.0,
        )
        lid_time = perf_counter() - started
        probs = dict(all_probs)
        route = self.language_route(lang, probability, probs.get("en", 0.0), duration)
        print(f"[LANG] model=small/CUDA; top={lang} p={probability:.2f}; "
              f"en={probs.get('en', 0):.2f}; ru={probs.get('ru', 0):.2f}; "
              f"route={route}; {lid_time*1000:.0f} ms")
        if route == "drop_ru":
            result = dict(
                text="", language=lang, language_probability=probability,
                avg_logprob=0.0, no_speech_prob=0.0, accepted=False,
                drop_reason="confident Russian before decode", segments=[],
                time=0.0, audio_duration=duration,
            )
        else:
            decode_language = "ru" if route == "confirm_ru" else "en"
            result = self._decode(audio, self.model, decode_language)
            if result["accepted"] and route == "confirm_ru" and re.search(r"[А-Яа-яЁё]", result["text"]):
                result["accepted"] = False
                result["drop_reason"] = "confident Russian confirmed by Cyrillic transcription"
            # Do not interpret forced-language probability=1.0 as measured LID.
            result["language"] = lang
            result["language_probability"] = float(probability)
            result["decode_language"] = decode_language
        result["route"] = route
        result["lid_time"] = lid_time
        result["time"] = perf_counter() - started
        print(f"[STT ROUTE] {route}; accepted={result['accepted']}; "
              f"reason={result['drop_reason']}; total={result['time']*1000:.0f} ms")
        return result

    # --------------------------------------------------------
    # HALLUCINATION / REPETITION FILTERS
    # --------------------------------------------------------

    def _has_repetition_loop(self, text: str) -> bool:
        words = re.findall(
            r"[a-zA-Z0-9']+",
            text.lower(),
        )

        if len(words) < 6:
            return False

        # Один и тот же токен повторяется ненормально часто.
        counts = Counter(words)

        _, most_common_count = (
            counts.most_common(1)[0]
        )

        if most_common_count >= 6:
            return True

        # Проверяем повторяющиеся пары:
        # one hp / one hp / one hp ...
        bigrams = [
            (words[i], words[i + 1])
            for i in range(
                len(words) - 1
            )
        ]

        if bigrams:
            bigram_counts = Counter(
                bigrams
            )

            _, bigram_count = (
                bigram_counts
                .most_common(1)[0]
            )

            if bigram_count >= 4:
                return True

        return False

    def _too_much_text(
        self,
        text: str,
        audio_duration: float,
    ) -> bool:
        """
        0.7 секунд аудио физически не должны
        превращаться в сотни слов.
        """

        words = text.split()

        # Очень щедрый лимит.
        max_words = max(
            8,
            int(
                audio_duration * 7
            ),
        )

        return (
            len(words)
            > max_words
        )

    # --------------------------------------------------------

    def _decode(self, audio, model, language):
        audio_duration = (
            len(audio) / 16000
            if isinstance(
                audio,
                np.ndarray,
            )
            else 0
        )

        # Ограничиваем декодер.
        #
        # На коротком игровом callout ему нет смысла
        # разрешать генерировать 400+ токенов.
        max_new_tokens = min(
            96,
            max(
                20,
                int(
                    audio_duration * 12
                    + 16
                ),
            ),
        )

        start = perf_counter()

        segments, info = (
            model.transcribe(
                audio,

                language=language,

                # Preserve original language for multilingual verification.
                task="transcribe",

                beam_size=1,
                temperature=0.0,

                condition_on_previous_text=False,

                vad_filter=False,

                # ВАЖНО:
                # hotwords полностью убраны.
                hotwords=None,
                initial_prompt=None,

                # Боремся с decoder loops.
                repetition_penalty=1.12,
                no_repeat_ngram_size=3,

                max_new_tokens=(
                    max_new_tokens
                ),

                # Нам не нужны timestamps внутри
                # уже вырезанной VAD-реплики.
                without_timestamps=True,

                no_speech_threshold=None,  # Log/filter ourselves; preserve short VAD speech.
                log_prob_threshold=-1.0,
                compression_ratio_threshold=2.4,

                language_detection_segments=1,
            )
        )

        segments = list(
            segments
        )

        elapsed = (
            perf_counter() - start
        )

        text = " ".join(
            segment.text.strip()
            for segment in segments
            if segment.text.strip()
        ).strip()

        # ----------------------------------------------------
        # CONFIDENCE
        # ----------------------------------------------------

        if segments:
            durations = [
                max(
                    segment.end
                    - segment.start,
                    0.01,
                )
                for segment in segments
            ]

            total_duration = sum(
                durations
            )

            avg_logprob = (
                sum(
                    segment.avg_logprob
                    * duration
                    for (
                        segment,
                        duration,
                    )
                    in zip(
                        segments,
                        durations,
                    )
                )
                / total_duration
            )

            max_no_speech = max(
                segment.no_speech_prob
                for segment
                in segments
            )

        else:
            avg_logprob = -10.0
            max_no_speech = 1.0

        # ----------------------------------------------------
        # ACCEPT / DROP
        # ----------------------------------------------------

        accepted = True
        drop_reason = None
        # Only known short callouts get a modest confidence allowance.
        normalized = text.lower().strip(" .!?,")
        known_short = audio_duration < 2.0 and normalized in SHORT_CALLOUTS
        min_logprob = -1.6 if known_short else MIN_AVG_LOGPROB
        max_no_speech_limit = 0.80 if known_short else MAX_NO_SPEECH_PROBABILITY

        if not text:
            accepted = False
            drop_reason = (
                "empty transcription"
            )

        elif (
            max_no_speech
            > max_no_speech_limit
        ):
            accepted = False
            drop_reason = (
                "high no-speech: "
                f"{max_no_speech:.2f}"
            )

        elif (
            avg_logprob
            < min_logprob
        ):
            accepted = False
            drop_reason = (
                "low logprob: "
                f"{avg_logprob:.2f}"
            )

        elif self._has_repetition_loop(
            text
        ):
            accepted = False
            drop_reason = (
                "repetition loop"
            )

        elif self._too_much_text(
            text,
            audio_duration,
        ):
            accepted = False
            drop_reason = (
                "implausible text length"
            )

        print(f"[STT DECODE] model=small/CUDA/{COMPUTE_TYPE}; "
              f"language={info.language}; language_p={info.language_probability:.2f}; "
              f"forced={language is not None}; text={text!r}; "
              f"logprob={avg_logprob:.2f}; no_speech={max_no_speech:.2f}; "
              f"decode={elapsed*1000:.0f} ms")
        return {
            "text": text,

            "language": (
                info.language
            ),

            "language_probability": (
                info.language_probability
            ),

            "avg_logprob": (
                avg_logprob
            ),

            "no_speech_prob": (
                max_no_speech
            ),

            "accepted": (
                accepted
            ),

            "drop_reason": (
                drop_reason
            ),

            "segments": (
                segments
            ),

            "time": (
                elapsed
            ),

            "audio_duration": (
                audio_duration
            ),
        }

    def transcribe(
        self,
        audio_path: str,
    ):
        return self._transcribe(
            str(
                Path(audio_path)
            )
        )

    def transcribe_samples(
        self,
        samples: np.ndarray,
    ):
        samples = np.asarray(
            samples,
            dtype=np.float32,
        )

        return self._transcribe(
            samples
        )