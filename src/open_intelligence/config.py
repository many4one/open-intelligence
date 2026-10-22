"""Small, environment-based application configuration."""

from dataclasses import dataclass
import os


LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


@dataclass(frozen=True)
class Settings:
    """Operational settings only; these grant no analytical capabilities."""

    log_level: str = "INFO"

    def __post_init__(self) -> None:
        if self.log_level not in LOG_LEVELS:
            raise ValueError("OI_LOG_LEVEL must be one of: " + ", ".join(LOG_LEVELS))

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(log_level=os.environ.get("OI_LOG_LEVEL", "INFO").strip().upper())
