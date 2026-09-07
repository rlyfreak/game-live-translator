import re

from valorant_profile import VALORANT_TERMS


class ValorantTermProtector:
    """
    Защищает названия агентов, оружия и игровых терминов
    от буквального перевода Marian.

    Вместо буквенных placeholders используются длинные
    цифровые токены, потому что Marian может транслитерировать:

        VALTERM0TOKEN
        ->
        ВАЛТЕРМ0ТОКЕН

    Цифровые последовательности сохраняются значительно
    стабильнее.
    """

    PLACEHOLDER_BASE = 9182736400

    def protect(self, text: str):
        protected = text
        replacements = {}

        # Сначала длинные выражения, потом короткие.
        # Это пригодится, если позже появятся:
        #
        # "one hp"
        # "ghost skin"
        # и т.д.
        items = sorted(
            VALORANT_TERMS.items(),
            key=lambda item: len(item[0]),
            reverse=True,
        )

        counter = 0

        for english, russian in items:
            pattern = re.compile(
                rf"\b{re.escape(english)}\b",
                flags=re.IGNORECASE,
            )

            while True:
                match = pattern.search(protected)

                if match is None:
                    break

                placeholder_number = (
                    self.PLACEHOLDER_BASE + counter
                )

                placeholder = str(
                    placeholder_number
                )

                protected = (
                    protected[:match.start()]
                    + placeholder
                    + protected[match.end():]
                )

                replacements[placeholder] = russian

                counter += 1

        return protected, replacements

    def restore(
        self,
        text: str,
        replacements: dict,
    ) -> str:
        result = text

        for placeholder, replacement in replacements.items():
            # Обычный случай:
            #
            # 9182736400
            # ->
            # Сейдж
            result = result.replace(
                placeholder,
                replacement,
            )

            # На случай, если MT зачем-то вставил пробелы
            # между цифрами.
            spaced_pattern = r"\s*".join(
                re.escape(char)
                for char in placeholder
            )

            result = re.sub(
                spaced_pattern,
                replacement,
                result,
            )

        return result