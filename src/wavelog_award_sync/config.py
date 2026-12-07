
import os
from dataclasses import dataclass
from pathlib import Path

from .env_loader import load_env_file


@dataclass
class Settings:
    """Application configuration."""

    wavelog_url: str
    wavelog_api_v2_token: str
    wavelog_station_id: str
    database_path: str

    @classmethod
    def from_env(cls) -> "Settings":
        """Load application settings from environment variables."""

        project_root = Path(__file__).resolve().parents[2]
        load_env_file(project_root / "config.env")

        required = {
            "WAVELOG_URL": os.getenv("WAVELOG_URL"),
            "WAVELOG_API_V2_TOKEN": os.getenv(
                "WAVELOG_API_V2_TOKEN"
            ),
            "WAVELOG_STATION_ID": os.getenv("WAVELOG_STATION_ID"),
        }

        missing = [
            name for name, value in required.items()
            if not value or not value.strip()
        ]

        if missing:
            raise ValueError(
                "Missing required configuration: "
                + ", ".join(missing)
            )

        wavelog_url = required["WAVELOG_URL"].strip().rstrip("/")

        if not wavelog_url.startswith(("https://", "http://")):
            raise ValueError(
                "WAVELOG_URL must start with http:// or https://"
            )

        database_path = os.getenv(
            "DATABASE_PATH",
            "./data/awards_v2.db",
        ).strip()

        if not database_path:
            raise ValueError("DATABASE_PATH must not be empty.")

        return cls(
            wavelog_url=wavelog_url,
            wavelog_api_v2_token=required[
                "WAVELOG_API_V2_TOKEN"
            ].strip(),
            wavelog_station_id=required["WAVELOG_STATION_ID"].strip(),
            database_path=database_path,
        )
