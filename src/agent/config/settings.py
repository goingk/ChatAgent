import os
import json

QWEN_API_KEY = os.getenv("QWEN_API_KEY")
QWEN_BASE_URL = os.getenv("QWEN_BASE_URL")
QWEN_MODEL = os.getenv("QWEN_MODEL", "openai:qwen3.7-plus")
TEMPERATURE = float(os.getenv("TEMPERATURE", 1.0))

extra_body_path = os.path.join(os.path.dirname(__file__), "extra_body.json")
with open(extra_body_path, "r") as f:
    EXTRA_BODY = json.load(f)