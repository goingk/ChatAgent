from __future__ import annotations

import asyncio
from pathlib import Path
from typing import List, Sequence

from openai.types.responses import EasyInputMessageParam, ResponseInputTextParam

from src.agent import (
    emojis_agent,
    emojis2text,
    extract_agent,
    extract_speaking,
    model_factory,
    reply_executor,
)
from src.agent.factory import ExtractMessage
from src.agent.config import settings as agent_settings
from src.auto_reply import AutoReplyCoordinator
from src.chat_client.config.settings import CONSERVATION_BASE_DIR
from src.chat_client.wechat.client import WeChat
from src.conversation_config import (
    ConversationConfigProvider,
    ConversationContext,
    resolve_conversation_config_path,
)
from src.image_catalog import ImageCatalog
from src.logging_config import get_logger
from src.prompt_loader import PromptBundle, PromptBundleProvider
from src.reply_types import ReplyTurnResult

logger = get_logger(__name__)


class Workflow:
    def __init__(
        self,
        wechat: WeChat | None = None,
        image_catalog: ImageCatalog | None = None,
        conversation_config_path: str | Path | None = None,
        conversation_config_provider: ConversationConfigProvider | None = None,
        prompt_bundle_provider: PromptBundleProvider | None = None,
    ) -> None:
        if conversation_config_path is not None and conversation_config_provider is not None:
            raise ValueError(
                "conversation_config_path 与 conversation_config_provider 不能同时传入"
            )
        self.wechat = wechat or WeChat("微信")
        # Keep the attributes exposed by the original workflow class.
        self.model_factory = model_factory
        self.image_agent = emojis_agent
        self.extract_agent = extract_agent
        self.reply_executor = reply_executor
        self.image_catalog = image_catalog or ImageCatalog(CONSERVATION_BASE_DIR)
        config_path = resolve_conversation_config_path(conversation_config_path)
        self.conversation_config_provider = (
            conversation_config_provider or ConversationConfigProvider(config_path)
        )
        self.prompt_bundle_provider = prompt_bundle_provider or PromptBundleProvider(
            agent_settings.PROMPT_DIR
        )
        self.auto_reply_coordinator: AutoReplyCoordinator | None = None

    def _resolve_reply_snapshot(
        self, obj: str
    ) -> tuple[ConversationContext, PromptBundle]:
        conversation = self.conversation_config_provider.resolve(obj)
        prompts = self.prompt_bundle_provider.load(conversation.relationship.kind)
        return conversation, prompts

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
                logger.info("初始化视觉识别未返回对话，0.5 秒后重试一次...")
                await asyncio.sleep(0.5)

        if extract_result is None or not extract_result.items:
            return []
        merged_messages = self._merge_consecutive_messages(extract_result.items)
        final_messages = self._build_sdk_message(merged_messages)
        self.wechat.conservation_instance[obj] = final_messages
        return final_messages

    async def init_conservation(self, obj: str) -> None:
        """Initialize visible conversation history (kept for API compatibility)."""
        logger.info(f"当前会话 '{obj}' 正在初始化...")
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

    async def _execute_reply_turn(
        self, obj: str, messages: Sequence[EasyInputMessageParam]
    ) -> ReplyTurnResult:
        conversation, prompts = self._resolve_reply_snapshot(obj)
        return await self.reply_executor.execute(
            contact=obj,
            wechat=self.wechat,
            image_catalog=self.image_catalog,
            messages=messages,
            conversation=conversation,
            prompts=prompts,
        )

    async def _enrich_incoming_images(
        self, obj: str, incoming: Sequence[str]
    ) -> Sequence[str]:
        """Capture and describe only image bubbles in the current delta."""
        if "[图片]" not in incoming:
            return list(incoming)

        rich_messages = self.wechat.get_message_list(obj, capture_media=True)
        if len(rich_messages) < len(incoming):
            return [
                "[图片：暂时无法识别]" if item == "[图片]" else item
                for item in incoming
            ]

        rich_tail = rich_messages[-len(incoming) :]
        enriched: list[str] = []
        conversation_dir = Path(self.image_catalog.base_dir) / self.wechat.obj_pinyin
        descriptions: dict[str, str | None] = {}
        # A media-rich read captures every visible image bubble. Register all
        # saved files now so saving and semantic indexing stay one pipeline;
        # already-described hashes return without another model call.
        for rich in rich_messages:
            image_path = conversation_dir / rich
            if rich == "[图片]" or not image_path.is_file():
                continue
            try:
                descriptions[rich] = await self.image_catalog.describe_image(
                    image_path, emojis2text
                )
            except Exception as exc:
                logger.error(f"新图片说明生成失败 {image_path}: {exc}")
                descriptions[rich] = None

        for lightweight, rich in zip(incoming, rich_tail):
            if lightweight != "[图片]":
                enriched.append(lightweight)
                continue
            if not rich or rich == "[图片]":
                enriched.append("[图片：暂时无法识别]")
                continue
            description = descriptions.get(rich)
            enriched.append(
                f"[图片：{description}]" if description else "[图片：暂时无法识别]"
            )
        return enriched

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
        # Validate identity and relationship prompts before scanning media or
        # beginning to listen. Every actual reply resolves a fresh snapshot.
        self._resolve_reply_snapshot(obj)
        logger.info("正在扫描全局图片库并补全缺失说明...")
        completed, failed = await self.image_catalog.backfill(emojis2text)
        logger.info(f"图片库准备完成：新增说明 {completed} 张，失败 {failed} 张。")

        coordinator = AutoReplyCoordinator(
            # Polling reads component text/placeholders only. The expensive
            # message-area screenshot and visual model are used by this
            # initializer exactly once.
            read_raw=lambda: self.wechat.get_message_list(obj, capture_media=False),
            read_initial_messages=lambda raw: self._read_conversation(obj, raw),
            enrich_incoming=lambda incoming: self._enrich_incoming_images(obj, incoming),
            execute_turn=lambda messages: self._execute_reply_turn(obj, messages),
        )
        self.auto_reply_coordinator = coordinator
        sent = await coordinator.initialize(reply_existing=reply_existing)
        self.wechat.conservation_instance[obj] = list(coordinator.messages)
        if coordinator.initialization_degraded:
            logger.warning(
                "警告：初始化视觉识别失败，已用说话人未知的组件历史建立基线；"
                "自动回复将继续监听后续新消息。"
            )
        if sent:
            logger.info(f"自动回复 '{obj}'：{sent.summary}")
            if sent.partial_error:
                logger.warning(f"本轮只完成了部分动作: {sent.partial_error}")
        if once:
            return

        logger.info(f"正在监听 '{obj}'，轮询间隔 {interval:g} 秒。按 Ctrl+C 停止。")

        def report_error(exc: Exception) -> None:
            logger.error(f"自动回复本轮失败，将继续重试: {exc}")

        def report_reply(result: ReplyTurnResult) -> None:
            self.wechat.conservation_instance[obj] = list(coordinator.messages)
            logger.info(f"自动回复 '{obj}'：{result.summary}")
            if result.partial_error:
                logger.warning(f"本轮只完成了部分动作: {result.partial_error}")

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
