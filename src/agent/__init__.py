import base64
import os
from typing import List, Literal
from pydantic import BaseModel
from agents import Agent, Runner, RunResult
from agents.items import TResponseInputItem
from openai.types.responses import EasyInputMessageParam, ResponseInputMessageContentListParam, ResponseInputTextParam, ResponseInputImageParam

from src.agent.model.factory import ModelFactory
from src.agent.config import settings as agent_settings


MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


class ExtractOutput(BaseModel):
    """Structured output for the extract_agent — a list of extracted strings."""
    items: list[str]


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
    output_type=ExtractOutput,
)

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


async def extract_speaking(image_path: str | None = None) -> List[str]:
    """Extract speaker content from chat screenshot.

    NOTE: Uses emojis_agent (not extract_agent). This preserves the original
    behavior from the LangChain version.
    """
    if image_path is None:
        print("未找到图片，无法解析")
        return []

    b64, mime = _load_image(image_path)
    msg = vision_message("抽取对方的发言", b64, mime)
    result = await Runner.run(extract_agent, [msg])
    return result.final_output


async def emojis2text(image_path: str | None = None) -> str:
    """Interpret an emoji/sticker image and return its meaning as text."""
    if image_path is None:
        print("未找到图片，无法解析")
        return ""

    b64, mime = _load_image(image_path)
    msg = vision_message("分析这个表情包", b64, mime)
    result = await Runner.run(emojis_agent, [msg])
    return result.final_output
