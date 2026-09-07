VALORANT_AGENTS = {
    # Agents
    "sage": "Сейдж",
    "astra": "Астра",
    "jett": "Джетт",
    "jet": "Джетт",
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
    "brimstone": "Бримстоун",
    "brim": "Брим",
    "phoenix": "Феникс",
    "breach": "Брич",
    "deadlock": "Дедлок",
    "fade": "фэйд",
    "gekko": "Гекко",
    "harbor": "Харбор",
    "iso": "исо",
    "kayo": "кайо",
    "miks": "Микс",
    "skye": "скайф",
    "tejo": "техо",
    "veto": "Вето",
    "vyse": "Вайс",
    "waylay": "Вэйлей",
    "yoru": "Йору",

}

VALORANT_TERMS = {
    **VALORANT_AGENTS,
    # Weapons
    "vandal": "Вандал",
    "phantom": "Фантом",
    "ghost": "Ghost",
    "sheriff": "Шериф",
    "operator": "Оператор",

    # Game vocabulary
    "spike": "спайк",
    "mid": "мид",
    "site": "сайт",
    "heaven": "хевен",
    "hell": "хелл",
}

# Exact post-STT callouts. Never used as a Whisper hotword prompt.
SHORT_CALLOUTS = {
    "gg", "a", "b", "yes", "no", "okay", "ok", "sure", "nice", "mid",
    "one", "one hp", "1 hp", "1 h p", "1 h b", "rotate", "behind", "site",
    "heaven", "yep", "nice try",
}


SHORT_TRANSLATIONS = {
    "gg": "ГГ.", "yes": "Да.", "no": "Нет.", "nice try": "Найс трай.",
    "1 hp": "1 HP.", "one hp": "1 HP.", "rotate": "Ротейт.",
    "behind": "Сзади.", "mid": "Мид.", "site": "Сайт.", "heaven": "Хевен.",
    "a": "A.", "b": "B.",
}
