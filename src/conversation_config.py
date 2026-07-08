"""Validated, hot-reloadable configuration for one-to-one conversations."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError


DEFAULT_CONVERSATION_CONFIG = Path("config/conversations.json")
CONVERSATION_CONFIG_ENV = "CHAT_AGENT_CONFIG"
RelationshipKind = Annotated[
    str,
    Field(pattern=r"^[a-z][a-z0-9_-]*$", min_length=1, max_length=64),
]


class ConversationConfigError(RuntimeError):
    """Raised when conversation identity configuration cannot be used safely."""


class ProfileConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    name: str = Field(min_length=1)
    attributes: dict[str, JsonValue] = Field(default_factory=dict)


class RelationshipConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    kind: RelationshipKind
    label: str = Field(min_length=1)
    attributes: dict[str, JsonValue] = Field(default_factory=dict)


class ContactConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    counterpart_profile: ProfileConfig
    relationship: RelationshipConfig


class ConversationsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1]
    self_profile: ProfileConfig
    contacts: dict[str, ContactConfig] = Field(min_length=1)


class ConversationContext(BaseModel):
    """Immutable identity and relationship snapshot used by one reply turn."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    contact: str
    self_profile: ProfileConfig
    counterpart_profile: ProfileConfig
    relationship: RelationshipConfig

    def prompt_payload(self) -> dict[str, JsonValue]:
        return {
            "contact": self.contact,
            "self_profile": self.self_profile.model_dump(mode="json"),
            "counterpart_profile": self.counterpart_profile.model_dump(mode="json"),
            "relationship": self.relationship.model_dump(mode="json"),
        }


def resolve_conversation_config_path(
    explicit_path: str | os.PathLike[str] | None = None,
) -> Path:
    if explicit_path is not None:
        return Path(explicit_path)
    configured = os.getenv(CONVERSATION_CONFIG_ENV)
    return Path(configured) if configured else DEFAULT_CONVERSATION_CONFIG


class ConversationConfigProvider:
    """Reload configuration after a successful file change.

    Failed reloads never fall back to the previous data: the caller receives an
    error and can retry the same incoming message after the file is corrected.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self._signature: tuple[int, int, int] | None = None
        self._config: ConversationsConfig | None = None

    @staticmethod
    def _file_signature(path: Path) -> tuple[int, int, int]:
        stat = path.stat()
        return stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size

    def _load(self) -> ConversationsConfig:
        try:
            signature = self._file_signature(self.path)
        except OSError as exc:
            raise ConversationConfigError(
                f"无法读取会话配置文件 {self.path}: {exc}"
            ) from exc

        if self._config is not None and signature == self._signature:
            return self._config

        try:
            raw = self.path.read_text(encoding="utf-8")
            payload = json.loads(raw)
            parsed = ConversationsConfig.model_validate(payload)
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            # A failed reload invalidates the previous cache. This guarantees
            # that a quickly corrected file cannot accidentally reuse stale
            # data even on filesystems with coarse timestamp resolution.
            self._config = None
            self._signature = None
            raise ConversationConfigError(
                f"会话配置文件 {self.path} 无效: {exc}"
            ) from exc

        self._config = parsed
        self._signature = signature
        return parsed

    def resolve(self, contact: str) -> ConversationContext:
        config = self._load()
        try:
            contact_config = config.contacts[contact]
        except KeyError as exc:
            raise ConversationConfigError(
                f"会话配置 {self.path} 中没有联系人 {contact!r}"
            ) from exc
        return ConversationContext(
            contact=contact,
            self_profile=config.self_profile,
            counterpart_profile=contact_config.counterpart_profile,
            relationship=contact_config.relationship,
        )
