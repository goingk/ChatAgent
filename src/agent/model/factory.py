import src.agent.config.settings as settings
from langchain.chat_models import init_chat_model


class ModelFactory:
    def __init__(self):
        self.default_model = self._get_qwen()
        self.qwen = self._get_qwen()
    
    def _get_qwen(self):
        model = init_chat_model(
            model=settings.QWEN_MODEL,
            api_key=settings.QWEN_API_KEY,
            base_url=settings.QWEN_BASE_URL,
            temperature=settings.TEMPERATURE,
            extra_body=settings.EXTRA_BODY,
        )
        return model   