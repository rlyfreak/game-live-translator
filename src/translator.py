from pathlib import Path
from time import perf_counter
from normalizer import GamingNormalizer

import ctranslate2
from transformers import MarianTokenizer


ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = ROOT / "models" / "marian-en-ru-high-precision"


class RussianTranslator:
    def __init__(self):
        self.tokenizer = MarianTokenizer.from_pretrained(
            MODEL_DIR,
            local_files_only=True,
        )

        self.translator = ctranslate2.Translator(
            str(MODEL_DIR),
            device="cpu",
            compute_type="int8",
            inter_threads=1,
            intra_threads=2,
        )

    def translate(self, text: str) -> str:
        text = text.strip()

        if not text:
            return ""

        input_ids = self.tokenizer.encode(
            text,
            add_special_tokens=True,
        )

        source_tokens = self.tokenizer.convert_ids_to_tokens(
            input_ids
        )

        result = self.translator.translate_batch(
            [source_tokens],
            beam_size=1,
            max_decoding_length=128,
        )[0]

        target_tokens = result.hypotheses[0]

        target_ids = self.tokenizer.convert_tokens_to_ids(
            target_tokens
        )

        translated = self.tokenizer.decode(
            target_ids,
            skip_special_tokens=True,
        )

        return translated.strip()


if __name__ == "__main__":
    translator = RussianTranslator()
    normalizer = GamingNormalizer()

    tests = [
        "They're pushing from B.",
        "There's one guy behind us.",
        "Wait for me, I'm coming.",
        "He is very low, just push him.",
        "I think they're rotating to A.",
        "He's one HP.",
        "Swing him, he's low.",
        "They're rushing B.",
        "Rotate to A.",
        "One is holding mid.",
        "He's behind the box.",
        "Don't peek, wait for me.",
        "They're flanking us.",
    ]

    # Прогрев модели
    translator.translate("Hello.")

    for text in tests:
        normalized = normalizer.normalize(text)

        start = perf_counter()

        translated = translator.translate(normalized)

        elapsed = perf_counter() - start

        print()
        print(f"EN:         {text}")
        print(f"NORMALIZED: {normalized}")
        print(f"RU:         {translated}")
        print(f"Time:       {elapsed * 1000:.0f} ms")