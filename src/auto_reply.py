"""Token-efficient automatic reply coordination."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from src.reply_types import ReplyTurnResult, SentAction

__all__ = [
    "AutoReplyCoordinator",
    "RawDelta",
    "ReplyTurnResult",
    "SentAction",
    "SnapshotReadError",
    "appended_raw_messages",
    "text_message",
]


RawReader = Callable[[], Sequence[str]]
InitialMessageReader = Callable[[Sequence[str]], Awaitable[Sequence[Any]]]
IncomingEnricher = Callable[[Sequence[str]], Awaitable[Sequence[str]]]
TurnExecutor = Callable[[Sequence[Any]], Awaitable[ReplyTurnResult]]


class SnapshotReadError(RuntimeError):
    """Deprecated compatibility error for older callers."""


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _message_role(message: Any) -> str:
    return str(_field(message, "role", ""))


def text_message(role: Literal["user", "assistant"], text: str) -> dict[str, Any]:
    """Build a Responses API compatible text message."""
    return {
        "role": role,
        "content": [{"type": "input_text", "text": text}],
    }


@dataclass(frozen=True)
class RawDelta:
    messages: tuple[str, ...]
    snapshot: tuple[str, ...]


def appended_raw_messages(
    previous: Sequence[str], current: Sequence[str]
) -> RawDelta:
    """Extract appended items from two possibly truncated visible lists.

    WeChat only exposes the visible message sequence. When the viewport fills,
    older items disappear from its head. Matching the longest old suffix with
    the new prefix handles both ordinary appends and this head truncation.
    """
    old = tuple(previous)
    new = tuple(current)
    if old == new:
        return RawDelta((), old)
    if not new:
        # A transient empty list commonly appears while WeChat is repainting.
        return RawDelta((), old)
    if not old:
        return RawDelta(new, new)

    # The locally predicted outbound echo has not appeared in the UI yet.
    # Keep it in the snapshot, otherwise it would later be mistaken for a user
    # message.
    if len(new) < len(old) and old[: len(new)] == new:
        return RawDelta((), old)

    for overlap in range(min(len(old), len(new)), 0, -1):
        if old[-overlap:] == new[:overlap]:
            return RawDelta(new[overlap:], new)

    # If an entire viewport changed between polls there is no lossless diff.
    # The last component message is still the safest representation of the
    # latest incoming turn and avoids re-adding a full screen of old history.
    return RawDelta((new[-1],), new)


class AutoReplyCoordinator:
    """Use vision once for initialization, then consume component deltas.

    The WeChat component cannot identify message ownership. The initial reader
    uses one screenshot to establish role-labelled history. From then on, only
    newly appended component messages are treated as ``user``; known outbound
    replies are appended locally as ``assistant`` and included in the predicted
    raw snapshot so their UI echo cannot trigger the bot.
    """

    def __init__(
        self,
        *,
        read_raw: RawReader,
        read_initial_messages: InitialMessageReader,
        execute_turn: TurnExecutor,
        enrich_incoming: IncomingEnricher | None = None,
        max_history_messages: int = 40,
    ) -> None:
        if max_history_messages < 2:
            raise ValueError("max_history_messages 必须至少为 2")
        self._read_raw = read_raw
        self._read_initial_messages = read_initial_messages
        self._execute_reply_turn = execute_turn
        self._enrich_incoming = enrich_incoming
        self._max_history_messages = max_history_messages
        self._raw_snapshot: tuple[str, ...] | None = None
        self.messages: list[Any] = []
        self.initialization_degraded = False

    async def initialize(
        self, *, reply_existing: bool = False
    ) -> ReplyTurnResult | None:
        """Run the only visual extraction and capture the initial baseline."""
        raw = tuple(self._read_raw())
        messages = list(await self._read_initial_messages(raw)) if raw else []
        if raw and not messages:
            self.initialization_degraded = True
            unknown_history = "\n".join(raw)
            messages = [
                text_message(
                    "user",
                    "[初始化视觉识别失败；以下历史消息的说话人未知，仅供上下文参考]\n"
                    + unknown_history,
                )
            ]

        self._raw_snapshot = raw
        self.messages = self._trim(messages)
        if (
            reply_existing
            and not self.initialization_degraded
            and messages
            and _message_role(messages[-1]) == "user"
        ):
            return await self._execute_turn(self.messages, raw)
        return None

    async def check_once(self) -> ReplyTurnResult | None:
        """Read component text once without taking a screenshot."""
        if self._raw_snapshot is None:
            await self.initialize()
            return None

        raw = tuple(self._read_raw())
        delta = appended_raw_messages(self._raw_snapshot, raw)
        if not delta.messages:
            self._raw_snapshot = delta.snapshot
            return None

        incoming_items: Sequence[str] = delta.messages
        if self._enrich_incoming is not None:
            incoming_items = await self._enrich_incoming(incoming_items)
        incoming = "\n".join(item.strip() for item in incoming_items if item.strip())
        if not incoming:
            self._raw_snapshot = delta.snapshot
            return None

        history = self._trim([*self.messages, text_message("user", incoming)])
        return await self._execute_turn(history, delta.snapshot)

    async def _execute_turn(
        self, messages: list[Any], raw: tuple[str, ...]
    ) -> ReplyTurnResult:
        result = await self._execute_reply_turn(messages)
        if result.skipped and result.actions:
            raise RuntimeError("回复结果不能同时包含发送动作和跳过决定")
        if not result.actions and not result.skipped:
            raise RuntimeError("回复执行器未发送消息，也未显式跳过")

        history = list(messages)
        for action in result.actions:
            history.append(text_message("assistant", action.history_text))
        self._raw_snapshot = (*raw, *(action.raw_echo for action in result.actions))
        self.messages = self._trim(history)
        return result

    def _trim(self, messages: Sequence[Any]) -> list[Any]:
        return list(messages[-self._max_history_messages :])

    async def run_forever(
        self,
        *,
        interval: float = 3.0,
        stop_event: asyncio.Event | None = None,
        on_error: Callable[[Exception], None] | None = None,
        on_reply: Callable[[ReplyTurnResult], None] | None = None,
    ) -> None:
        if interval <= 0:
            raise ValueError("interval 必须大于 0")
        if self._raw_snapshot is None:
            await self.initialize()

        while stop_event is None or not stop_event.is_set():
            await asyncio.sleep(interval)
            try:
                result = await self.check_once()
                if result is not None and on_reply:
                    on_reply(result)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if on_error is None:
                    raise
                on_error(exc)
