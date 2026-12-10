import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    storage_root: Path = Path(os.getenv("STORAGE_ROOT", "data/storage"))
    database_url: str | None = field(default_factory=lambda: os.getenv("DATABASE_URL"), repr=False)
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str(512 * 1024 * 1024)))
    upload_rate_per_minute: int = int(os.getenv("UPLOAD_RATE_PER_MINUTE", "20"))
