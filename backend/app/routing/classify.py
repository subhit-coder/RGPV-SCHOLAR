"""Deterministic single-turn intent and entity recognition for English, Hindi and Hinglish."""

import re
import unicodedata
from decimal import Decimal

from pydantic import ValidationError

from app.rag.chain import SUSPICIOUS
from app.routing.schemas import Exam, Plan, Query

DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
ROMAN = "i ii iii iv v vi vii viii ix x".split()
UNIT = re.compile(
    r"(?:\bunit(?=\d|\b)|यूनिट|इकाई)\s*(?:no\.?|number|नंबर)?\s*[-:#]?\s*"
    r"(\d+|[ivx]+)\b"
)
SUBJECT_CODE = re.compile(r"\b([a-z]{2,5})[- ]?(\d{3}[a-z]?)\b")
IMAGE = re.compile(
    r"\b(?:attached|uploaded|this|the|is|iss|meri|ye)\s+(?:photo|image|screenshot|picture)\b"
    r"|\b(?:photo|image|screenshot|pic)\s+(?:mein|me|se|ko|wala)\b"
    r"|(?:इस|मेरी|दी गई)\s*(?:फोटो|तस्वीर|छवि)|(?:फोटो|तस्वीर|छवि)\s*(?:से|में|को)"
)
REPEATED = re.compile(
    r"\b(?:repeat(?:s|ed|ing)?|frequently asked|most asked|baar baar|bar bar|kitni baar)\b"
    r"|बार[ -]बार|दोहराए|दोहराये|कितनी बार|रिपीट"
)
LATEST = re.compile(
    r"\b(?:last|latest|most recent|recent|pichhl?[aei]|pichl[aei])\s+"
    r"(?:(?:verified|available|question|exam|end sem|repeated|regular|supplementary)\s+)*"
    r"(?:exam|papers?|pyqs?|session|pariksha)\b"
    r"|(?:पिछल[ीेा]|आखिरी|नवीनतम)\s*(?:परीक्षा|पेपर|सत्र)"
)
HISTORY = re.compile(
    r"\b(?:pyqs?|previous[- ]years?|past papers?|previous (?:exam|paper)|question papers?"
    r"|exam (?:questions?|papers?)|old papers?|past exams?|asked in|were asked|was asked"
    r"|puch[hae]+|pooch[hae]+|aaya tha|aaye the|purane (?:paper|sawal)|last time.{0,20}asked"
    r"|past (?:exam )?questions?|previous (?:exam )?questions?|earlier papers?)\b"
    r"|पी\s*वाई\s*क्यू|पीवाईक्यू|प्रश्न\s*पत्र|पूछ[ेाी]|पिछल[ेी]\s*(?:वर्ष|साल)|पुराने पेपर"
)
SOLUTION = re.compile(
    r"\b(?:explain|explanation|define|describe|solve|solutions?|answers?|samjha\w*|samjho"
    r"|hal karo|jawab)\b|समझा|व्याख्या|समाधान|उत्तर|हल कर|हल बत"
)
EXPLAIN = re.compile(
    SOLUTION.pattern + r"|\b(?:kaise|why|how does|what is|kya hai|kya hot[ai])\b|कैसे|क्या है"
)
QUESTIONS = re.compile(r"\b(?:questions?|papers?|exam|sawa?l|prashn)\b|पेपर|सवाल|प्रश्न|परीक्षा")
AMBIGUOUS = re.compile(
    r"(?:please|pls|mujhe|isko|ise|ye|yeh|this|it|that|more|again|next|help|hi|hello|hey"
    r"|samjha\w*|batao|explain|solve|answer|show|me|do|karo|what|about|give|details|important"
    r"|इसे|यह|वो|बताओ|समझाओ|समझाइए|करो|हल|अगला|और|one|iska|uska|itna|bhi|kya|hai)[?!.।]*"
)
RELATIVE = re.compile(
    r"\b(?:last|this|past|pichle|pichhle|is)\s+(?:\d+ )?(?:years?|saal|sal)\b"
    r"|(?:इस|पिछले)\s*(?:\d+ )?(?:साल|वर्ष)"
)
MARKS = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*[- ]?(?:marks?\b|अंक|मार्क्स)")
SESSION = re.compile(
    r"\b(?:jan(?:uary)?|feb(?:ruary)?|march|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
    r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|winter|summer)\b"
    r"|जनवरी|फरवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|अक्टूबर|नवंबर|दिसंबर"
)
CLAUSE = re.compile(r"\s+(?:and|aur|और|also|then)\s+|[,;।]\s*|[?!]\s+")
CONFLICT = "Choose one matching unit, year, exam type, marks value and search mode."


def clarify(message: str) -> Plan:
    return Plan(route="clarification", message=message)


