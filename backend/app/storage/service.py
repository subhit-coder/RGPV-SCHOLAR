"""Register only byte-verified private PDFs. Retrying a partial upload reuses its key."""

from hashlib import sha256
from uuid import UUID

import sqlalchemy as sa

from app.auth.provider import Identity
from app.storage import repository as repo
from app.storage.client import Storage
from app.storage.validation import Metadata, page_count


def upload(
    engine: sa.Engine, user: Identity, storage: Storage, fields: Metadata, data: bytes
) -> repo.DocumentInfo:
    digest = sha256(data).hexdigest()
    pages = page_count(data)
    meta = fields.model_dump(mode="json", exclude_none=True)
    storage.ensure_bucket()
    ticket = repo.command(
        engine, user, repo.RESERVE, digest=digest, size=len(data), pages=pages, meta=meta
    )
    # No SQL connection is held while sending the file. A key collision never overwrites bytes.
    storage.put_once(ticket, data)
    storage.download(ticket, digest, len(data))
    version = repo.command(engine, user, repo.COMPLETE, ticket=ticket, meta=meta)
    return repo.DocumentInfo.model_validate(repo.get(engine, user, version))


def download(engine: sa.Engine, user: Identity, storage: Storage, version: UUID) -> bytes:
    row = repo.get(engine, user, version)
    storage.ensure_bucket()
    return storage.download(row["ticket_id"], row["sha256"], row["byte_size"])
