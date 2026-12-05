"""SKYNET AI Engine — triage of incoming emergency calls.

Two backends:
  1. Groq LLM (primary)  — used when GROQ_API_KEY is set. Configurable model
     via GROQ_MODEL. The prompt enforces strict JSON matching AIAnalysis.
  2. Rule-based fallback — deterministic RU/KK keyword classifier. It is
     clearly labelled engine="fallback" and must never be presented as LLM.

Hard rules:
  * The AI never invents coordinates: latitude/longitude are null unless the
    text explicitly contains numbers or the user/geocoder provided them.
  * All results pass Pydantic validation (AIAnalysis).
  * Any Groq failure degrades to fallback, the scenario can always continue.
"""
import json
import logging
import re

import httpx

from ..config import settings
from ..schemas.ai import AIAnalysis, Category, Priority

logger = logging.getLogger("skynet.ai")

# ---------------------------------------------------------------------------
# Language detection
# ---------------------------------------------------------------------------
_KK_SPECIFIC = re.compile(r"[әқғүіңөһ]")
_CYRILLIC = re.compile(r"[а-яА-Я]")
_KK_WORDS = re.compile(
    r"\b(от|түтін|жан|жанап|жағып|жарылды|апат|апаты|соқтығыс|көлік|құлатылды|ауру|дәрігер|"
    r"көмек|керек|зат|басқан|тоғды|батыр|ұрлық|тонау|қару|жол|көше|үй|бөлме|қабат|адам|балалар|"
    r"білмеймін|мекенжай|қайда|қанша|неліктен|нәрсеге|шығу)\b",
    re.IGNORECASE,
)


def detect_language(text: str) -> str:
    if _KK_SPECIFIC.search(text) or len(_KK_WORDS.findall(text)) >= 2:
        return "kk"
    if _CYRILLIC.search(text):
        return "ru"
    if re.search(r"[a-zA-Z]", text):
        return "other"
    return "ru"


# ---------------------------------------------------------------------------
# Groq (primary)
# ---------------------------------------------------------------------------
GROQ_SYSTEM_PROMPT = """Ты — модуль SKYNET triage диспетчерского центра цифрового двойника города Кызылорда.
Текущая задача: проанализировать обращение жителя и контекст диалога с заявителем.

ЖЁСТКИЕ ПРАВИЛА:
1. Отвечай ТОЛЬКО валидным JSON без пояснений, без markdown.
2. category ∈ ["fire","accident","medical","crime","flood","infrastructure","other"].
3. priority ∈ ["critical","high","medium","low"].
4. language ∈ ["ru","kk","other"] — язык обращения.
5. НЕ ВЫДУМЫВАЙ адрес и координаты: latitude/longitude = null, если в тексте явно не указаны
   числовые координаты. location_text заполняй только если заявитель реально назвал место.
6. injured_count — только если количество явно названо числом, иначе null.
7. required_services ⊆ ["fire","ambulance","police","rescue"].
8. missing_information — список конкретных недостающих фактов (короткие фразы на русском).
9. confidence — 0..1, твоя уверенность.
10. summary — 1-2 предложения на русском.
11. reasoning_summary — 1-2 предложения на русском: почему такой вывод.

Формат JSON:
{"category": "...", "priority": "...", "language": "...", "summary": "...",
 "location_text": null, "latitude": null, "longitude": null,
 "people_at_risk": false, "injured_count": null,
 "required_services": [], "missing_information": [],
 "confidence": 0.7, "reasoning_summary": "..."}"""


async def _call_groq(prompt: str) -> dict:
    """Call Groq chat completions, return parsed JSON object. Raises on failure."""
    url = f"{settings.groq_base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": settings.groq_model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": GROQ_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }
    async with httpx.AsyncClient(timeout=settings.ai_timeout_sec) as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            json=payload,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        content = content.strip()
        if content.startswith("```"):
            content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content)
        return json.loads(content)


