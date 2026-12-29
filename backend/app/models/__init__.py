"""Import all mappings before using the shared application metadata."""

from app.db.base import Base
from app.models import activity, catalog, documents, exams

__all__ = ["Base", "activity", "catalog", "documents", "exams"]
