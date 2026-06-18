from typing import Dict, List, Any

from src.chat_client.wechat.client import WeChat
from src.agent.factory.model import ModelFactory
from src.agent import emojis_agent, extract_agent, extract_speaking, emojis2text, text_message
from src.chat_client.config import settings as client_settings


class workflow:
    def __init__(self) -> None:
        self.wechat = WeChat("微信")
        self.model_factory = ModelFactory()
        self.image_agent = emojis_agent
        self.extract_agent = extract_agent

    async def init_conservation(self, obj: str) -> dict | None:
        print(f"当前会话 '{obj}' 正在初始化...")
        message_list_analyzed = []
        message_list_raw = self.wechat.get_message_list(obj)
        image_path = self.wechat.get_message_image(obj)
        partition_result = await extract_speaking(image_path)
        print(f"原始消息列表: {message_list_raw}")
        print(f"分割结果: {partition_result}")
        prefix = client_settings.CONSERVATION_BASE_DIR + '/' + self.wechat.obj_pinyin + '/'
        for content in message_list_raw:
            content = await emojis2text(prefix+content) if content.endswith(".png") else content
            message_list_analyzed.append(content)

        input_messages = self.build_init_input_message(message_list_analyzed, partition_result.items)
        self.wechat.conservation_instance[obj] = input_messages

    async def updata_conservation(self, obj: str, updata_message: List[dict]):
        if self.wechat.conservation_instance.get(obj, None) is None:
            await self.init_conservation(obj)
        
        self.wechat.conservation_instance[obj].extend(updata_message)

    def build_init_input_message(self, message_list: List[str], speaker_partition: List[str]) -> List[Dict[str, Any]]:
        """构建符合 OpenAI 格式的消息列表，包含文本和图片内容。"""
        input_messages = []
        for msg in message_list:
            if msg in speaker_partition:
                input_messages.append(text_message(msg))
            else:
                input_messages.append(text_message(msg, role="assistant"))
        print(input_messages)
        return self._merge_consecutive_messages(input_messages)

    @staticmethod
    def _merge_consecutive_messages(messages: List[Dict], separator: str = "\n") -> List[Dict]:
        """合并连续相同 role 的消息，保证列表中 role 严格交替出现。"""
        if not messages:
            return []

        merged = []
        for msg in messages:
            if merged and merged[-1]["role"] == msg["role"]:
                merged[-1]["content"][0]["text"] += separator + msg["content"][0]["text"]
            else:
                merged.append(msg)
        
        return merged
