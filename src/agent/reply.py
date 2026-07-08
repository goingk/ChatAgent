"""Agent graph that plans and executes WeChat reply tools."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from typing import Any

from agents import Agent, RunContextWrapper, Runner, function_tool
from agents.model_settings import ModelSettings

from src.conversation_config import ConversationContext
from src.prompt_loader import PromptBundle
from src.reply_types import (
    ImageReplyTask,
    ReplyRunContext,
    ReplyTurnResult,
    SentAction,
    TextReplyTask,
)


def _field(value: Any, name: str, default: Any = None) -> Any:
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _message_text(message: Any) -> str:
    content = _field(message, "content", "")
    if isinstance(content, str):
        return content
    texts: list[str] = []
    if isinstance(content, Sequence):
        for part in content:
            text = _field(part, "text", None)
            if text is not None:
                texts.append(str(text))
    return "\n".join(texts)


def _conversation_text(messages: Sequence[Any]) -> str:
    lines = []
    for message in messages:
        role = str(_field(message, "role", "unknown"))
        lines.append(f"{role}: {_message_text(message)}")
    return "\n".join(lines)


def _identity_text(context: ReplyRunContext) -> str:
    return json.dumps(
        context.conversation.prompt_payload(), ensure_ascii=False, indent=2
    )


def _completed_actions_text(context: ReplyRunContext) -> str:
    if not context.ledger.actions:
        return "（尚未执行发送动作）"
    lines = []
    for index, action in enumerate(context.ledger.actions, start=1):
        lines.append(f"{index}. {action.kind}: {action.history_text}")
    return "\n".join(lines)


def _runtime_sections(context: ReplyRunContext, *, include_history: bool) -> str:
    sections = [
        "# 本轮双方画像与关系配置\n" + _identity_text(context),
        "# 本轮已完成发送动作\n" + _completed_actions_text(context),
    ]
    if include_history:
        sections.append("# 本轮完整聊天上下文\n" + _conversation_text(context.messages))
    return "\n\n".join(sections)


@function_tool
async def send_text(ctx: RunContextWrapper[ReplyRunContext], text: str) -> str:
    """Send one text message to the active WeChat contact.

    Args:
        text: The exact text that the contact should receive.
    """
    content = text.strip()
    if not content:
        raise ValueError("不能发送空文字")
    runtime = ctx.context
    runtime.ledger.ensure_can_send()
    if runtime.wechat.send_text(runtime.contact, content) is not True:
        raise RuntimeError("微信文字发送失败")
    runtime.ledger.record(
        SentAction(kind="text", history_text=content, raw_echo=content)
    )
    return "文字已发送"


@function_tool
async def list_images(ctx: RunContextWrapper[ReplyRunContext], page: int) -> str:
    """List one page of globally available images and their descriptions.

    Args:
        page: One-based page number. Each page contains at most 20 images.
    """
    result = ctx.context.image_catalog.list_page(page=page, page_size=20)
    return json.dumps(result, ensure_ascii=False)


@function_tool
async def send_image(ctx: RunContextWrapper[ReplyRunContext], image_id: str) -> str:
    """Send one catalog image to the active WeChat contact.

    Args:
        image_id: An exact image ID returned by list_images.
    """
    runtime = ctx.context
    runtime.ledger.ensure_can_send()
    image = runtime.image_catalog.resolve(image_id)
    if runtime.wechat.send_image(runtime.contact, image.path) is not True:
        raise RuntimeError("微信图片发送失败")
    runtime.ledger.record(
        SentAction(
            kind="image",
            history_text=f"[发送图片：{image.description}]",
            raw_echo="[图片]",
            image_id=image.image_id,
        )
    )
    return "图片已发送"


@function_tool
async def skip_reply(ctx: RunContextWrapper[ReplyRunContext], reason: str) -> str:
    """Consume the incoming turn without sending a reply.

    Args:
        reason: A short internal reason why no reply is appropriate.
    """
    ctx.context.ledger.skip(reason)
    return "本轮已明确跳过"


class ReplyAgentExecutor:
    """Own the planner/specialist graph and expose one transactional turn API."""

    def __init__(
        self,
        *,
        model: Any,
        base_settings: ModelSettings,
    ) -> None:
        text_settings = dataclasses.replace(
            base_settings, tool_choice="required", parallel_tool_calls=False
        )
        image_settings = dataclasses.replace(
            base_settings, tool_choice="required", parallel_tool_calls=False
        )
        planner_settings = dataclasses.replace(
            base_settings, tool_choice="auto", parallel_tool_calls=False
        )

        def text_instructions(
            ctx: RunContextWrapper[ReplyRunContext], _agent: Agent[Any]
        ) -> str:
            return ctx.context.prompts.reply + "\n\n" + _runtime_sections(
                ctx.context, include_history=True
            )

        def image_instructions(
            ctx: RunContextWrapper[ReplyRunContext], _agent: Agent[Any]
        ) -> str:
            return ctx.context.prompts.image_reply + "\n\n" + _runtime_sections(
                ctx.context, include_history=True
            )

        def planner_instructions(
            ctx: RunContextWrapper[ReplyRunContext], _agent: Agent[Any]
        ) -> str:
            return ctx.context.prompts.planner + "\n\n" + _runtime_sections(
                ctx.context, include_history=False
            )

        self.text_agent = Agent[ReplyRunContext](
            name="text_agent",
            instructions=text_instructions,
            model=model,
            model_settings=text_settings,
            tools=[send_text],
            tool_use_behavior="stop_on_first_tool",
        )
        self.image_agent = Agent[ReplyRunContext](
            name="image_agent",
            instructions=image_instructions,
            model=model,
            model_settings=image_settings,
            tools=[list_images, send_image],
            tool_use_behavior={"stop_at_tool_names": ["send_image"]},
            reset_tool_choice=False,
        )

        text_agent_tool = self.text_agent.as_tool(
            tool_name="text_reply",
            tool_description="生成并发送一条自然的微信文字回复",
            max_turns=2,
            parameters=TextReplyTask,
        )
        image_agent_tool = self.image_agent.as_tool(
            tool_name="image_reply",
            tool_description="浏览全局图库并发送一张合适的图片",
            max_turns=8,
            parameters=ImageReplyTask,
        )
        self.planner_agent = Agent[ReplyRunContext](
            name="planner_agent",
            instructions=planner_instructions,
            model=model,
            model_settings=planner_settings,
            tools=[text_agent_tool, image_agent_tool, skip_reply],
        )

    async def execute(
        self,
        *,
        contact: str,
        wechat: Any,
        image_catalog: Any,
        messages: Sequence[Any],
        conversation: ConversationContext,
        prompts: PromptBundle,
    ) -> ReplyTurnResult:
        context = ReplyRunContext(
            contact=contact,
            wechat=wechat,
            image_catalog=image_catalog,
            messages=list(messages),
            conversation=conversation,
            prompts=prompts,
        )
        try:
            await Runner.run(
                self.planner_agent,
                list(messages),
                context=context,
                max_turns=12,
            )
        except Exception as exc:
            if context.ledger.actions or context.ledger.skipped:
                return context.ledger.result(partial_error=str(exc))
            raise

        result = context.ledger.result()
        if not result.actions and not result.skipped:
            raise RuntimeError("规划 Agent 未发送消息，也未显式跳过")
        return result
