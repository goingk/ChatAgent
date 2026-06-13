import base64
import os
from src.agent.model.factory import ModelFactory
from langchain.agents import create_agent
from langchain_core.messages import HumanMessage
from src.agent.config import settings as agent_settings
from typing import Dict, List, Tuple

MIME_MAP = {
    ".png": "image/png", ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".webp": "image/webp",
}


model_factory = ModelFactory()
emojis_agent = create_agent(
    model=model_factory.image_model,
    system_prompt = agent_settings.EMOJIS_PROMPT,
    )
extract_agent = create_agent(
    model=model_factory.image_model,
    system_prompt = agent_settings.EXTRACT_PROMPT,
    response_format = List[str]
    )

def extract_speaking(image_path: str | None = None) -> List[str]:
    if image_path is None:
        print("未找到图片，无法解析")
        return []
    ext = os.path.splitext(image_path)[1].lower()
    mime_type = MIME_MAP.get(ext, "image/png")
    with open(image_path, "rb") as f:
        image_base64 = base64.b64encode(f.read()).decode("utf-8")

    human_message = HumanMessage(
        content=[
            {"type": "text", "text": "分析这份截图"},
            {"type": "image", "base64": image_base64, "mime_type": mime_type,}
        ]
    )
    res = emojis_agent.invoke({"messages": [human_message]})
    return res["messages"][-1].content

def emojis2text(image_path: str | None = None) -> str:
    if image_path is None:
        print("未找到图片，无法解析")
        return ""
    ext = os.path.splitext(image_path)[1].lower()
    mime_type = MIME_MAP.get(ext, "image/png")
    with open(image_path, "rb") as f:
        image_base64 = base64.b64encode(f.read()).decode("utf-8")

    human_message = HumanMessage(
        content=[
            {"type": "text", "text": "分析这个表情包"},
            {"type": "image", "base64": image_base64, "mime_type": mime_type,}
        ]
    )
    res = emojis_agent.invoke({"messages": [human_message]})
    return res["messages"][-1].content

