import re


PROTECTED_TERMS = {
    "sage": "Сейдж",
    "jett": "Джетт",
    "omen": "Омен",
    "sova": "Сова",
    "reyna": "Рейна",
    "raze": "Рейз",
    "viper": "Вайпер",
    "cypher": "Сайфер",
    "killjoy": "Киллджой",
    "chamber": "Чембер",
    "neon": "Неон",
    "fade": "Фейд",
    "gekko": "Гекко",
    "clove": "Клов",

    "vandal": "Вандал",
    "phantom": "Фантом",
    "operator": "Оператор",
    "sheriff": "Шериф",

    "mid": "мид",
    "spike": "спайк",
    "site": "сайт",
}


class GameTerms:
    def replace_direct(
        self,
        text: str,
    ) -> str:
        result = text

        for en, ru in (
            PROTECTED_TERMS.items()
        ):
            result = re.sub(
                rf"\b{re.escape(en)}\b",
                ru,
                result,
                flags=re.IGNORECASE,
            )

        return result