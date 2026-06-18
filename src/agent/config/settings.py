import os
import json
from agents.model_settings import ModelSettings
from openai.types import Reasoning

QWEN_API_KEY = os.getenv("QWEN_API_KEY")
QWEN_BASE_URL = os.getenv("QWEN_BASE_URL")

CHAT_MODEL = os.getenv("CHAT_MODEL", "qwen3.7-plus")
CHAT_TEMPERATURE = float(os.getenv("TEMPERATURE", 1.0))

IMAGE_MODEL = os.getenv("IMAGE_MODEL", "qwen3.7-plus")
IMAGE_TEMPERATURE = float(os.getenv("IMAGE_TEMPERATURE", 1.0))

with open("src/agent/prompt/emojis.md", "r", encoding="utf-8") as f:
    EMOJIS_PROMPT = f.read()
with open("src/agent/prompt/extract.md", "r", encoding="utf-8") as f:
    EXTRACT_PROMPT = f.read()

extra_body_path = os.path.join(os.path.dirname(__file__), "extra_body.json")
with open(extra_body_path, "r") as f:
    EXTRA_BODY = json.load(f)

emojis_settings_body = ModelSettings(
    temperature=IMAGE_TEMPERATURE,
    reasoning=Reasoning(effort="none"),
)

extract_settings_body = ModelSettings(
    temperature=IMAGE_TEMPERATURE,
    reasoning=Reasoning(effort="none"),
)