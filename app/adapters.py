"""Convert validated source envelopes into one lead before starting a transaction."""

from functools import singledispatch

from app.schemas.intake import Contact, Instagram, Lead, Provided, Website, WhatsApp
from app.utils.normalization import clean_text, literal_contacts, mask_disclosed_credential


def _contacts(contact: Contact, text: str) -> dict[str, str | None]:
    literal = literal_contacts(text)
    return {
        "name": mask_disclosed_credential(clean_text(contact.name or "")) or None,
        "email": contact.email or literal.get("email"),
        "phone": contact.phone or literal.get("phone"),
    }


@singledispatch
def normalize(item: object) -> Lead:
    raise TypeError("Unsupported webhook source")


@normalize.register
def instagram(item: Instagram) -> Lead:
    text = clean_text(item.text)
    return Lead(
        key=item.mid, source="instagram", handle=item.sender.username,
        message_type="direct_message" if item.message_type == "dm" else item.message_type,
        original_text=item.text, text=text, provided=item.form or Provided(),
        source_timestamp=item.timestamp, metadata=item.metadata,
        **_contacts(item.sender, text),
    )


@normalize.register
def website(item: Website) -> Lead:
    text = clean_text(item.form.message)
    answers = item.form.model_dump(include=set(Provided.model_fields))
    return Lead(
        key=item.submission_id, source="website", message_type=item.message_type,
        original_text=item.form.message, text=text, provided=Provided(**answers),
        source_timestamp=item.timestamp, metadata=item.metadata,
        **_contacts(item.form, text),
    )


@normalize.register
def whatsapp(item: WhatsApp) -> Lead:
    text = clean_text(item.text)
    return Lead(
        key=item.mid, source="whatsapp", message_type=item.message_type,
        original_text=item.text, text=text, provided=Provided(),
        source_timestamp=item.timestamp, metadata=item.metadata,
        **_contacts(item.sender, text),
    )
