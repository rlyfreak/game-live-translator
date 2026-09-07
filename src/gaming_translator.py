import re

from normalizer import GamingNormalizer
from term_protector import ValorantTermProtector
from valorant_profile import VALORANT_AGENTS, SHORT_TRANSLATIONS


class GamingTranslator:
    def __init__(self, fallback_translator):
        self.fallback = fallback_translator
        self.normalizer = GamingNormalizer()
        self.term_protector = ValorantTermProtector()

        self.agent_names = VALORANT_AGENTS
        self.agent_pattern = "(" + "|".join(
            re.escape(name) for name in sorted(VALORANT_AGENTS, key=len, reverse=True)
        ) + ")"

        # Позиции вместо рандомных букв
        POSITIONS = {
            "mid": "мид",
            "top": "верх",
            "heaven": "хэвэн",
            "bottom": "низ",
            "left": "слева",
            "right": "справа",
            "back": "сзади",
            "flank": "сзади",
            "A:": "А",
            "B:": "Б",
            "c": "С",
        }
        # Частые игровые конструкции, которые лучше
        # переводить напрямую, без Marian.
        self.rules = [
            # PUSH
            (
                r"^they(?:'re| are) pushing from ([abc]+)[.!]?$",
                r"Пушат с \1.",
            ),
            (
                r"^they(?:'re| are) pushing ([abc ]+)[.!]?$",
                r"Пушат \1.",
            ),

            # HP
            (
                r"^he(?:'s| is) one hp[.!]?$",
                "У него 1 HP.",
            ),
            (
                r"^she(?:'s| is) one hp[.!]?$",
                "У неё 1 HP.",
            ),
            (
                r"^one hp[.!]?$",
                "1 HP.",
            ),

            # NICE TRY + HP
            (
                r"^nice try[,. ]+(?:1|one)\s*[.\-]?\s*h\s*[.\-]?\s*p[.!]?$",
                "Найс трай. 1 HP.",
            ),

            # RUSH
            (
                r"^they(?:'re| are) rushing ([abc ]+)[.!]?$",
                r"Рашат \1.",
            ),

            # ROTATE
            (
                r"^rotate to ([abc ]+)[.!]?$",
                r"Ротейт на \1.",
            ),
            (
                r"^they(?:'re| are) rotating to ([abc ]+)[.!]?$",
                r"Ротейтят на \1.",
            ),

            # MID / HOLD
            (
                r"^one is holding mid[.!]?$",
                "Один держит мид.",
            ),

            # FLANK
            (
                r"^they(?:'re| are) flanking us[.!]?$",
                "Нас обходят сзади.",
            ),
            (
                r"^flank[.!]?$",
                "Фланг.",
            ),
            (
                r"^behind[.!]?$",
                "Сзади.",
            ),

            # POSITION
            (
                r"^he(?:'s| is) behind the box[.!]?$",
                "Он за ящиком.",
            ),

            # WEAPONS
            (
                r"^i need (?:a )?vandal[.!]?$",
                "Мне нужен Вандал.",
            ),
            (
                r"^i need (?:a )?phantom[.!]?$",
                "Мне нужен Фантом.",
            ),
            (
                r"^do you want (?:a )?ghost skin[?!.]?$",
                "Хочешь скин на Ghost?",
            ),

            # SPIKE
            (
                r"^spike(?:'s| is) on ([ab])[.!]?$",
                r"Спайк на \1.",
            ),

            # COMMON CALLOUTS
            (
                r"^nice try[.!]?$",
                "Найс трай.",
            ),
            (
                r"^good job[.!]?$",
                "Хорош.",
            ),
            (
                r"^watch out[.!]?$",
                "Осторожно.",
            ),
        ]

    def _get_agent_name(self, raw_name: str) -> str:
        """
        Возвращает русское отображение имени агента.
        """

        key = raw_name.lower()

        return self.agent_names.get(
            key,
            raw_name,
        )

    def _direct_translate(self, text: str):
        """
        Проверяет частые игровые конструкции.
        Возвращает русский перевод или None.
        """

        text = text.strip()
        callout = SHORT_TRANSLATIONS.get(text.lower().strip(" .!?,"))
        if callout is not None:
            return callout

        # -----------------------------------------------------
        # Agent is mid
        #
        # Sage is mid.
        # -> Сейдж на миду.
        # -----------------------------------------------------

        match = re.match(
            rf"^{self.agent_pattern} is mid[.!]?$",
            text,
            flags=re.IGNORECASE,
        )

        if match:
            agent = self._get_agent_name(
                match.group(1)
            )

            return f"{agent} на миду."

        # -----------------------------------------------------
        # Agent behind you
        #
        # Omen behind you.
        # -> Омен сзади.
        # -----------------------------------------------------

        match = re.match(
            rf"^{self.agent_pattern} behind you[.!]?$",
            text,
            flags=re.IGNORECASE,
        )

        if match:
            agent = self._get_agent_name(
                match.group(1)
            )

            return f"{agent} сзади."

        # -----------------------------------------------------
        # Agent behind
        #
        # Neon behind.
        # -> Неон сзади.
        # -----------------------------------------------------

        match = re.match(
            rf"^{self.agent_pattern} behind[.!]?$",
            text,
            flags=re.IGNORECASE,
        )

        if match:
            agent = self._get_agent_name(
                match.group(1)
            )

            return f"{agent} сзади."

        # -----------------------------------------------------
        # Agent + damage
        #
        # Jet 70
        # Sage 80
        # Omen 120
        # -----------------------------------------------------

        match = re.match(
            rf"^{self.agent_pattern}\s+(\d{{1,3}})[.!]?$",
            text,
            flags=re.IGNORECASE,
        )

        if match:
            agent = self._get_agent_name(
                match.group(1)
            )

            damage = match.group(2)

            return f"{agent} {damage}."

        # -----------------------------------------------------
        # Static direct rules
        # -----------------------------------------------------

        for pattern, replacement in self.rules:
            match = re.match(
                pattern,
                text,
                flags=re.IGNORECASE,
            )

            if match:
                return match.expand(
                    replacement
                )

        return None

    def translate_sentence(self, text: str) -> str:
        """
        Перевод одного предложения.

        Pipeline:
        1. Direct gaming rules
        2. Valorant term protection
        3. Gaming normalization
        4. Marian EN -> RU
        5. Restore protected terms
        """

        text = text.strip()

        if not text:
            return ""

        # -----------------------------------------------------
        # 1. Прямой игровой перевод
        # -----------------------------------------------------

        direct = self._direct_translate(
            text
        )

        if direct is not None:
            return direct

        # -----------------------------------------------------
        # 2. Защищаем игровые термины
        # -----------------------------------------------------

        protected_text, replacements = (
            self.term_protector.protect(
                text
            )
        )

        # -----------------------------------------------------
        # 3. Gaming normalization
        # -----------------------------------------------------

        normalized = self.normalizer.normalize(
            protected_text
        )

        # -----------------------------------------------------
        # 4. Marian EN -> RU
        # -----------------------------------------------------

        translated = self.fallback.translate(
            normalized
        )

        # -----------------------------------------------------
        # 5. Возвращаем игровые термины
        # -----------------------------------------------------

        translated = self.term_protector.restore(
            translated,
            replacements,
        )

        return translated

    def _pre_split_normalize(self, text: str) -> str:
        """
        Нормализация до разбиения текста на предложения.

        Это важно для вариантов вроде:

        1. H-P

        Иначе точка после "1." заставит sentence splitter
        разделить HP-callout на два предложения.
        """

        # 1. H-P
        # 1. H P
        # 1. H.P
        text = re.sub(
            r"\b1\s*\.\s*h\s*[-.\s]*p\b",
            "one HP",
            text,
            flags=re.IGNORECASE,
        )

        # 1HP
        # 1 HP
        # 1-H-P
        # 1 H-P
        text = re.sub(
            r"\b1\s*[-\s]*h\s*[-.\s]*p\b",
            "one HP",
            text,
            flags=re.IGNORECASE,
        )

        # one HP
        # one H-P
        # one H P
        text = re.sub(
            r"\bone\s*[-.\s]*h\s*[-.\s]*p\b",
            "one HP",
            text,
            flags=re.IGNORECASE,
        )

        return text

    def translate(self, text: str) -> str:
        """
        Перевод целого блока текста.

        Сначала исправляет конструкции вроде "1. H-P",
        затем разбивает длинную реплику на предложения.
        """

        text = text.strip()

        if not text:
            return ""

        # Важно выполнять ДО sentence split.
        text = self._pre_split_normalize(
            text
        )

        sentences = re.split(
            r"(?<=[.!?])\s+",
            text,
        )

        translated_parts = []

        for sentence in sentences:
            sentence = sentence.strip()

            if not sentence:
                continue

            translated = self.translate_sentence(
                sentence
            )

            if translated:
                translated_parts.append(
                    translated
                )

        return " ".join(
            translated_parts
        )