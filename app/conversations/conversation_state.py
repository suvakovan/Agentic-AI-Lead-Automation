"""Conversation states and reply classification."""
from typing import Literal

ConversationState = Literal[
    "OPEN",
    "AWAITING_QUALIFICATION",
    "AWAITING_SLOT",
    "AWAITING_ALTERNATIVE",
    "BOOKED",
    "HUMAN_REVIEW",
    "OPTED_OUT",
    "PARKED",
]

ReplyCategory = Literal[
    "OPT_OUT",
    "HUMAN_ASSISTANCE",
    "COMPLAINT",
    "PROMPT_INJECTION",
    "CANCEL_MEETING",
    "RESCHEDULE_MEETING",
    "REJECT_MEETING",
    "PREFERRED_TIME",
    "QUALIFICATION_UPDATE",
    "UNCLEAR",
]
