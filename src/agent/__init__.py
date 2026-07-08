import base64
import os
from typing import List, Literal
from agents import Agent, Runner
from agents.items import TResponseInputItem
from openai.types.responses import EasyInputMessageParam, ResponseInputTextParam, ResponseInputImageParam

from src.agent.factory import ModelFactory, ExtractOutput, ExtractMessage
from src.agent.config import settings as agent_settings
from src.agent.reply import ReplyAgentExecutor


MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}

model_factory = ModelFactory()

emojis_agent = Agent(
    name="emojis_agent",
    instructions=agent_settings.EMOJIS_PROMPT,
    model=model_factory.image_model,
    model_settings=agent_settings.emojis_settings_body,
)

extract_agent = Agent(
    name="extract_agent",
    instructions=agent_settings.EXTRACT_PROMPT,
    model=model_factory.image_model,
    model_settings=agent_settings.extract_settings_body,
    output_type=ExtractOutput,
)

reply_executor = ReplyAgentExecutor(
    model=model_factory.chat_model,
    base_settings=agent_settings.reply_settings_body,
    planner_prompt=agent_settings.PLANNER_PROMPT,
    text_prompt=agent_settings.REPLY_PROMPT,
    image_prompt=agent_settings.IMAGE_REPLY_PROMPT,
)
text_agent = reply_executor.text_agent
image_reply_agent = reply_executor.image_agent
planner_agent = reply_executor.planner_agent
# Backward-compatible public name for callers that imported reply_agent.
reply_agent = text_agent

def _load_image(image_path: str) -> tuple[str, str]:
    """Return (base64_string, mime_type) for an image file."""
    ext = os.path.splitext(image_path)[1].lower()
    mime = MIME_MAP.get(ext, "image/png")
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    return b64, mime

def vision_message(text: str, image_b64: str, mime: str = "image/png", role: Literal["user", "assistant"] = "user") -> TResponseInputItem:
    """Build an OpenAI-format multimodal user message."""
    return EasyInputMessageParam(
        role=role,
        content=[
            ResponseInputTextParam(type="input_text", text=text),
            ResponseInputImageParam(type="input_image", image_url=f"data:{mime};base64,{image_b64}", detail="auto"),
        ],
    )

def text_message(text: str, role: Literal["user", "assistant"] = "user") -> TResponseInputItem:
    """Build an OpenAI-format text-only user message."""
    return EasyInputMessageParam(
        role=role,
        content=[ResponseInputTextParam(type="input_text", text=text)],
    )

async def extract_speaking(raw_msg_list:list, image_path: str | None) -> ExtractOutput:
    """Extract speaker content from chat screenshot.

    The UI component cannot expose the sender, so the screenshot is used to
    classify left-side bubbles as ``user`` and right-side bubbles as
    ``assistant``.
    """
    if image_path is None:
        print("未找到图片，无法解析")
        return ExtractOutput(items=[])

    try:
        b64, mime = _load_image(image_path)
        msg = vision_message(f"请结合截图识别每条消息的说话方。组件读取到的无角色消息列表：\n{raw_msg_list}", b64, mime)
        result = await Runner.run(extract_agent, [msg])
        # os.remove(image_path)
    except Exception as e:
        print(f"处理图片时出错: {e}")
        return ExtractOutput(items=[])
    return result.final_output

async def emojis2text(image_path: str | None = None) -> str:
    """Interpret an emoji/sticker image and return its meaning as text."""
    if image_path is None:
        print("未找到图片，无法解析")
        return ""

    try:
        b64, mime = _load_image(image_path)
        msg = vision_message("分析这个表情包", b64, mime)
        result = await Runner.run(emojis_agent, [msg])
    except Exception as e:
        print(f"处理图片时出错: {e}")
        return ""
    return result.final_output
