import re


class ValorantSTTCorrector:
    """
    Консервативная коррекция типичных ошибок Whisper
    в Valorant voice chat.

    Здесь исправляем именно STT-ошибки ДО перевода.
    """

    def __init__(self):
        self.rules = [
            # -------------------------------------------------
            # NICE TRY
            # -------------------------------------------------
            (
                r"\bnice dry\b",
                "nice try",
            ),

            # -------------------------------------------------
            # NEON
            # -------------------------------------------------
            (
                r"\bnion\b",
                "Neon",
            ),
            (
                r"\bnean\b",
                "Neon",
            ),

            # Whisper иногда слышит:
            # "Neon behind"
            # как:
            # "Niana Hind"
            (
                r"\bniana\s+hind\b",
                "Neon behind",
            ),
            (
                r"\bniana\s+behind\b",
                "Neon behind",
            ),
            (
                r"\bnion\s+hind\b",
                "Neon behind",
            ),

            # -------------------------------------------------
            # JETT
            #
            # В Valorant "Jet" почти всегда означает Jett,
            # особенно рядом с числом урона.
            # -------------------------------------------------
            (
                r"\bjet(?=\s+\d{1,3}\b)",
                "Jett",
            ),

            # -------------------------------------------------
            # HP spelling
            # -------------------------------------------------
            (
                r"\b1\s*[.\-]?\s*h\s*[.\-]?\s*p\b",
                "1 HP",
            ),
        ]

    def correct(
        self,
        text: str,
        duration: float | None = None,
    ) -> str:
        if not text:
            return text

        corrected = text
        # Confusion from the recorded log. Restrict to a whole short HP callout.
        if (duration is not None and duration <= 2.0
                and re.fullmatch(r"(?:1|one)\s+h\s+b[.!]?", text.strip(), re.IGNORECASE)):
            return "1 HP"

        for pattern, replacement in self.rules:
            corrected = re.sub(
                pattern,
                replacement,
                corrected,
                flags=re.IGNORECASE,
            )

        corrected = self._correct_omen(
            corrected,
            duration,
        )

        # Убираем случайные двойные пробелы.
        corrected = re.sub(
            r"\s{2,}",
            " ",
            corrected,
        ).strip()

        return corrected

    def _correct_omen(
        self,
        text: str,
        duration: float | None,
    ) -> str:
        """
        'oh man' нельзя глобально заменять на Omen,
        потому что это нормальная английская фраза.

        Исправляем только явно игровой контекст.
        """

        # Для длинной обычной речи коррекцию Omen
        # лучше вообще не применять.
        if (
            duration is not None
            and duration > 3.0
        ):
            return text

        result = text

        # Oh man behind
        # Ohman behind
        result = re.sub(
            r"\boh\s*man(?=\s+behind\b)",
            "Omen",
            result,
            flags=re.IGNORECASE,
        )

        result = re.sub(
            r"\bohman(?=\s+behind\b)",
            "Omen",
            result,
            flags=re.IGNORECASE,
        )

        # Oh man 80
        # Ohman 120
        result = re.sub(
            r"\boh\s*man(?=\s+\d{1,3}\b)",
            "Omen",
            result,
            flags=re.IGNORECASE,
        )

        result = re.sub(
            r"\bohman(?=\s+\d{1,3}\b)",
            "Omen",
            result,
            flags=re.IGNORECASE,
        )

        return result