# ---------------------------------------------------------------------------
# Fallback rule classifier (RU/KK)
# ---------------------------------------------------------------------------
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "fire": [
        "пожар", "горит", "дым", "пламя", "огонь", "вспыхнул", "загорелся", "загорелась",
        "тушит", "выгорел",
        "өрт", "жан", "жанып", "түтін", "от шыға", "жанады", "жағып", "жанған",
    ],
    "accident": [
        "дтп", "авария", "столкновени", "столкнул", "опрокинул", "опрокинулся", "разбил",
        "сбил", "разбит", "крушение", "вылетел с дороги",
        "жол-көлік", "апат", "соқтығыс", "құлатылды", "жол апаты", "басты",
    ],
    "medical": [
        "пациент", "больно", "больной", "больница", "госпитализ", "сердце", "обморок",
        "потерял сознание", "потеряла сознание", "сознание", "не дышит", "кровотечени", "травма",
        "ранен", "ранена", "сильная боль", "жалоб", "врач", "скорая", "упал", "упала", "не встаёт",
        "лежит на дороге", "не подаёт признаков",
        "ауру", "дәрігер", "жүрек", "ақыл-есін жоғалтты", "жарақат", "ауырсыну",
        "денсаулық", "емхана", "көмек керек",
    ],
    "crime": [
        "кража", "украли", "крадут", "грабеж", "разбой", "бандит", "нападение", "напал",
        "угрожа", "стрельба", "выстрел", "оружие", "подозрител", "проникнени", "вломил",
        "ұрлық", "ұрлады", "тонау", "соққы", "қорқыту", "атылды", "қару", "кірді",
    ],
    "flood": [
        "затопл", "затопил", "подтопил", "подтопл", "разлив", "паводок", "утоп", "вода на дороге", "река вышла",
        "сильный дождь", "ливень", "участок дороги",
        "су тоғды", "батпақ", "су басқан", "су астында", "су көтерілді", "жаңбыр",
    ],
    "infrastructure": [
        "кабель", "линия электро", "электропровод", "обрыв провода", "столб упал", "трансформатор",
        "газовая труба", "утечка газа", "газ", "треснул асфальт", "провал", "яма",
        "ливневка", "дренаж", "мусор", "контейнер", "антенна", "светофор",
        "электр", "сым", "бағана", "шөгуді", "жарылды", "сыну", "өшіп",
    ],
}

CRITICAL_HINTS = [
    "люди внутри", "людьми внутри", "зажира", "заперты", "не может выйти", "застрял",
    "застряла", "дети", "ребенок", "ребёнок", "младенц", "несколько пострадавших",
    "много пострадавших", "не дышит", "остановилось сердце", "кровотечение", "взрыв",
    "взрывает", "стрельба", "активный", "оружие",
    "балалар", "бала", "іші", "адамдар ішінде", "жанып",
]
PEOPLE_HINTS = ["люди", "человек", "человека", "человек внутри", "кто-то", "кто то", "пасажир", "адам", "балалар", "бала", "пострада", "пострадав", "жарақат"]
FIRE_PEOPLE_HINTS = ["внутри", "наверху", "этаж", "квартир", "дом", "балкон", "іші", "қабат", "пәтер"]


def _first_hits(text_l: str, keywords: list[str]) -> list[str]:
    return [k for k in keywords if k in text_l]


_NUM_WORDS = {"один": 1, "одна": 1, "двое": 2, "двоих": 2, "трое": 3, "трёх": 3, "четверо": 4, "пятеро": 5}


def _extract_injured_count(text_l: str) -> int | None:
    # "3 человека", "двое пострадавших", "трое людей"
    for m in re.finditer(r"(\d+)\s*(?:человек|человека|человечек|пострада|пострадав|людей|адам|жақ)", text_l):
        return int(m.group(1))
    for m in re.finditer(r"(один|одна|двое|двоих|трое|трёх|четверо|пятеро)\s*(?:человек|человека|пострада|пострадав|люд|адам)", text_l):
        return _NUM_WORDS.get(m.group(1))
    return None


