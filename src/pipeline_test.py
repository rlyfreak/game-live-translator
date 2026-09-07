from pathlib import Path
from time import perf_counter

from stt import SpeechRecognizer
from translator import RussianTranslator
from gaming_translator import GamingTranslator


ROOT = Path(__file__).resolve().parent.parent

AUDIO_FILE = ROOT / "samples" / "live_test.wav"


def main():
    if not AUDIO_FILE.exists():
        raise FileNotFoundError(
            f"Audio file not found: {AUDIO_FILE}"
        )

    print("=" * 60)
    print("GAME LIVE TRANSLATOR - PIPELINE TEST")
    print("=" * 60)

    print("\n[1/2] Loading STT...")
    stt = SpeechRecognizer()

    print("\n[2/2] Loading translator...")
    base_translator = RussianTranslator()
    translator = GamingTranslator(base_translator)

    # Прогрев translation engine.
    base_translator.translate("Hello.")

    print("\nReady.")
    print("-" * 60)

    total_start = perf_counter()

    # -------------------------
    # Speech recognition
    # -------------------------

    stt_result = stt.transcribe(
        str(AUDIO_FILE)
    )

    if not stt_result["accepted"]:
        print(f"[DROP] {stt_result['drop_reason']}; text={stt_result['text']!r}; "
              f"STT total={stt_result['time']*1000:.0f} ms")
        return

    english = stt_result["text"]

    # -------------------------
    # Translation
    # -------------------------

    translation_start = perf_counter()

    russian = translator.translate(
        english
    )

    translation_time = (
        perf_counter()
        - translation_start
    )

    total_time = (
        perf_counter()
        - total_start
    )

    print("\nRESULT")
    print("=" * 60)

    print(f"EN: {english}")
    print(f"RU: {russian}")

    print("\nMETRICS")
    print("=" * 60)

    print(
        f"Language:     "
        f"{stt_result['language']}"
    )

    print(
        f"Probability:  "
        f"{stt_result['language_probability']:.3f}"
    )

    print(
        f"STT:          "
        f"{stt_result['time'] * 1000:.0f} ms"
    )

    print(
        f"Translation:  "
        f"{translation_time * 1000:.0f} ms"
    )

    print(
        f"Total:        "
        f"{total_time * 1000:.0f} ms"
    )

    print("\nSEGMENTS")
    print("=" * 60)

    for segment in stt_result["segments"]:
        print(
            f"[{segment.start:.2f} -> "
            f"{segment.end:.2f}] "
            f"{segment.text.strip()}"
        )


if __name__ == "__main__":
    main()