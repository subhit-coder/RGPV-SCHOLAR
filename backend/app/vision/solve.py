"""Bounded exact solvers and cited academic answers for a confirmed transcription."""

import re
from collections.abc import Callable
from fractions import Fraction

from app.rag.chain import SUSPICIOUS
from app.routing.classify import HISTORY, intent_text
from app.routing.schemas import Query, Result
from app.vision.schemas import Solution

# Strictly one x term, optionally followed by an integer constant, on either side.
SIDE = re.compile(
    r"(?:(?P<coef>[+-]?(?:\d{1,7}\*?)?)x(?P<offset>[+-]\d{1,7})?|(?P<number>[+-]?\d{1,7}))"
)
LABEL = re.compile(r"[\w][\w ]{0,39}")


def linear(text: str) -> Solution | None:
    if re.search(r"[⁰¹²³⁴⁵⁶⁷⁸⁹₀-₉]", text):
        return None
    text = re.sub(r"^(?:solve(?: for x)?|find x|हल करो|solve karo)\s*:?\s*", "", intent_text(text))
    if text.count("=") != 1 or "x" not in text:
        return None
    text = text.replace("−", "-").replace("×", "*").rstrip("?.।")
    if re.search(r"\d\s+\d", text):
        return None
    parts = []
    for side in text.replace(" ", "").split("="):
        match = SIDE.fullmatch(side)
        if not match:
            return None
        if match["number"]:
            parts.append((0, int(match["number"])))
        else:
            k = match["coef"].rstrip("*")
            coefficient = -1 if k == "-" else 1 if k in ("", "+") else int(k)
            parts.append((coefficient, int(match["offset"] or "0")))
    (a, b), (c, d) = parts
    coeff, value = a - c, d - b
    steps = [
        f"Collect x terms on the left and constants on the right. ({a} − ({c}))x = {d} − ({b}).",
        f"Simplify to {coeff}x = {value}.",
    ]
    if coeff == 0:
        conclusion = "All real x satisfy the equation." if value == 0 else "There is no solution."
        steps.append("The variable cancels. Check whether the remaining equality is true.")
    else:
        x = Fraction(value, coeff)
        result = a * x + b
        steps.append(f"Divide both sides by {coeff}. This gives x = {x}.")
        steps.append(f"Substitute {x} into the original equation. Both sides equal {result}.")
        conclusion = f"x = {x}"
    return Solution(method="equation", status="solved", steps=steps, conclusion=conclusion)


def path(text: str) -> Solution | None:
    labels = [label.strip() for label in re.split(r"->|→", text)]
    if not 2 <= len(labels) <= 8 or not all(LABEL.fullmatch(label) for label in labels):
        return None
    if len(set(labels)) != len(labels):
        return None
    return Solution(
        method="flow",
        status="solved",
        steps=[f"Start at {labels[0]}."]
        + [
            f"Follow the arrow from {a} to {b}."
            for a, b in zip(labels[:-1], labels[1:], strict=True)
        ],
        conclusion=f"The path ends at {labels[-1]} after {len(labels) - 1} transitions.",
    )


def clarify(text: str) -> Solution:
    return Solution(method="clarification", status="clarification", conclusion=text)


def solve(
    query: Query,
    kind: str,
    route: Callable[[Query], Result],
    check_scope: Callable[[Query], None],
) -> Solution:
    text = query.question
    if SUSPICIOUS.search(text):
        return clarify(
            "Remove instructions about system settings and submit one academic question."
        )
    if query.exam is None and not HISTORY.search(intent_text(text)):
        local = linear(text) or path(text)
        if local:
            check_scope(query)
            return local
        if kind == "flow" or re.search(r"->|→|←|<[-=]|⇒", text):
            return clarify(
                "Confirm one directed chain such as A -> B -> C. Describe branches separately."
            )
        if (
            "=" in text
            and re.search(r"\d|[+*/^]", text)
            and not re.search(r"\bselect\b", text, re.I)
        ):
            return clarify(
                "Check the symbols. Use a linear equation in x with integer coefficients."
            )
    result = route(query)
    if result.route == "image":
        return clarify("Type the actual question, including labels or symbols needed to solve it.")
    steps = []
    if result.explanation and result.explanation.answer:
        # Preserve quoted sentences and their common citation rather than inventing missing steps.
        steps = re.split(r"(?<=[.?!।॥])\s+", result.explanation.answer)
    return Solution(
        method="academic",
        status=result.status,
        steps=steps,
        conclusion=result.message,
        result=result,
    )