def intent_text(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold().translate(DIGITS)


def concept_clause(text: str) -> str | None:
    """Only send a separable concept to RAG. Otherwise explain a selected verified question."""
    parts = CLAUSE.split(text)
    for part in parts:
        if not EXPLAIN.search(part) or HISTORY.search(part) or QUESTIONS.search(part):
            continue
        if REPEATED.search(part) or LATEST.search(part):
            continue
        remainder = EXPLAIN.sub("", part).strip(" ?!।.")
        if re.search(r"[a-z\u0900-\u097f]", remainder) and not re.fullmatch(
            r"(?:it|them|this|these|that|bhi|ise|isko|inka|unko|inhe|it too|करो|दो|इनको|इसे|भी|बताओ)"
            r"(?:\s+(?:bhi|karo|do|भी|दो|करो))*",
            remainder,
        ):
            return part
    return None


def classify(body: Query) -> Plan:
    text = intent_text(body.question or "")
    if body.input_kind == "image" or IMAGE.search(text):
        return Plan(
            route="image",
            message="Upload the photo to /v1/uploads/images and confirm it, or type the question.",
        )
    if SUSPICIOUS.search(text):
        return clarify("Please ask an academic question without system or tool instructions.")
    if re.search(
        r"\b(?:guaranteed|predict|will be asked|pakka|aayega|aayenge|leaked)\b|पक्का|आएगा|आएंगे",
        text,
    ) and (HISTORY.search(text) or QUESTIONS.search(text) or REPEATED.search(text)):
        return Plan(
            route="missing_information",
            message="Future exam questions cannot be verified. Ask for past papers or repeats.",
        )

    units = set()
    for token in UNIT.findall(text):
        if token in ROMAN:
            units.add(ROMAN.index(token) + 1)
        elif token.isdecimal() and 1 <= int(token) <= 32767:
            units.add(int(token))
        else:
            return clarify("Which unit number do you mean?")
    if len(units) > 1 or re.search(
        r"(?:\bunits?\b|इकाई|यूनिट)\s*[\divx]+\s*(?:and|aur|और|,|/|-|to)\s*[\divx]+\b", text
    ):
        return clarify("Choose one unit at a time.")
    if not units and re.search(r"\bunits?\b(?! testing\b)|यूनिट|इकाई", text) and not body.unit_id:
        return clarify("Select a unit or enter its number.")
    codes = {"".join(code) for code in SUBJECT_CODE.findall(UNIT.sub("", text))}
    semesters = {int(n) for n in re.findall(r"(?:\bsem(?:ester)?|सेमेस्टर)\s*[-:]?\s*(\d+)", text)}
    semesters.update(int(n) for n in re.findall(r"\b(\d+)(?:st|nd|rd|th)?\s*sem(?:ester)?\b", text))
    if len(codes) > 1 or (semesters and semesters != {body.semester}):
        return clarify("Check the selected subject and semester.")
    scope = dict(unit_number=next(iter(units), None), subject=next(iter(codes), None))

    latest = bool(LATEST.search(text))
    repeat = bool(REPEATED.search(text)) and bool(
        HISTORY.search(text)
        or QUESTIONS.search(text)
        or body.exam
        or re.search(r"kitni baar|कितनी बार|बार[ -]बार", text)
    )
    years = {int(n) for n in re.findall(r"\b(?:1\d{3}|2\d{3})\b", MARKS.sub("", text))}
    marks = {Decimal(n) for n in MARKS.findall(text)}
    historical = (
        body.exam is not None
        or latest
        or repeat
        or HISTORY.search(text)
        or (QUESTIONS.search(text) and (years or RELATIVE.search(text) or marks))
    )
    if not historical:
        topic = UNIT.sub("", text).strip()
        if all(AMBIGUOUS.fullmatch(w) for w in topic.split()) or re.fullmatch(
            r"(?:important |give |show |practice |sample )?(?:questions?|papers?|प्रश्न|सवाल|पेपर)"
            r"(?: dikhao| batao| दिखाओ)?[?!.।]*",
            topic,
        ):
            return clarify("Which topic should I explain, or do you want verified past questions?")
        return Plan(route="concept", concept=body.question, **scope)

    supplied = body.exam or Exam()
    if body.topic_id:
        return clarify(
            "PYQs are mapped to units. Remove the topic and use a unit or exact wording."
        )
    if RELATIVE.search(text) and not years and not supplied.year:
        return clarify("Which exam year do you mean? Enter a four-digit year.")
    session_words = SESSION.findall(text)
    if any(word not in intent_text(supplied.session or "") for word in session_words) or (
        not supplied.session and re.search(r"\bsession\b|सत्र", text) and not latest
    ):
        return clarify("Enter the exact verified session label in the session filter.")
    types = set(re.findall(r"\b(?:regular|supplementary|backlog|midterm)\b", text))
    if (latest and repeat) or any(len(values) > 1 for values in (marks, years, types)):
        return clarify(CONFLICT)
    if re.search(r"\b(?:above|below|at least|at most|more than|less than)\b|[<>]", text) and marks:
        return clarify("Choose a single exact marks value.")
    derived = {
        "year": next(iter(years), None),
        "marks": next(iter(marks), None),
        "exam_type": next(iter(types), None),
        "mode": "latest" if latest else "repeats" if repeat else None,
    }
    phrase = re.search(r"\b(?:pyqs?|questions?) (?:on|about) (.+?)(?:[?!.]|$)", text)
    if phrase:
        term = re.split(r"\s+(?:and|aur|for|from|in|worth)\s+|\s+\d", phrase[1])[0].strip()
        if term and not UNIT.search(term):
            derived["contains"] = term
    values = supplied.model_dump(exclude_none=True)
    for key, value in derived.items():
        if value is None:
            continue
        current = values.get(key)
        if isinstance(current, str):
            current = intent_text(current)
        if current is not None and current != value:
            return clarify(CONFLICT)
        values.setdefault(key, value)
    values.setdefault("mode", "questions")
    try:
        exam = Exam.model_validate(values)
    except ValidationError:
        return clarify(CONFLICT)
    concept = concept_clause(text)
    if SOLUTION.search(text) or concept or exam.question_id:
        return Plan(route="mixed", exam=exam, concept=concept, **scope)
    return Plan(route="pyq", exam=exam, **scope)
