from __future__ import annotations

import asyncio
from typing import List, Sequence

from agents import Runner
from openai.types.responses import EasyInputMessageParam, ResponseInputTextParam

from src.agent import (
    emojis_agent,
    extract_agent,
    extract_speaking,
    model_factory,
    reply_agent,
)
from src.agent.factory import ExtractMessage
from src.auto_reply import AutoReplyCoordinator
from src.chat_client.wechat.client import WeChat


class Workflow:
    def __init__(self, wechat: WeChat | None = None) -> None:
        self.wechat = wechat or WeChat("微信")
        # Keep the attributes exposed by the original workflow class.
        self.model_factory = model_factory
        self.image_agent = emojis_agent
        self.extract_agent = extract_agent
        self.auto_reply_coordinator: AutoReplyCoordinator | None = None

    async def _read_conversation(
        self, obj: str, raw_messages: Sequence[str] | None = None
    ) -> List[EasyInputMessageParam]:
        raw = list(raw_messages) if raw_messages is not None else self.wechat.get_message_list(obj)
        extract_result = None
        for attempt in range(2):
            image_path = self.wechat.get_message_image(obj)
            extract_result = await extract_speaking(raw, image_path)
            if extract_result is not None and extract_result.items:
                break
            if attempt == 0:
                print("初始化视觉识别未返回对话，0.5 秒后重试一次...")
                await asyncio.sleep(0.5)

        if extract_result is None or not extract_result.items:
            return []
        merged_messages = self._merge_consecutive_messages(extract_result.items)
        final_messages = self._build_sdk_message(merged_messages)
        self.wechat.conservation_instance[obj] = final_messages
        return final_messages

    async def init_conservation(self, obj: str) -> None:
        """Initialize visible conversation history (kept for API compatibility)."""
        print(f"当前会话 '{obj}' 正在初始化...")
        await self._read_conversation(obj)

    async def update_conversation(
        self, obj: str, update_messages: List[EasyInputMessageParam]
    ) -> None:
        if self.wechat.conservation_instance.get(obj) is None:
            await self.init_conservation(obj)
        self.wechat.conservation_instance[obj].extend(update_messages)

    async def updata_conservation(
        self, obj: str, updata_message: List[EasyInputMessageParam]
    ) -> None:
        """Backward-compatible alias for the original misspelled method."""
        await self.update_conversation(obj, updata_message)

    async def _generate_reply(self, messages: Sequence[EasyInputMessageParam]) -> str:
        result = await Runner.run(reply_agent, list(messages))
        return str(result.final_output or "")

    async def auto_reply(
        self,
        obj: str,
        *,
        interval: float = 3.0,
        reply_existing: bool = False,
        once: bool = False,
    ) -> None:
        """Automatically reply to one WeChat conversation.

        Sender roles are inferred from one initial message-area screenshot.
        Later component deltas are user turns; sent replies are assistant turns.
        """
        coordinator = AutoReplyCoordinator(
            # Polling reads component text/placeholders only. The expensive
            # message-area screenshot and visual model are used by this
            # initializer exactly once.
            read_raw=lambda: self.wechat.get_message_list(obj, capture_media=False),
            read_initial_messages=lambda raw: self._read_conversation(obj, raw),
            generate_reply=self._generate_reply,
            send_reply=lambda text: self.wechat.send_text(obj, text),
        )
        self.auto_reply_coordinator = coordinator
        sent = await coordinator.initialize(reply_existing=reply_existing)
        self.wechat.conservation_instance[obj] = list(coordinator.messages)
        if coordinator.initialization_degraded:
            print(
                "警告：初始化视觉识别失败，已用说话人未知的组件历史建立基线；"
                "自动回复将继续监听后续新消息。"
            )
        if sent:
            print(f"已自动回复 '{obj}': {sent}")
        if once:
            return

        print(f"正在监听 '{obj}'，轮询间隔 {interval:g} 秒。按 Ctrl+C 停止。")

        def report_error(exc: Exception) -> None:
            print(f"自动回复本轮失败，将继续重试: {exc}")

        def report_reply(text: str) -> None:
            self.wechat.conservation_instance[obj] = list(coordinator.messages)
            print(f"已自动回复 '{obj}': {text}")

        await coordinator.run_forever(
            interval=interval,
            on_error=report_error,
            on_reply=report_reply,
        )

    def _build_sdk_message(
        self, extract_result: List[ExtractMessage]
    ) -> List[EasyInputMessageParam]:
        input_messages: List[EasyInputMessageParam] = []
        for message in extract_result:
            text = message.content[0]["text"]
            input_messages.append(
                EasyInputMessageParam(
                    role=message.role,
                    content=[ResponseInputTextParam(type="input_text", text=text)],
                )
            )
        return input_messages

    @staticmethod
    def _merge_consecutive_messages(
        messages: List[ExtractMessage], separator: str = "\n"
    ) -> List[ExtractMessage]:
        """Merge adjacent bubbles from the same side into one chat turn."""
        merged: List[ExtractMessage] = []
        for message in messages:
            message_copy = message.model_copy(deep=True)
            if merged and merged[-1].role == message_copy.role:
                merged[-1].content[0]["text"] += separator + message_copy.content[0]["text"]
            else:
                merged.append(message_copy)
        return merged


# Preserve the project's original lowercase public API.
workflow = Workflow
