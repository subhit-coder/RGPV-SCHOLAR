"""Read the active user's database roles under a transaction-local RLS identity."""

from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa
from fastapi import HTTPException

from app.auth.provider import Identity, unauthorized, unavailable
from app.auth.schemas import Account, ProfileUpdate
from app.models.catalog import Profile, UserRole


@contextmanager
def request_connection(engine: sa.Engine | None, identity: Identity) -> Iterator[sa.Connection]:
    """Validate the live session and keep all protected reads in that transaction."""
    if engine is None:
        raise unavailable()
    try:
        with engine.begin() as conn:
            active = conn.scalar(
                sa.text("SELECT scholar.start_request(:uid, :sid)"),
                {"uid": identity.user_id, "sid": identity.session_id},
            )
            if not active:
                raise unauthorized()
            yield conn
    except sa.exc.SQLAlchemyError:
        raise unavailable() from None


def account_for(
    engine: sa.Engine | None, identity: Identity, patch: ProfileUpdate | None = None
) -> Account:
    with request_connection(engine, identity) as conn:
        owner = Profile.id == identity.user_id
        if patch is not None:
            conn.execute(
                sa.update(Profile).where(owner).values(**patch.model_dump(exclude_unset=True))
            )
        row = (
            conn.execute(sa.select(Profile.id, Profile.display_name, Profile.language).where(owner))
            .mappings()
            .one_or_none()
        )
        roles = conn.scalars(
            sa.select(UserRole.role)
            .where(UserRole.user_id == identity.user_id)
            .order_by(UserRole.role)
        ).all()
        if row is None or not roles:
            raise HTTPException(403, "No account access")
        return Account(**row, roles=list(roles))
