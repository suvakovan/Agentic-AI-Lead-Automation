"""Conservative, literal evidence used by both offline rules and live validation."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.schema import Facts, empty
from app.schemas.intake import Provided

SERVICES = {
    "chatbot": r"\b(?:chat[ -]?bot|support bot|bot for customer queries)\b|சாட்பாட்|चैटबॉट",
    "website": r"\b(?:web ?site|wesbite|online store|site|e-?commerce)\b|இணையதளம்|வலைத்தளம்|वेबसाइट",
    "automation": r"\b(?:automation|automate|sync)\b|தானியக்கம்|ऑटोमेशन",
    "app": r"\b(?:app|application)\b|செயலி|ऐप",
    "analytics": r"\b(?:analytics|dashboard)\b",
    "cloud": r"\bcloud\b",
    "other": r"\b(?:logo|graphic design|seo|photography|appliance repair|(?:repair|fix) (?:my |our |a )?(?:broken )?(?:washing machine|refrigerator|dishwasher))\b",
}
NUMBER = re.compile(
    r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*"
    r"(lakhs?|lacs?|thousand|k|l|லட்சம்|लाख|हजार|ஆயிரம்)?(?!\w)", re.I
)
BUDGET = re.compile(
    r"\b(?:budget|buget|spend|funding|allocated|afford|pay)\b|பட்ஜெட்|बजट|₹|\binr\b|\brs\.?", re.I
)
EXCLUDE = re.compile(
    r"\b(?:revenue|turnover|sales|users?|customers?|employees?|followers|visitors|"
    r"(?:last|previous) (?:year|quarter|month)|previously (?:spent|paid)|quoted?|"
    r"(?:last|previous|prior|other|another)\s+vendor|"
    r"vendor\s+(?:quoted?|quotes?|pric\w*|estimat\w*|bid|proposal\w*|cost\w*|charg\w*)|"
    r"rejected?|declined|not approved|not|never|no budget)\b|"
    r"(?:ठेकेदार|विक्रेता).{0,80}(?:मांगे|माँगे|बताए)|पिछल[ेी].{0,30}(?:भाव|खर्च|कीमत)", re.I
)
FOREIGN = re.compile(r"[$€£¥]|\b(?:usd|eur|gbp|aed|cad|aud|dollars?|euros?|pounds?)\b", re.I)
INDIAN_LOCALE = re.compile(
    r"[\u0900-\u097F\u0B80-\u0BFF]|"
    r"\b(?:enaku|enga|kulla|venum|mudikanum|pannanum|kadaikku|palli|"
    r"mujhe|chahiye|humein|mera|mere|dinon|hafta|hafte|rupay|paisa|paise|"
    r"pune|mumbai|delhi|bengaluru|bangalore|chennai|hyderabad|kolkata|"
    r"ahmedabad|kochi|jaipur|surat|indore|noida|gurugram|gurgaon|coimbatore)\b",
    re.I,
)
WORDS = "zero one two three four five six seven eight nine ten".split()
DURATION_WORDS = {word: i for i, word in enumerate(WORDS)}
DURATION_WORDS.update({
    "a": 1, "an": 1, "oru": 1, "ஒரு": 1, "ek": 1, "एक": 1,
    "do": 2, "दो": 2, "இரண்டு": 2, "rendu": 2, "teen": 3, "तीन": 3,
    "மூன்று": 3, "ஏழு": 7, "सात": 7, "दस": 10, "das": 10,
    "பத்து": 10, "pathu": 10, "patthu": 10,
})
DURATION = re.compile(
    r"(?<!\w)(?:(\d{1,5}|" + "|".join(DURATION_WORDS) + r")\s*[- ]?"
    r"(days?|weeks?|months?|நாட்கள்|நாளில்|நாட்களில்|வாரங்கள்|மாதம்|din|dinon|naal|vaaram|"
    r"haft[ae]|दिन|हफ्ते|सप्ताह|महीने)|today|tomorrow|நாளை)(?!\w)", re.I
)
AUTHORITY = re.compile(
    r"\b(?:i(?:['’]m| am)?|as)\s+(?:(?:the|a|our)\s+)?"
    r"(co-?founder|founder|(?:business|company|shop|store)\s+owner|owner|ceo|decision[ -]maker|approve|own|recommend|researching for)\b"
    r"|मैं (?:मालिक|संस्थापक)|நான் (?:உரிமையாளர்|நிறுவனர்)", re.I
)


@dataclass
class Signals:
    facts: Facts = field(default_factory=empty)
    quotes: dict[str, str] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    description: str | None = None
    confirmed_inr: bool = False
    upper: int | None = None
    title: str | None = None


def money(text: str, provided: Provided, signals: Signals) -> None:
    amounts: list[tuple[int, str]] = []
    confirmed = set()
    if provided.budget_inr is not None:
        amounts.append((provided.budget_inr, str(provided.budget_inr)))
        confirmed.add(provided.budget_inr)
    indian_context = bool(INDIAN_LOCALE.search(text))
    for part in re.split(r"[;!?\n।]|(?<!\d)\.|[.,](?!\d)|\b(?:but|or\s+maybe)\b", text, flags=re.I):
        if FOREIGN.search(part):
            signals.issues.append("foreign_currency")
            continue
        if EXCLUDE.search(part):
            continue
        for match in NUMBER.finditer(part):
            before, after = part[:match.start()], part[match.end():]
            if re.match(r"\s*(?:days?|weeks?|months?|din\b|दिन|நா|%)", after, re.I):
                continue
            unit = (match[2] or "").lower()
            if not (BUDGET.search(before[-32:]) or BUDGET.match(after.strip())
                    or (unit and part.strip() == match[0].strip())
                    or re.match(r"\s*(?:INR|rupees|ரூபாய்|रुपये)", after, re.I)):
                continue
            minus = re.search(r"[-−]\s*(?:₹|INR|Rs\.?)?\s*$", before, re.I)
            range_end = minus and re.search(
                r"\d\s*(?:lakhs?|k|l)?\s*$", before[:minus.start()], re.I
            )
            if len(match[1]) > 20 or (minus and not range_end):
                signals.issues.append("invalid_amount")
                continue
            if "," in match[1] and not re.fullmatch(
                r"\d{1,3}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+", match[1]
            ):
                signals.issues.append("invalid_amount")
                continue
            factor = 1 if not unit else (
                1000 if unit in ("k", "thousand", "हजार", "ஆயிரம்") else 100000
            )
            value = Decimal(match[1].replace(",", "")) * factor
            if value != int(value) or value > 1_000_000_000:
                signals.issues.append("invalid_amount")
                continue
            amounts.append((int(value), match[0].strip()))
            if (
                re.search(r"₹|\b(?:INR|rs\.?|rupees?)\b|ரூபாய்|रुपये", part, re.I)
                or unit in ("lakh", "lakhs", "lac", "lacs", "l", "லட்சம்", "लाख")
                or (indian_context and unit in ("k", "thousand", "हजार", "ஆயிரம்"))
            ):
                confirmed.add(int(value))
    distinct = dict(amounts)
    if not distinct or "invalid_amount" in signals.issues:
        return
    if re.search(r"\b(?:no budget|budget (?:is )?(?:unknown|unconfirmed))\b", text, re.I):
        signals.issues.append("contradictory_budget")
        return
    low, high = min(distinct), max(distinct)
    if low != high:
        span = re.search(
            re.escape(distinct[low]) + r"\s*(?:-|–|to)\s*(?:₹|INR)?\s*"
            + re.escape(distinct[high]), text, re.I,
        )
        if not span or len(distinct) != 2 or provided.budget_inr is not None:
            signals.issues.append("contradictory_budget")
            return
        signals.upper = high
        signals.quotes["budget"] = span[0]
    else:
        signals.quotes["budget"] = distinct[low]
    signals.facts.budget_inr = low
    signals.confirmed_inr = low in confirmed
    if not signals.confirmed_inr:
        signals.issues.append("unconfirmed_currency")


def timeline(text: str, provided: Provided, signals: Signals) -> None:
    values = {}
    if provided.timeline_days is not None:
        values[provided.timeline_days] = str(provided.timeline_days)
    for match in DURATION.finditer(text):
        if re.search(r"[-−]\s*$", text[:match.start()]):
            signals.issues.append("invalid_timeline")
            continue
        if re.match(r"\s+ago\b", text[match.end():], re.I):
            continue
        if re.search(r"\b(?:deposit|payment|pay|browsing|looking around)\s+(?:is\s+)?(?:due\s+)?$",
                     text[:match.start()], re.I):
            continue
        if re.search(r"\b(?:not|never|ago|rejected|instead of)\s*(?:in|within)?\s*$",
                     text[:match.start()], re.I):
            continue
        unit = (match[2] or "").lower()
        word = (match[1] or "").lower()
        if not unit:
            days = int(match[0].lower() != "today")
        else:
            number = int(word) if word.isdecimal() else DURATION_WORDS[word]
            factor = 7 if unit.startswith(("week", "haft", "vaaram", "வார", "हफ्त", "सप्ताह")) else (
                30 if unit.startswith(("month", "மாத", "मही")) else 1
            )
            days = number * factor
        if days > 3650:
            signals.issues.append("invalid_timeline")
        else:
            values[days] = match[0]
    if len(values) == 1:
        signals.facts.timeline_days, signals.quotes["timeline"] = values.popitem()
    elif values:
        signals.issues.append("contradictory_timeline")
    elif re.search(r"\b(?:soon|asap|sometime|urgent)\b", text, re.I):
        signals.issues.append("vague_timeline")


def inspect(text: str, provided: Provided) -> Signals:
    signals = Signals()
    facts = signals.facts
    request = "\n".join(filter(None, (provided.service, text)))
    mentions = sorted((m.start(), m.end(), service) for service, pattern in SERVICES.items()
                      for m in re.finditer(pattern, request, re.I))
    for start, end, service in mentions:
        if re.search(r"\b(?:not|no|don't need|do not need)\s+(?:an? )?$", request[:start], re.I):
            continue
        if facts.need and service != facts.need:
            if (
                service == "website"
                and facts.need in ("chatbot", "analytics", "automation", "cloud")
                and re.search(
                    r"(?:\bfor|\bon|\binto|\binside)\s+(?:(?:our|my|the|a|an)\s+)?"
                    r"(?:(?:e-?commerce|company|new|existing|business|store|clinic)\s+)?$",
                    request[:start],
                    re.I,
                )
            ):
                continue
            signals.issues.append("multiple_services")
            break
        if facts.need is None:
            facts.need = service
            signals.quotes["service"] = request[start:end]
            # Retain the customer's clause, including purpose and other services.
            before = re.split(r"[.!?;।\n]", request[:start])[-1]
            after = re.split(r"[.!?;।\n]", request[end:])[0]
            signals.description = (before + request[start:end] + after).strip()
    if re.search(
        r"\b(internship|homework|job|followers|student|reseller brochure)\b|"
        r"\bi sell\b.{0,45}\b(?:subscriptions|services)\b|"
        r"\bbuy\s+(?:cheap\s+)?(?:seo\s+)?(?:backlinks|followers|likes|views|subscribers|traffic)\b|"
        r"\b(?:guaranteed\s+)?#1\s+google\s+ranking\b|"
        r"\bpromoting\s+(?:our|my|the)\b.{0,50}\b(?:agency|partnership|services|offer)\b|"
        r"\b(?:check|see|view)\s+(?:out\s+)?our\s+brochure\b",
        text, re.I,
    ):
        facts.intent = "nonbuyer"
    elif re.search(
        r"browsing|looking around|no plans to buy|not interested|no need|"
        r"(?:do not|don't|never) (?:need|want)|"
        r"\bfree\s+(?:[\w-]+\s+)?templates?\b|\btemplates?\s+to\s+download\b|\bfor\s+inspiration\b",
        text, re.I,
    ):
        facts.intent = "browsing"
    elif provided.service or (facts.need and re.search(
        r"\b(need|build|create|looking for|want|please|chahiye|venum|interested|"
        r"quote|budget|buget|require|develop|launch|seeking|considering|repair)\b|"
        r"\bdo\s+you\s+(?:offer|provide|do|make|build|support|handle)\b|வேண்டும்|தேவை|चाहिए",
        text, re.I,
    )):
        facts.intent = "project"
    if match := re.search(r"\b(?:i (?:can |will )?(?:sign off on|approve)|and approve the purchase|"
                          r"i(?: am|'m|’m) recommending)\b", text, re.I):
        signals.quotes["authority"] = match[0]
        facts.role = "influencer" if "recommending" in match[0].lower() else "decision_maker"
    elif match := AUTHORITY.search(text):
        title = match[1] or match[0]
        facts.role = ("influencer" if title.lower() in ("recommend", "researching for")
                      else "decision_maker")
        signals.title = title
        signals.quotes["authority"] = match[0]
    facts.company, facts.location = provided.company, provided.location
    for name, pattern in (
        ("company", r"(?i:company(?: name)?(?: is|:)|co-?founder of|founder of|owner of|ceo of|cto of|director of|i own|i run|this project for|suppliers at|^at|we are)\s+"),
        ("location", r"(?i:based in|located in|location(?: is|:)|from|in)\s+"),
    ):
        match = re.search(r"(?<!\w)" + pattern + r"([A-Z][\w-]*(?: [A-Z][\w-]*){0,3})", text)
        if match and len(match[1]) <= 100 and match[1] not in ("INR", "USD", "I"):
            if name == "location" and DURATION.match(text, match.start(1)):
                continue
            if not getattr(facts, name):
                setattr(facts, name, match[1])
    money(text, provided, signals)
    if facts.intent not in ("nonbuyer", "browsing") or provided.timeline or provided.timeline_days is not None:
        timeline(text + "\n" + (provided.timeline or ""), provided, signals)
    signals.issues = list(dict.fromkeys(signals.issues))
    return signals


def verify(facts: Facts, signals: Signals, text: str, provided: Provided) -> Facts:
    """Do not accept a model's own quotation as proof of a fact."""
    if facts.risk != "normal":
        # A live model may request a safety hold. Permanent withdrawal requires a
        # customer signal. The deterministic screener handles it before inference.
        if facts.risk == "opt_out":
            raise ValueError("unsupported_opt_out")
        return empty(facts.risk)
    values = facts.model_dump()
    for name in ("budget_inr", "timeline_days", "role", "need", "company", "location"):
        expected, value = getattr(signals.facts, name), values[name]
        if value is not None and value != expected:
            raise ValueError("unsupported_fact")
        if (getattr(provided, name, None) is not None or (name == "need" and provided.service)
                or (name == "timeline_days" and provided.timeline)):
            values[name] = expected
    if facts.intent != "unclear" and facts.intent != signals.facts.intent:
        raise ValueError("unsupported_intent")
    if facts.intent == "project" and not values["need"]:
        raise ValueError("missing_service")
    return Facts.model_validate(values)
