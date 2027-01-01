"""
Scan photos and heatmaps, kept in the database.

Free hosts wipe the local disk on every restart, so files live in the same
Postgres (or local SQLite) database as everything else. They are served at
/storage/<kind>/<scan_id>.jpg.
"""
from typing import Optional

from .database import database

KINDS = ("images", "gradcams")


class DatabaseStorage:
    async def upload_image(self, data: bytes, scan_id: str) -> str:
        return self._save(f"images/{scan_id}.jpg", data)

    async def upload_gradcam(self, data: bytes, scan_id: str) -> str:
        return self._save(f"gradcams/{scan_id}.jpg", data)

    def _save(self, key: str, data: bytes) -> str:
        database.save_file(key, data)
        return f"/storage/{key}"

    def read(self, kind: str, name: str) -> Optional[bytes]:
        if kind not in KINDS:
            return None
        return database.get_file(f"{kind}/{name}")
