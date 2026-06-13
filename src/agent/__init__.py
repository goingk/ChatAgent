from src.agent.model.factory import ModelFactory
from langchain.agents import create_agent
from src.agent.config import settings as agent_settings
from typing import Dict, List, Tuple


model_factory = ModelFactory()
image_agent = create_agent(
    model=model_factory.chat_model,
    system_prompt = agent_settings.EMOJIS_PROMPT,
    )

def speaker_partition(image_path: str | None = None) -> Tuple[str, str]:
    pass

def emojis2text(image_path: str) -> str:
    pass

