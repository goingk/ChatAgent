"""Types shared by reply agents and polling coordination."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.conversation_config import ConversationContext
from src.image_catalog import ImageCatalog
from src.prompt_loader import PromptBundle


TaskSequence = Literal["standalone", "opening", "follow_up", "closing"]


class TextReplyTask(BaseModel):
    """Strict contract from the planner to the text specialist."""

    model_config = ConfigDict(extra="forbid")

    objective: str = Field(min_length=1, description="该条文字要完成的单一目的")
    tone: str = Field(min_length=1, description="结合关系和上下文的语气要求")
    sequence: TaskSequence = Field(description="该条消息在本轮动作序列中的位置")
    must_cover: list[str] = Field(description="必须回应的要点；没有时传空列表")
    must_avoid: list[str] = Field(description="必须避免的内容；没有时传空列表")


class ImageReplyTask(BaseModel):
    """Strict contract from the planner to the image specialist."""

    model_config = ConfigDict(extra="forbid")

    objective: str = Field(min_length=1, description="该图片要完成的单一目的")
    emotion: str = Field(min_length=1, description="图片应传达的情绪")
    sequence: TaskSequence = Field(description="该图片在本轮动作序列中的位置")
    selection_hints: list[str] = Field(description="选图线索；没有时传空列表")
    must_avoid: list[str] = Field(description="必须避开的图片内容；没有时传空列表")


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
    conversation: ConversationContext
    prompts: PromptBundle
    ledger: ReplyExecutionLedger = field(default_factory=ReplyExecutionLedger)
