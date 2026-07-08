"""Types shared by reply agents and polling coordination."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from src.image_catalog import ImageCatalog


@dataclass(frozen=True)
class SentAction:
    kind: Literal["text", "image"]
    history_text: str
    raw_echo: str
    image_id: str | None = None


@dataclass(frozen=True)
class ReplyTurnResult:
    actions: tuple[SentAction, ...] = ()
    skipped: bool = False
    partial_error: str | None = None

    @property
    def summary(self) -> str:
        if self.skipped:
            return "已跳过回复"
        return "；".join(action.history_text for action in self.actions)


@dataclass
class ReplyExecutionLedger:
    max_actions: int = 4
    actions: list[SentAction] = field(default_factory=list)
    skipped: bool = False
    skip_reason: str | None = None

    def ensure_can_send(self) -> None:
        if self.skipped:
            raise RuntimeError("本轮已经选择跳过，不能继续发送")
        if len(self.actions) >= self.max_actions:
            raise RuntimeError(f"本轮最多发送 {self.max_actions} 条消息")

    def record(self, action: SentAction) -> None:
        self.ensure_can_send()
        self.actions.append(action)

    def skip(self, reason: str) -> None:
        if self.actions:
            raise RuntimeError("本轮已经发送消息，不能再选择跳过")
        if self.skipped:
            raise RuntimeError("本轮已经选择跳过")
        self.skipped = True
        self.skip_reason = reason.strip()

    def result(self, partial_error: str | None = None) -> ReplyTurnResult:
        return ReplyTurnResult(
            actions=tuple(self.actions),
            skipped=self.skipped,
            partial_error=partial_error,
        )


@dataclass
class ReplyRunContext:
    contact: str
    wechat: Any
    image_catalog: ImageCatalog
    messages: list[Any]
    ledger: ReplyExecutionLedger = field(default_factory=ReplyExecutionLedger)
