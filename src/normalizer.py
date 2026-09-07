import re


class GamingNormalizer:
    def __init__(self):
        self.rules = [
            # HP / health
            (
                r"\b1[\s\-]*h[\s\-]*p\b",
                "one HP",
            ),
            (
                r"\bone[\s\-]*h[\s\-]*p\b",
                "one HP",
            ),
            (
                r"\b(?:he(?:'s| is)|she(?:'s| is)|they(?:'re| are)) one hp\b",
                lambda m: self._one_hp_subject(m.group(0)),
            ),
            (
                r"\bone hp\b",
                "almost no health left",
            ),
            (
                r"\bhe(?:'s| is) very low\b",
                "he has very little health left",
            ),
            (
                r"\bhe(?:'s| is) low\b",
                "he has very little health left",
            ),
            (
                r"\bshe(?:'s| is) low\b",
                "she has very little health left",
            ),

            # Push
            (
                r"\bthey(?:'re| are) pushing from\b",
                "they are attacking from",
            ),
            (
                r"\bthey(?:'re| are) pushing\b",
                "they are attacking",
            ),
            (
                r"\bpush him\b",
                "attack him",
            ),
            (
                r"\bpush them\b",
                "attack them",
            ),
            (
                r"\bpush ([abc])\b",
                r"attack \1",
            ),

            # Rush
            (
                r"\bthey(?:'re| are) rushing ([abc])\b",
                r"they are quickly attacking \1",
            ),
            (
                r"\brush ([abc])\b",
                r"quickly attack \1",
            ),

            # Rotate
            (
                r"\bthey(?:'re| are) rotating to ([abc])\b",
                r"they are moving to \1",
            ),
            (
                r"\brotate to ([abc])\b",
                r"move to \1",
            ),
            (
                r"\brotating to ([abc])\b",
                r"moving to \1",
            ),

            # Flank
            (
                r"\bthey(?:'re| are) flanking us\b",
                "they are attacking us from behind",
            ),
            (
                r"\bflanking us\b",
                "attacking us from behind",
            ),
            (
                r"\bflank them\b",
                "attack them from behind",
            ),

            # Holding
            (
                r"\bone is holding mid\b",
                "one player is controlling the middle area",
            ),
            (
                r"\bholding mid\b",
                "controlling the middle area",
            ),
            (
                r"\bholding ([abc])\b",
                r"controlling \1",
            ),

            # Peek
            (
                r"\bdon't peek\b",
                "do not expose yourself",
            ),
            (
                r"\bdo not peek\b",
                "do not expose yourself",
            ),

            # Swing
            (
                r"\bswing him\b",
                "quickly move out and attack him",
            ),
            (
                r"\bswing them\b",
                "quickly move out and attack them",
            ),

            # GG
            (
                r"\bgood tell\b",
                "GG",
            ),
            (
                r"\bgood game\b",
                "GG",   
            ),
            (
                r"\bgood gee\b",
                "GG",
            ),
        ]

    def _one_hp_subject(self, text: str) -> str:
        text_lower = text.lower()

        if text_lower.startswith(("he's", "he is")):
            return "he has almost no health left"

        if text_lower.startswith(("she's", "she is")):
            return "she has almost no health left"

        return "they have almost no health left"

    def normalize(self, text: str) -> str:
        result = text

        for pattern, replacement in self.rules:
            result = re.sub(
                pattern,
                replacement,
                result,
                flags=re.IGNORECASE,
            )

        return result