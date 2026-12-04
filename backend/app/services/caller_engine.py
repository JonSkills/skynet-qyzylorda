"""Caller Interaction Engine.

Each call has a synthetic caller with a dialogue_state (JSON):
{
  "facts": { address, injured_count, people_at_risk, danger, landmarks, ... },
  "answers": { topic: {"ru": "...", "kk": "..."} },   # scripted answers
  "rest": {"ru": "...", "kk": "..."}                 # generic 'I don't know'
}

Rules:
  * Answers depend on the scenario (scripted). Free-form calls know almost
    nothing: the caller restates the call text or says "I don't know".
  * The caller NEVER invents facts. Unknown -> explicit "не знаю / білмеймін".
  * Question topic is detected by RU/KK keywords.
"""
import json
import logging
import random

from ..models import Caller

logger = logging.getLogger("skynet.caller")

# topic -> (ru keywords, kk keywords)
TOPICS: dict[str, tuple[list[str], list[str]]] = {
    "where": (
        ["где", "адрес", "место", "координат", "ориентир", "на каком", "какой дом", "улица"],
        ["қайда", "мекенжай", "қай көше", "қай үй", "адам", "бағдар"],
    ),
    "victims": (
        ["пострада", "жив", "люд", "человек", "кто пострадал", "есть ли", "помощь нужен"],
        ["пострада", "адам", "жаракатт", "қанша адам", "ауырсыну", "көмек керек"],
    ),
    "count": (
        ["сколько человек", "сколько пострадав", "сколько людей", "сколько"],
        ["қанша адам", "қанша"],
    ),
    "danger": (
        ["опасн", "угро", "дым", "газ", "искр", "разрушен", "завал", "может произойти"],
        ["қауіп", "қатер", "түтін", "газ", "жарылыс", "құлайды"],
    ),
    "leave": (
        ["покинуть", "выйти", "эвакуир", "спуститься", "безопасно ли", "открыть дверь"],
        ["шығу", "түсу", "қауіпсіз", "есік ашу", "эвакуация"],
    ),
    "what": (
        ["что произошло", "расскажите", "что случилось", "опишите", "подробнее"],
        ["немі", "болды", "сипатта", "толығырақ"],
    ),
    "landmarks": (
        ["ориентир", "рядом", "вблизи", "здание рядом", "виден"],
        ["жақын", "көрші", "ішінде", "көрінетін"],
    ),
    "contact": (
        ["как вас зовут", "имя", "фамилия", "контакт"],
        ["атыңыз", "тегіңіз", "аты-тегіңіз"],
    ),
}

GENERIC_KNOWN_REST = {
    "ru": "Я уже описала ситуацию. Я очень волнуюсь, что будет дальше?",
    "kk": "Мен жағдайды сипаттап бердім. Көп қорқып тұрмын, әлі не болады?",
}
GENERIC_UNKNOWN = {
    "ru": "Я не знаю. Я в шоке и не могу сформулировать. Можете ли вы что-то подсказать?",
    "kk": "Білмеймін. Қорқып тұрмын, сөзбен айта алмаймын. Маған кеңес бере аласыз ба?",
}
NAME_DEFAULT = {
    "ru": "Не хочу называть имя, я боюсь. Номер видите, да?",
    "kk": "Атымды айтқым келмейді, қорқамын. Нөміріңізді көрдіңіз бе?",
}


def make_dialogue_state(facts: dict | None, answers: dict | None, language: str = "ru") -> str:
    return json.dumps({"facts": facts or {}, "answers": answers or {}, "language": language}, ensure_ascii=False)


def load_state(caller: Caller) -> dict:
    try:
        return json.loads(caller.dialogue_state or "{}")
    except json.JSONDecodeError:
        return {"facts": {}, "answers": {}, "language": caller.language}


def save_state(caller: Caller, state: dict) -> None:
    caller.dialogue_state = json.dumps(state, ensure_ascii=False)


def detect_topic(question: str) -> str:
    q = question.lower()
    best, best_hits = "other", 0
    for topic, (ru, kk) in TOPICS.items():
        hits = sum(1 for k in ru + kk if k in q)
        if hits > best_hits:
            best, best_hits = topic, hits
    return best


def answer_question(caller: Caller, question: str, call_text: str) -> dict:
    """Produce the caller's reply for a dispatcher question. Never invents facts."""
    state = load_state(caller)
    lang = state.get("language") or caller.language or "ru"
    facts = state.get("facts", {})
    answers = state.get("answers", {})
    dialogue = state.setdefault("dialogue", [])
    exchange = int(facts.get("_exchange", 0)) + 1
    topic = detect_topic(question)

    scripted = answers.get(topic)
    if isinstance(scripted, dict):
        text = scripted.get(lang) or scripted.get("ru")
    elif isinstance(scripted, str):
        text = scripted
    else:
        text = None

    if topic == "what":
        # restate the original call (no new facts)
        base = call_text.strip().rstrip("«»")
        text = (
            f"Повторяю: {base[:160]}".replace("Повторяю", "Тағы айтамын: ")
            if lang == "kk"
            else f"Повторяю: {base[:160]}"
        )
    elif topic == "contact" and not text:
        text = NAME_DEFAULT[lang]
    elif text is None:
        text = (GENERIC_KNOWN_REST if exchange <= 1 else GENERIC_UNKNOWN)[lang]
        known = False
    else:
        known = True

    # urgency grows with each exchange (scripted, not random critical events)
    if exchange >= 3:
        suffix = " Поторопитесь, пожалуйста!" if lang == "ru" else " Өтінемін, тезірек!"
        text = text + suffix

    facts["_exchange"] = exchange
    dialogue.append({"question": question, "answer": text, "topic": topic, "known": known})
    state["dialogue"] = dialogue[-12:]
    save_state(caller, state)

    return {
        "answer": text,
        "topic": topic,
        "known": known,
        "exchange_count": exchange,
        "caller_name": caller.display_name,
        "caller_language": lang,
    }


def patch_facts(caller: Caller, patch: dict) -> None:
    """Dynamic event: scenario updates caller's known facts (e.g. more victims)."""
    state = load_state(caller)
    state.setdefault("facts", {}).update(patch)
    save_state(caller, state)


def random_caller_name(language: str = "ru") -> str:
    ru = ["Гульнара А.", "Данияр Б.", "Салтанат К.", "Ерлан М.", "Айгерим С.", "Нурлан Т."]
    kk = ["Әсел Т.", "Нұржан Б.", "Айдай С.", "Ерлан М.", "Дәурен Қ."]
    pool = kk if language == "kk" else ru
    return random.choice(pool)
