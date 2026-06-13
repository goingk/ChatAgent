from src.chat_client.wechat.client import WeChat
from src.agent.model.factory import ModelFactory
from src.agent import emojis_agent, extract_agent, extract_speaking, emojis2text
from typing import Dict, List

class manager:
    def __init__(self) -> None:
        self.wechat = WeChat("微信")
        self.model_factory = ModelFactory()
        self.image_agent = emojis_agent
        self.extract_agent = extract_agent

    def init_conservation(self, obj: str) -> dict | None:
        print(f"当前会话 '{obj}' 正在初始化...")
        message_list_analyzed = []
        message_list_raw = self.wechat.get_message_list(obj)
        image_path = self.wechat.get_message_image(obj)
        partition_result = extract_speaking(image_path)
        for content in message_list_raw:
            content = emojis2text(content) if content.endswith(".png") else content
            message_list_analyzed.append(content)
        sharegpt_message = self.build_sharegpt_message(message_list_analyzed, partition_result)
        self.wechat.conservation_instance[obj] = sharegpt_message

    def updata_conservation(self, obj: str, updata_message: List[dict]):
        if self.wechat.conservation_instance.get(obj, None) is None:
            self.init_conservation(obj)
        
        self.wechat.conservation_instance[obj].get("messages", []).extend(updata_message)

    @staticmethod
    def build_sharegpt_message(message_list: List[str], speaker_partition) -> dict:
        pass

    @staticmethod
    def _merge_consecutive_messages(messages: List[Dict], separator: str = "\n") -> List[Dict]:
        """合并连续相同 role 的消息，保证列表中 role 严格交替出现。"""
        if not messages:
            return []

        merged = []
        for msg in messages:
            if merged and merged[-1]["role"] == msg["role"]:
                merged[-1]["content"] += separator + msg["content"]
            else:
                merged.append({"role": msg["role"], "content": msg["content"]})
        
        return merged
