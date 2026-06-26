from typing import Dict, List

from src.chat_client.wechat.client import WeChat
from src.agent.factory import ModelFactory, ExtractMessage
from src.agent import emojis_agent, extract_agent, extract_speaking, emojis2text, text_message
from openai.types.responses import EasyInputMessageParam, ResponseInputTextParam


class workflow:
    def __init__(self) -> None:
        self.wechat = WeChat("微信")
        self.model_factory = ModelFactory()
        self.image_agent = emojis_agent
        self.extract_agent = extract_agent

    async def init_conservation(self, obj: str) -> dict | None:
        print(f"当前会话 '{obj}' 正在初始化...")
        message_list_raw = self.wechat.get_message_list(obj)
        image_path = self.wechat.get_message_image(obj)
        extract_result = await extract_speaking(message_list_raw, image_path)
        merged_messages = self._merge_consecutive_messages(extract_result.items)
        final_messages = self._build_sdk_message(merged_messages)
        self.wechat.conservation_instance[obj] = final_messages

    async def updata_conservation(self, obj: str, updata_message: List[EasyInputMessageParam]) -> None:
        if self.wechat.conservation_instance.get(obj, None) is None:
            await self.init_conservation(obj)
        
        self.wechat.conservation_instance[obj].extend(updata_message)

    def _build_sdk_message(self, extract_result: List[ExtractMessage]) -> List[EasyInputMessageParam]:
        """构建原生 OpenAI 格式的消息列表"""
        input_message = []
        for msg in extract_result:
            role = msg.role
            text = msg.content[0]['text']
            input_message.append(EasyInputMessageParam(
                role=role,
                content=[ResponseInputTextParam(type="input_text", text=text)]
            ))
        return input_message
        
    @staticmethod
    def _merge_consecutive_messages(messages: List[ExtractMessage], separator: str = "\n") -> List[ExtractMessage]:
        """合并连续相同 role 的消息，保证列表中 role 严格交替出现。"""
        if not messages:
            return []

        merged = []
        for msg in messages:
            if merged and merged[-1].role == msg.role:
                merged[-1].content[0]["text"] += separator + msg.content[0]["text"]
            else:
                merged.append(msg)
        
        return merged
