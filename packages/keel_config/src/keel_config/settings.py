"""Validated settings (ADR 0009: pydantic-settings; secrets are SecretStr and never printed).

Phase 2 talks to scratch sites only. The scratch Administrator password comes from the environment
(`KEEL_SCRATCH_ADMIN_PASSWORD`) or from `ADMIN_PASSWORD` in the scratch bench's env file (`compose/scratch/.env`, the
file the scratch bench itself uses). The live bench's env file is never named here.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO = Path(__file__).resolve().parents[4]
SCRATCH_ENV_FILE = REPO / "compose" / "scratch" / ".env"


class ScratchSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=SCRATCH_ENV_FILE, extra="ignore", frozen=True)

    admin_user: str = Field(default="Administrator", validation_alias="KEEL_SCRATCH_ADMIN_USER")
    admin_password: SecretStr = Field(validation_alias=AliasChoices("KEEL_SCRATCH_ADMIN_PASSWORD", "ADMIN_PASSWORD"))

    @field_validator("admin_password")
    @classmethod
    def _not_placeholder(cls, v: SecretStr) -> SecretStr:
        if v.get_secret_value() in ("", "change-me"):
            raise ValueError("the scratch admin password is unset or still the placeholder")
        return v
