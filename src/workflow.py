from src.agent.config import settings as agent_settings
from src.chat_client.config import settings as chat_settings
from src.chat_client.wechat.client import WeChat
from src.agent.model.factory import ModelFactory

class Workflow:
    def __init__(self) -> None:
        self.wechat = WeChat("微信")
        self.model_factory = ModelFactory()
        self.image_agent = self.model_factory.image_model
        self.chat_agent = self.model_factory.chat_model

    