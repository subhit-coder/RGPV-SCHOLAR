"""Server-only Supabase Storage adapter, pinned to one private bucket and project."""

from hashlib import sha256
from uuid import UUID

import httpx2

from app.core.config import Settings

BUCKET = "scholar-academic"
LIMIT = 6 * 1024 * 1024
PDF = "application/pdf"


class StorageError(Exception):
    """Sanitized operation outcome. Never include provider response bodies."""


def object_key(ticket: UUID) -> str:
    return f"pdf/{UUID(str(ticket))}.pdf"


class Storage:
    def __init__(self, settings: Settings):
        if not settings.auth_url or not settings.supabase_storage_key:
            raise StorageError("Configure the server Storage key")
        self._base = settings.auth_url.removesuffix("/auth/v1") + "/storage/v1"
        self._key = settings.supabase_storage_key

    def _headers(self) -> dict[str, str]:
        return {"apikey": self._key.get_secret_value()}

    def _request(
        self, method: str, path: str, *, data: dict | None = None, body: bytes | None = None
    ) -> httpx2.Response:
        headers = self._headers()
        if body is not None:
            headers.update({"Content-Type": PDF, "x-upsert": "false", "Cache-Control": "max-age=0"})
        try:
            return httpx2.request(
                method,
                self._base + path,
                headers=headers,
                json=data,
                content=body,
                timeout=20,
                follow_redirects=False,
                trust_env=False,
            )
        except httpx2.HTTPError, OSError:
            raise StorageError("Storage request failed") from None

    def ensure_bucket(self, *, create: bool = False) -> None:
        if create:
            listing = self._request("GET", "/bucket")
            if listing.status_code != 200:
                raise StorageError(f"Bucket list failed (HTTP {listing.status_code})")
            if not any(b.get("id") == BUCKET for b in listing.json()):
                result = self._request(
                    "POST",
                    "/bucket",
                    data={
                        "id": BUCKET,
                        "name": BUCKET,
                        "public": False,
                        "file_size_limit": LIMIT,
                        "allowed_mime_types": [PDF],
                    },
                )
                if result.status_code not in (200, 201, 409):
                    raise StorageError(f"Bucket creation failed (HTTP {result.status_code})")
        result = self._request("GET", f"/bucket/{BUCKET}")
        if result.status_code != 200:
            raise StorageError(f"Private bucket unavailable (HTTP {result.status_code})")
        try:
            bucket = result.json()
        except ValueError:
            raise StorageError("Invalid bucket metadata") from None
        if (
            not isinstance(bucket, dict)
            or bucket.get("id") != BUCKET
            or bucket.get("public") is not False
            or bucket.get("file_size_limit") != LIMIT
            or bucket.get("allowed_mime_types") != [PDF]
        ):
            raise StorageError("Bucket settings differ. No existing settings changed.")

    def put_once(self, ticket: UUID, data: bytes) -> bool:
        if not 0 < len(data) <= LIMIT:
            raise StorageError("Invalid object length")
        response = self._request("POST", f"/object/{BUCKET}/{object_key(ticket)}", body=data)
        if response.status_code in (200, 201):
            return True
        if response.status_code == 409:
            return False
        if response.status_code == 400:
            try:
                if response.json().get("error") in ("Duplicate", "KeyAlreadyExists"):
                    return False
            except ValueError, AttributeError:
                pass
        raise StorageError(f"Object upload failed (HTTP {response.status_code})")

    def download(self, ticket: UUID, digest: str, size: int) -> bytes:
        if not 0 < size <= LIMIT:
            raise StorageError("Invalid recorded size")
        url = f"{self._base}/object/authenticated/{BUCKET}/{object_key(ticket)}"
        data = bytearray()
        try:
            with httpx2.stream(
                "GET",
                url,
                headers={**self._headers(), "Accept-Encoding": "identity"},
                timeout=20,
                follow_redirects=False,
                trust_env=False,
            ) as response:
                if response.status_code != 200:
                    raise StorageError(f"Object download failed (HTTP {response.status_code})")
                if response.headers.get("content-type", "").split(";")[0].lower() != PDF:
                    raise StorageError("Stored MIME type mismatch")
                for block in response.iter_raw(chunk_size=65536):
                    if len(data) + len(block) > size:
                        raise StorageError("Stored object exceeds recorded size")
                    data.extend(block)
        except httpx2.HTTPError, OSError:
            raise StorageError("Storage download failed") from None
        if len(data) != size or sha256(data).hexdigest() != digest:
            raise StorageError("Stored PDF integrity check failed")
        return bytes(data)


def main() -> int:
    try:
        settings = Settings()
        if settings.app_env != "development":
            return 2
        Storage(settings).ensure_bucket(create=True)
        print("Private scholar-academic bucket verified. PDF only, 6291456 bytes maximum.")
        return 0
    except StorageError as exc:
        print(str(exc))
    except Exception:
        print("Check local Storage settings. Provider response withheld.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
