"""Translate catalog write outcomes into stable HTTP errors without vendor details."""

from uuid import UUID

import sqlalchemy as sa
from fastapi import HTTPException

from app.admin import repository as repo
from app.admin.schemas import Command, Patch, Record


def apply[T: Record](
    conn: sa.Connection, resource: repo.Resource[T], command: Command, item: UUID | None = None
) -> T:
    expected = None
    if isinstance(command, Patch):
        if item is None or repo.find(conn, resource, item) is None:
            raise HTTPException(404, "Catalog record not found")
        expected = command.revision
    fields = command.model_dump(
        mode="json", exclude={"revision"}, exclude_unset=True, exclude_none=item is None
    )
    try:
        saved = repo.write(conn, resource, item, expected, fields)
    except sa.exc.DBAPIError as exc:
        state = getattr(exc.orig, "sqlstate", None)
        if state == "42501":
            raise HTTPException(403, "Admin access required") from None
        if state == "23505":
            raise HTTPException(409, "Catalog record already exists") from None
        if state == "23503":
            raise HTTPException(409, "Referenced record unavailable") from None
        if state in {"P0001", "55P03", "40001", "40P01"}:
            raise HTTPException(
                409, "Check the current revision, draft status and source"
            ) from None
        if state in {"22023", "23502", "23514", "22003", "22001"}:
            raise HTTPException(422, "Invalid request fields") from None
        raise
    result = repo.find(conn, resource, saved)
    if result is None:
        raise HTTPException(503, "Catalog write unavailable")
    return result
