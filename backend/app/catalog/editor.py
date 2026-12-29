"""Private draft editing for a trusted operator transaction. No public write route."""

from typing import Annotated
from uuid import UUID

import sqlalchemy as sa
from pydantic import Field

from app.catalog.drafts import DraftConflict, Fields
from app.models.activity import AuditLog
from app.models.catalog import SyllabusVersion, Topic, Unit
from app.models.documents import Document, DocumentVersion


class UnitEdit(Fields):
    version_id: UUID
    document_version_id: UUID
    number: int = Field(ge=1, le=32767)
    title: str = Field(min_length=1, max_length=300)
    # Omitted positions stay unchanged. Explicit removal needs a separate dependency review.
    topics: dict[
        Annotated[int, Field(ge=1, le=2147483647)],
        Annotated[str, Field(min_length=1, max_length=500)],
    ] = Field(default_factory=dict, max_length=250)


def edit_unit(conn: sa.Connection, edit: UnitEdit) -> UUID:
    """Serialize edits on the version, retaining stable unit and topic identifiers."""
    version = SyllabusVersion
    source = DocumentVersion
    eligible = conn.scalar(
        sa.select(version.id)
        .join(source, source.id == version.document_version_id)
        .join(Document, Document.id == source.document_id)
        .where(
            version.id == edit.version_id,
            version.status == "draft",
            source.id == edit.document_version_id,
            Document.kind == "syllabus",
            source.review_status == "approved",
            source.reviewed_by.is_not(None),
            source.reviewed_at <= sa.func.now(),
            source.publication_status.in_(("unpublished", "published")),
        )
        .with_for_update()
    )
    if eligible is None:
        raise DraftConflict("Expected a draft with its approved syllabus source")
    unit = conn.execute(
        sa.select(Unit.id, Unit.title)
        .where(Unit.syllabus_version_id == edit.version_id, Unit.number == edit.number)
        .with_for_update()
    ).one_or_none()
    changed = unit is None or unit.title != edit.title
    if unit is None:
        uid = conn.scalar(
            sa.insert(Unit)
            .values(syllabus_version_id=edit.version_id, number=edit.number, title=edit.title)
            .returning(Unit.id)
        )
    else:
        uid = unit.id
        if changed:
            conn.execute(sa.update(Unit).where(Unit.id == uid).values(title=edit.title))
    changed_positions = []
    if edit.topics:
        rows = conn.execute(
            sa.select(Topic.position, Topic.title)
            .where(Topic.unit_id == uid, Topic.position.in_(list(edit.topics)))
            .with_for_update()
        )
        previous = dict(rows.all())
        for position, title in edit.topics.items():
            if position not in previous:
                conn.execute(sa.insert(Topic).values(unit_id=uid, position=position, title=title))
            elif previous[position] != title:
                conn.execute(
                    sa.update(Topic)
                    .where(Topic.unit_id == uid, Topic.position == position)
                    .values(title=title)
                )
            else:
                continue
            changed_positions.append(position)
    if changed or changed_positions:
        conn.execute(
            sa.insert(AuditLog).values(
                action="catalog.unit_edited",
                target_type="unit",
                target_id=uid,
                details={
                    "version_id": str(edit.version_id),
                    "positions": sorted(changed_positions),
                },
            )
        )
    return uid