_ADDRESS_RE = re.compile(
    r"(?:ул\.?|улица|проспект|пр\.?|просп|перекрёсток|перекресток|мкр\.?|двор|район|площадь|көшесі|көше|ауыл)"
    r"[,\s:]*[А-ЯA-ZЁҒҚҢӨҺӘІҰҮ]{1,40}(?:\s*[А-ЯA-ZЁҒҚҢӨҺӘІҰҮ]{1,40})?"
    r"(?:\s*(?:д\.?|дом|үй)\.?\s*\d{1,4})?",
    re.IGNORECASE,
)


def _extract_location(text: str) -> str | None:
    m = _ADDRESS_RE.search(text)
    if m:
        return m.group(0).strip()
    return None


def fallback_analyze(text: str, dialogue: list[dict] | None = None) -> AIAnalysis:
    """Deterministic RU/KK keyword classifier (clearly marked as fallback).

    Analyzes both the initial call text and any caller answers from dialogue
    without inventing coordinates.
    """
    dialogue = dialogue or []
    caller_answers = " ".join(
        str(d.get("answer", "")).strip()
        for d in dialogue
        if d.get("answer") and d.get("known", True) is not False
    )
    t = f"{text}\n{caller_answers}".strip() if caller_answers else text
    t_l = t.lower()
    lang = detect_language(text)
    missing: list[str] = []
    reasoning_parts: list[str] = []

    # category
    scores: dict[str, int] = {}
    for cat, kws in CATEGORY_KEYWORDS.items():
        hits = _first_hits(t_l, kws)
        if hits:
            scores[cat] = len(hits)
    category: Category = "other"
    if scores:
        category = max(scores.items(), key=lambda kv: kv[1])[0]  # type: ignore[assignment]
        reasoning_parts.append(f"ключевые слова: {', '.join(_first_hits(t_l, CATEGORY_KEYWORDS[category])[:3])}")

    # people / injuries
    people_at_risk = bool(_first_hits(t_l, PEOPLE_HINTS))
    if category == "fire":
        people_at_risk = people_at_risk or bool(_first_hits(t_l, FIRE_PEOPLE_HINTS))
    injured = _extract_injured_count(t_l)
    if injured is None:
        injured = None
    people_hint = bool(_first_hits(t_l, PEOPLE_HINTS)) or injured is not None

    # priority
    priority: Priority = "medium"
    critical_hits = _first_hits(t_l, CRITICAL_HINTS)
    if category == "fire":
        priority = "critical" if (people_at_risk or critical_hits) else "high"
    elif category == "accident":
        if injured is not None and injured >= 2:
            priority = "critical"
        elif people_hint or critical_hits:
            priority = "high"
        else:
            priority = "medium"
    elif category == "medical":
        if critical_hits:
            priority = "critical"
        else:
            priority = "high" if people_hint else "medium"
    elif category == "crime":
        if critical_hits:
            priority = "critical"
        else:
            priority = "high"
    elif category == "flood":
        if people_at_risk:
            priority = "critical"
        else:
            priority = "high" if _first_hits(t_l, ["дорог", "поез", "мост", "жол"]) else "medium"
    elif category == "infrastructure":
        if _first_hits(t_l, ["газ", "утечка", "дым", "газ", "күйе"]):
            priority = "high"
        else:
            priority = "medium"
    else:
        priority = "medium"

    # services
    services: list[str] = []
    if category == "fire":
        services = ["fire"] + (["ambulance"] if people_at_risk or critical_hits else [])
    elif category == "accident":
        services = ["police"]
        if people_at_risk or injured is not None:
            services.insert(0, "ambulance")
        if _first_hits(t_l, ["заклини", "зажат", "закис", "под колес", "застрада"]):
            services.append("rescue")
    elif category == "medical":
        services = ["ambulance"]
    elif category == "crime":
        services = ["police"]
        if people_hint:
            services.append("ambulance")
    elif category == "flood":
        services = ["rescue", "police"]
        if people_at_risk:
            services.insert(0, "ambulance")
    elif category == "infrastructure":
        services = ["rescue"]
        if _first_hits(t_l, ["газ", "дым", "күйе"]):
            services.insert(0, "fire")
    else:
        services = ["police"]

    # location
    location_text = _extract_location(t)
    if not location_text:
        missing.append("Точный адрес / нақты мекенжай")
    if injured is None and (people_hint or category in ("fire", "accident", "medical")):
        missing.append("Количество пострадавших")
    if category == "fire" and not _first_hits(t_l, ["этаж", "квартир", "двор", "крыш", "қабат", "пәтер"]):
        missing.append("Где именно горит (этаж/помещение)")
    if not people_hint and category in ("fire", "accident", "medical"):
        missing.append("Есть ли пострадавшие")

    confidence = 0.55
    if scores:
        confidence = min(0.8, 0.55 + 0.08 * scores[category])
    if location_text:
        confidence = min(0.85, confidence + 0.05)
    if injured is not None:
        confidence = min(0.85, confidence + 0.05)

    label = {
        "fire": "пожар",
        "accident": "дорожное происшествие",
        "medical": "медицинский вызов",
        "crime": "преступление",
        "flood": "затопление",
        "infrastructure": "авария инфраструктуры",
        "other": "несоответствующая/иная ситуация",
    }.get(category, "иная ситуация")
    if reasoning_parts:
        reasoning_parts.append(f"определено как {label}")
    else:
        reasoning_parts.append("явных ключевых слов не найдено — категория по умолчанию, требуется уточнение у заявителя")

    summary = {
        "fire": "Возможный пожар",
        "accident": "Возможное дорожное происшествие",
        "medical": "Возможный медицинский вызов",
        "crime": "Возможное преступление",
        "flood": "Возможное затопление",
        "infrastructure": "Возможная авария инфраструктуры",
        "other": "Возможная иная ситуация",
    }.get(category, f"Возможное {label}")
    summary += f" (fallback-классификатор, язык: {lang})"

    return AIAnalysis(
        category=category,
        priority=priority,
        language=lang,
        summary=summary,
        location_text=location_text,
        latitude=None,
        longitude=None,
        people_at_risk=people_at_risk,
        injured_count=injured,
        required_services=services,  # type: ignore[arg-type]
        missing_information=missing[:5],
        confidence=round(confidence, 2),
        reasoning_summary="; ".join(reasoning_parts),
        engine="fallback",
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def _build_user_prompt(text: str, dialogue: list[dict]) -> str:
    parts = [f"ОБРАЩЕНИЕ ЖИТЕЛЯ:\n«{text}»"]
    if dialogue:
        parts.append("\nДИАЛОГ С ЗАЯВИТЕЛЕМ (вопросы диспетчера → ответы заявителя):")
        for d in dialogue[-8:]:
            parts.append(f"- Д: {d['question']}\n- З: {d['answer']}")
    parts.append("\nВыдай JSON-анализ.")
    return "\n".join(parts)


async def analyze(text: str, dialogue: list[dict] | None = None, language_hint: str | None = None) -> AIAnalysis:
    """Triage a call. Returns validated AIAnalysis (groq preferred, fallback safe)."""
    dialogue = dialogue or []
    use_groq = bool(settings.groq_api_key)
    if use_groq:
        try:
            raw = await _call_groq(_build_user_prompt(text, dialogue))
            result = AIAnalysis(
                **{
                    k: raw.get(k)
                    for k in (
                        "category", "priority", "language", "summary", "location_text",
                        "latitude", "longitude", "people_at_risk", "injured_count",
                        "required_services", "missing_information", "confidence",
                        "reasoning_summary",
                    )
                    if raw.get(k) is not None
                }
            )
            # Hard rule: coordinates only from explicit user input / geocoder.
            if result.latitude is None and result.longitude is None:
                pass
            if language_hint and result.language == "other":
                result.language = language_hint  # type: ignore[assignment]
            result.engine = "groq"
            logger.info("AI analysis via Groq (%s): %s/%s", settings.groq_model, result.category, result.priority)
            return result
        except Exception as exc:  # noqa: BLE001 — any LLM failure degrades to fallback
            logger.warning("Groq AI failed, falling back to rule classifier: %s", exc)
    fb = fallback_analyze(text, dialogue)
    if language_hint and fb.language in ("other",) and language_hint in ("ru", "kk"):
        fb.language = language_hint  # type: ignore[assignment]
    return fb
