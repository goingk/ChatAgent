from openai import AsyncOpenAI
from agents import OpenAIResponsesModel
import src.agent.config.settings as agent_settings


class ModelFactory:
    def __init__(self):
        self.qwen_client = AsyncOpenAI(
            api_key=agent_settings.QWEN_API_KEY,
            base_url=agent_settings.QWEN_BASE_URL,
        )
        self.chat_model = self._get_chat_model()
        self.image_model = self._get_image_model()

    def _get_chat_model(self):
        return OpenAIResponsesModel(
            model=agent_settings.CHAT_MODEL,
            openai_client=self.qwen_client,
        )

    def _get_image_model(self):
        return OpenAIResponsesModel(
            model=agent_settings.IMAGE_MODEL,
            openai_client=self.qwen_client,
        )
