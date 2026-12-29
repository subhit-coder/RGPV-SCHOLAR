"""Execute a bounded workflow. Keep SQL evidence separate from extractive explanations."""

import re
from collections.abc import Callable

import sqlalchemy as sa
from fastapi import HTTPException
from pydantic import ValidationError

from app.auth.provider import Identity
from app.auth.repository import request_connection
from app.catalog.repository import outline
from app.pyq import schemas as pyq
from app.pyq import service as papers
from app.rag.schemas import Answer, Question
from app.routing.classify import classify, intent_text
from app.routing.schemas import Mode, Plan, Query, Records, Result

LOOKUP = {"questions": papers.questions, "latest": papers.latest, "repeats": papers.repeats}
REQUIRED = ("branch_id", "semester", "subject_id", "syllabus_version_id")


def clarify(message: str, **evidence) -> Result:
    return Result(route="clarification", status="clarification", message=message, **evidence)


def missing(message: str, **evidence) -> Result:
    return Result(
        route="missing_information", status="insufficient_evidence", message=message, **evidence
    )


def resolve(conn: sa.Connection, body: Query, plan: Plan) -> dict | Result:
    """Resolve the requested unit only inside the selected published catalog version."""
    scope = {k: getattr(body, k) for k in REQUIRED}
    if None in scope.values():
        return clarify("Select a branch, semester, subject and published syllabus version.")
    c = outline.c
    statement = (
        sa.select(c.unit_id, c.unit_number, c.subject_code, c.subject_name)
        .distinct()
        .where(
            c.id == body.syllabus_version_id,
            c.branch_id == body.branch_id,
            c.semester == body.semester,
            c.subject_id == body.subject_id,
        )
    )
    if body.unit_id:
        statement = statement.where(c.unit_id == body.unit_id)
    if body.topic_id:
        statement = statement.where(c.topic_id == body.topic_id)
    rows = conn.execute(statement).mappings().all()
    if not rows:
        raise HTTPException(404, "Selection unavailable")
    code = re.sub(r"[^a-z0-9]", "", rows[0]["subject_code"].casefold())
    if plan.subject and plan.subject != code:
        return clarify("The subject code differs from the selected subject. Check your selection.")
    title = rows[0]["subject_name"].casefold()
    aliases = {"dbms": "database management", "os": "operating system"}
    for alias, name in aliases.items():
        if re.search(rf"\b{alias}\b|{name}", intent_text(body.question or "")):
            if name not in title and alias not in title.split() and code != alias:
                return clarify("The requested subject differs from your selection. Confirm it.")
    if plan.unit_number:
        ids = {r["unit_id"] for r in rows if r["unit_number"] == plan.unit_number}
        if len(ids) != 1:
            return clarify("That unit does not match the current selection. Choose a listed unit.")
        scope["unit_id"] = ids.pop()
    elif body.topic_id and not body.unit_id:
        return clarify("Select the unit for this topic.")
    else:
        scope["unit_id"] = body.unit_id
    return scope


def examples(records: Records) -> list[pyq.Question]:
    if isinstance(records, pyq.Repeats):
        return [q for group in records.items for q in group.examples]
    return records.items


def execute(
    engine: sa.Engine | None,
    user: Identity,
    body: Query,
    explain: Callable[[Question], Answer],
) -> Result:
    plan = classify(body)
    evidence = {}
    selected = None
    prompt = plan.concept
    with request_connection(engine, user) as conn:
        conn.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        if plan.route == "image":
            return Result(route="image", status="clarification", message=plan.message)
        if plan.route == "clarification":
            return clarify(plan.message)
        if plan.route == "missing_information":
            return missing(plan.message)
        scope = resolve(conn, body, plan)
        if isinstance(scope, Result):
            return scope
        if plan.exam:
            mode: Mode = plan.exam.mode or "questions"
            terms = plan.exam.model_dump(exclude={"mode", "question_id"})
            filters = pyq.Filters(**scope, **terms)
            records = LOOKUP[mode](conn, filters)
            evidence = dict(exam_mode=mode, applied_filters=filters, records=records)
            if not records.items:
                if isinstance(records, pyq.Latest) and records.status == "unknown_year":
                    return missing("These papers have no verified year to rank.", **evidence)
                return missing("No verified exam results match these filters.", **evidence)
            if plan.route == "pyq":
                return Result(route="pyq", status="answered", **evidence)
            if plan.exam.question_id or not prompt:
                candidates = examples(records)
                if plan.exam.question_id:
                    candidates = [q for q in candidates if q.id == plan.exam.question_id]
                if len(candidates) != 1 or (not plan.exam.question_id and records.has_more):
                    return clarify(
                        "Choose a listed question using exam.question_id, or narrow the filters.",
                        **evidence,
                    )
                selected = candidates[0]
                prompt = selected.question_text
                if not scope["unit_id"] and len(selected.unit_ids) == 1:
                    scope["unit_id"] = selected.unit_ids[0]

    # No checked-out connection during encoding or generation. Never pass the PYQ request
    # itself as an instruction to reconstruct exam history.
    try:
        question = Question(**scope, topic_id=body.topic_id, question=prompt)
    except ValidationError:
        return clarify("Enter a shorter, specific academic question.", **evidence)
    answer = explain(question)
    if evidence:
        with request_connection(engine, user) as conn:
            conn.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
            if LOOKUP[mode](conn, filters) != records:
                raise HTTPException(409, "Exam sources changed. Search again.")
        evidence["explained_question_id"] = selected.id if selected else None
    if answer.status == "insufficient_evidence":
        if evidence:
            return Result(
                route="mixed",
                status="partial",
                explanation=answer,
                message="Verified questions found. No supported explanation was found.",
                **evidence,
            )
        return missing("No approved material supports an answer.", explanation=answer)
    return Result(route=plan.route, status="answered", explanation=answer, **evidence)
