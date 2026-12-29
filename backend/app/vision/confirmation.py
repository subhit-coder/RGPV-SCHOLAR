"""Ten-minute confirmation receipts. No raw photos or OCR text in a receipt."""

import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
from fastapi import HTTPException

from app.auth.provider import Identity
from app.vision.schemas import Preview, Recognition, Solve

TTL = timedelta(minutes=10)
NUMBER = re.compile(r"(?im)^\s*(?:(?:q(?:uestion)?|प्रश्न)\s*\.?\s*)?\(?\d{1,2}[.):]\s+")


def split_questions(text: str) -> list[str]:
    numbered = list(NUMBER.finditer(text))
    if len(numbered) >= 2:
        return [part.strip() for part in NUMBER.split(text)[1:] if part.strip()]
    if text.count("?") >= 2:
        return [part.strip() for part in re.split(r"(?<=\?)\s+", text) if part.strip()]
    return [text.strip()]


def preview(raw: Recognition, key: bytes, person: Identity) -> Preview:
    if raw.kind == "diagram_unclear":
        return Preview(
            status="describe_diagram",
            message="Check arrow directions. Type the labels or upload a clearer crop.",
        )
    if raw.kind == "too_long":
        return Preview(status="crop_required", message="Crop the image to a single question.")
    if sum(c.isalnum() for c in raw.text) < 3:
        return Preview(
            status="unreadable",
            message="I could not read this question. Try a brighter, upright crop or type it.",
        )
    items = split_questions(raw.text)
    if not 1 <= len(items) <= 10 or raw.text.count("?") > len(items):
        return Preview(status="crop_required", message="Crop the image to one complete question.")
    expiry = datetime.now(UTC).replace(microsecond=0) + TTL
    token = jwt.encode(
        {
            "aud": "scholar-image",
            "sub": str(person.user_id),
            "sid": str(person.session_id),
            "exp": expiry,
            "jti": str(uuid4()),
            "count": len(items),
            "kind": raw.kind,
        },
        key,
        algorithm="HS256",
    )
    return Preview(
        status="choose_question" if len(items) > 1 else "confirm",
        message=("Select one question. " if len(items) > 1 else "")
        + "Check the wording, symbols and arrow direction. Correct any errors before solving.",
        candidates=items,
        kind=raw.kind,
        upload_token=token,
        expires_at=expiry,
    )


def check(body: Solve, key: bytes, person: Identity) -> str:
    try:
        claims = jwt.decode(
            body.upload_token.get_secret_value(),
            key,
            algorithms=["HS256"],
            audience="scholar-image",
            options={"require": ["exp", "sub", "sid", "jti", "count", "kind"]},
        )
        if (
            claims["sub"] != str(person.user_id)
            or claims["sid"] != str(person.session_id)
            or claims["kind"] not in ("text", "flow")
            or type(claims["count"]) is not int
            or not 1 <= claims["count"] <= 10
        ):
            raise ValueError("Ticket mismatch")
    except jwt.PyJWTError, TypeError, ValueError, OverflowError, RecursionError:
        raise HTTPException(404, "Image confirmation unavailable. Upload again.") from None
    if (
        claims["count"] > 1
        and body.question_number is None
        or (body.question_number or 1) > claims["count"]
        or body.question.count("?") > 1
    ):
        raise HTTPException(422, "Choose one listed question and confirm its text")
    return claims["kind"]
