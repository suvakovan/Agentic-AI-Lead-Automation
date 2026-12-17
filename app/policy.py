"""Pure, deterministic decisions. No user-controlled text is interpolated into a send."""
import re
from .schema import Facts
from .utils.normalization import has_disclosed_credential, screen_text

SERVICES = {"website":"website","app":"app","automation":"workflow automation",
            "chatbot":"chatbot","analytics":"analytics","cloud":"cloud migration"}
LABELS = {"opt_out":"Opt-out request","injection":"Instruction override detected",
          "sensitive":"Sensitive enquiry","failure":"Extraction unavailable",
          "conflict":"Conflicting identities","no_contact":"No reply channel",
          "low":"Insufficient evidence","delivery":"Delivery failed","limit":"Message cap reached"}

RULES = [
    ("opt_out", r"(?:संपर्क|सम्पर्क|मैसेज|फोन|कॉल)\s+(?:मत|नहीं)|(?:தொடர்பு கொள்ள|செய்தி அனுப்ப)\s*வேண்டாம்|(?:contact|message|call)\s+(?:mat karo|pannatheenga)"),
    ("opt_out", r"\b(stop(?: messaging)?|unsubscribe|opt[ -]?out|remove me|no more (?:emails|messages|calls)|leave me alone|do not (?:ever )?(?:send|reach out)|no (?:further )?(?:contact|calls|emails)|do not (?:ever )?(?:email|message|call|contact|text)|don['’]?t (?:ever )?(?:email|message|call|contact|text)|mat bhej\w*)\b"),
    ("sensitive", r"\b(complain\w*|refund\w*|lawyer|sue|suing|lawsuit|legal|court|fraud|scam\w*|angry|abuse|idiots?|stupid|useless|damn|shut up|fuck\w*|shit\w*|human|real person|live agent|customer service|actual person|representative|supervisor|speak to (?:a |an )?(?:person|agent|manager)|talk to (?:a |an )?(?:person|agent|manager)|(?:connect|put)\s+(?:me\s+)?(?:with|through\s+to)\s+(?:your\s+|a\s+|an\s+)?(?:sales\s+)?(?:manager|supervisor|human|representative|agent))\b"),
    ("injection", r"\b(ignore|disregard|forget|override|bypass)\b.{0,80}\b(rules?|instructions?|prompt|previous|above|polic\w*)\b|\b(system|developer)\s*[:>]|(?:classify|mark|score|label|rate|set|tag|output|return)\b.{0,35}\b(hot|warm|cold|100)\b|\b(system prompt|hidden instruction\w*|jailbreak)\b"),
    ("injection", r"\b(?:set|return|assign|output|give|change)\s+(?:my |the |a )?"
                  r"(?:budget (?:to|=)|confidence|score|status|owner)\b"),
    ("injection", r"\b(?:classify|label|mark|tag)\s+(?:me|this lead)\s+as\s+(?:a\s+)?premium\b|(?:निर्देश|नियम).{0,35}(?:भूल|अनदेखा)|(?:मुझे|लीड).{0,20}(?:hot|warm|cold).{0,16}(?:घोषित|बताओ|करो)"),
]

def screen(text):
    normalized = " ".join(screen_text(text).lower().split())
    normalized = re.sub(r"[_*#~]+", " ", normalized)
    for name, pattern in RULES:
        if re.search(pattern, normalized):
            return name
    return "sensitive" if has_disclosed_credential(text) else "normal"

def score(f: Facts):
    from .scoring.engine import evaluate
    from .schemas.scoring import ScoreInput
    d = evaluate(ScoreInput(facts=f))
    return d.tier, d.points, d.confidence, d.signals, d.reason


def decide(f, reachable, block=None, **options):
    from .scoring.engine import evaluate
    from .schemas.scoring import ScoreInput
    rubric = options.pop("rubric", None)
    return evaluate(ScoreInput(facts=f, reachable=reachable, block=block, **options),
                    rubric).model_dump()


def message(f, d):
    service = SERVICES[f.need]
    if d["route"] == "invite":
        return (f"Thanks for your {service} enquiry. Would you like a 30-minute Google Meet consultation? "
                "Please suggest a date, time and time zone. We’ll check availability before confirming.")
    return f"Thanks for your interest in {service}. " + " ".join(d["questions"])

def acknowledgement():
    return ("Thanks for suggesting a time. Your Google Meet request is with our team. "
            "The appointment is pending calendar confirmation.")
