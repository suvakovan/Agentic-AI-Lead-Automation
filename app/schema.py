"""Domain facts and backwards-compatible intake exports."""

from typing import Annotated, Literal

from pydantic import Field

from .adapters import normalize
from .schemas.intake import (
    Contact, Form, Instagram, Lead, Message, Sender, Short, Strict, Website, WhatsApp,
)
from .utils.normalization import EMAIL, PHONE


class Facts(Strict):
    need: Literal["website","app","automation","chatbot","analytics","cloud","other"] | None
    budget_inr: Annotated[int, Field(ge=0, le=1_000_000_000)] | None
    timeline_days: Annotated[int, Field(ge=0, le=3650)] | None
    role: Literal["decision_maker","influencer"] | None
    company: Short | None
    location: Short | None
    intent: Literal["project","browsing","nonbuyer","unclear"]
    risk: Literal["normal","sensitive","injection","opt_out"]

def empty(risk="normal"):
    return Facts(need=None,budget_inr=None,timeline_days=None,role=None,company=None,
                 location=None,intent="unclear",risk=risk)
