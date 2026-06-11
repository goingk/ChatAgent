import src.agent.config.settings as settings
from langchain.chat_models import init_chat_model


class ModelFactory:
    def __init__(self):
        self.chat_model = self._get_chat_model()
        self.image_model = self._get_image_model()
    
    def _get_chat_model(self):
        model = init_chat_model(
            model=settings.CHAT_MODEL,
            api_key=settings.QWEN_API_KEY,
            base_url=settings.QWEN_BASE_URL,
            temperature=settings.CHAT_TEMPERATURE,
            extra_body=settings.EXTRA_BODY,
        )
        return model   
    
    def _get_image_model(self):
        model = init_chat_model(
            model=settings.IMAGE_MODEL,
            api_key=settings.QWEN_API_KEY,
            base_url=settings.QWEN_BASE_URL,
            temperature=settings.IMAGE_TEMPERATURE,
        )
        return model