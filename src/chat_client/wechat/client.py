import os
import uuid
import time
import re
import uiautomation as uia
from typing import Dict, List
from uiautomation import Control
from src.chat_client.base.client import base_client
from src.chat_client.wechat.dedup import ImageDedupManager
from src.chat_client.config.settings import CONSERVATION_BASE_DIR, MESSAGE_CLASS_MAP
from src.logging_config import get_logger
from openai.types.responses import EasyInputMessageParam

logger = get_logger(__name__)



class WeChat(base_client):
#------------------------------------- Private Methods -------------------------------------

    def _init_control(self):
        self._search_control(self.UiaAPI)
        necessary_controls = ["会话", "搜索", "导航", "最小化", "最大化"]
        if not all(control in self.current_control.keys() for control in necessary_controls):
            raise ValueError(f"未找到必要组件，请检查微信版本是否发生变化。必要组件包括: {necessary_controls}")
        try:
            self.session = self.UiaAPI.Control(Name="会话")
            self.search = self.UiaAPI.Control(Name="搜索")
            self.navigation = self.UiaAPI.Control(Name="导航")
            self.minimize_button = self.UiaAPI.Control(Name="最小化")
            self.maximize_button = self.UiaAPI.Control(Name="最大化")
            self.message = self.UiaAPI.Control(Name="消息") if "消息" in self.current_control.keys() else None
            self.history_button = self.UiaAPI.Control(Name="聊天记录") if "聊天记录" in self.current_control.keys() else None
            self.input_field = None
            
            self.image_dedup = ImageDedupManager(base_dir=CONSERVATION_BASE_DIR)
            self.conservation_instance: Dict[str, List[EasyInputMessageParam]] = {}

        except Exception as e:
            logger.error(f"未找到组件，错误原因: {e}")
            
    def _find_window(self):
        self._show()
        find_flag = False
        for c in self.session.GetChildren():
            # AutomationId 形如 session_item_xxx
            if self.obj == c.AutomationId.split('_')[-1]:
                logger.debug(f"当前会话栏存在: {self.obj}")
                self.search_control(self.UiaAPI)
                if "消息" not in self.current_control.keys() or self.obj not in self.current_control.keys():
                    c.Click()
                    logger.info(f"点击会话栏: {self.obj}")
                else:
                    logger.debug(f"当前已聚焦在: {self.obj}")
                find_flag = True
                break
            
        if not find_flag:
            logger.info(f"当前会话栏不存在: {self.obj}，正在搜索...")
            uia.SendKeys('{Ctrl}f', waitTime=0.5)
            uia.SendKeys(self.obj, waitTime=0.5)
            self.search_control(self.UiaAPI, deep_search=True)
            if "功能" in self.current_control.keys():
                obj_control = self.UiaAPI.Control(AutomationId=f'search_item_function_{self.obj}')
                obj_control.Click(waitTime=0.5)
            elif "最常使用" in self.current_control.keys():
                uia.SendKeys('{Enter}', waitTime=0.5)
            logger.info(f"搜索完成: {self.obj}")

        self.search_control(self.UiaAPI)
        message_controls = ["消息", "聊天记录"]
        if not all(control in self.current_control.keys() for control in message_controls):
            raise ValueError(f"未找到必要组件，请检查微信版本是否发生变化。必要组件包括: {message_controls}")
        else:
            self.message = self.UiaAPI.Control(Name="消息")
            self.history_button = self.UiaAPI.Control(Name="聊天记录")
            self.input_field = self.UiaAPI.EditControl(AutomationId="chat_input_field")
    
    def _init_obj(self, obj:str):
        self.obj = obj
        self.obj_pinyin = self._translate_to_pinyin(obj)

    def _save_image(self, control: Control) -> str | None:
        """当且仅当成功切除头像与底色后才会返回图片名，否则返回 None。"""
        image_name = None
        image_id = str(uuid.uuid4())
        location = self._get_control_location(control)
        loc_width = location[2] - location[0]
        raw_path = f"{CONSERVATION_BASE_DIR}/{self.obj_pinyin}/{image_id}_raw.png"
        clean_path = f"{CONSERVATION_BASE_DIR}/{self.obj_pinyin}/{image_id}.png"
        if self._capture_bbox(location, raw_path):
            if self.remove_solid_background(raw_path, clean_path, loc_width):
                os.remove(raw_path)
                image_name = self.image_dedup.dedup(clean_path, self.obj_pinyin)
        return image_name
    
    def _init_message_window(self, obj: str) -> bool:
        self._init_obj(obj)
        self._find_window()
        if self.message is None:
            logger.warning("当前未聚焦某一会话")
            return False
        self.message.Click()
        return True

    def _focus_input_field(self) -> bool:
        """Locate and focus the actual chat editor before keyboard input."""
        input_field = self.input_field
        if input_field is None or not input_field.Exists(1, 0.1):
            input_field = self.UiaAPI.EditControl(AutomationId="chat_input_field")
        if not input_field.Exists(1, 0.1):
            # ClassName fallback keeps the method usable if AutomationId lookup
            # behavior changes while the native class remains stable.
            input_field = self.UiaAPI.EditControl(ClassName="mmui::ChatInputField")
        if not input_field.Exists(1, 0.1):
            logger.error("未找到微信消息输入框")
            return False

        self.input_field = input_field
        input_field.Click(waitTime=0.2)
        if not input_field.HasKeyboardFocus:
            input_field.SetFocus()
        if not input_field.HasKeyboardFocus:
            logger.error("微信消息输入框聚焦失败")
            return False
        return True

#------------------------------------- Private Methods -------------------------------------

    def get_message_image(self, obj: str) -> str | None:
        if self._init_message_window(obj) and self.message:
            conversation_dir = os.path.join(CONSERVATION_BASE_DIR, self.obj_pinyin)
            image_path = os.path.join(conversation_dir, "shot.png")
            os.makedirs(conversation_dir, exist_ok=True)
            try:
                self.message.CaptureToImage(image_path)
            except Exception as exc:
                logger.error(f"消息区域截图失败: {exc}")
                return None
            if not os.path.isfile(image_path) or os.path.getsize(image_path) == 0:
                logger.error(f"消息区域截图未生成有效文件: {image_path}")
                return None
            logger.info(f"已截图消息区域，保存至: {image_path}")
            return image_path
        return None

    def get_message_list(self, obj: str, capture_media: bool = True) -> List[str]:
        """Read visible messages.

        ``capture_media=False`` is the lightweight polling mode: media bubbles
        become stable component placeholders and no per-bubble screenshots are
        taken.
        """
        message_list_raw = []
        if self._init_message_window(obj) and self.message:
            for c in self.message.GetChildren():
                message_class = MESSAGE_CLASS_MAP.get(c.ClassName, "other")
                if message_class != "other":
                    content = c.Name.strip().split("\n引用")[0]
                    if message_class == "vision":
                        content = (
                            self._save_image(c) or "[图片]"
                            if capture_media
                            else "[图片]"
                        )
                    message_list_raw.append(content) if content else None
        return message_list_raw

    def send_image(self, obj: str, image_path: str) -> bool:
        self._init_obj(obj)
        if os.path.exists(image_path):
            if not self.copy_image_to_clipboard(image_path):
                return False
            self._find_window()
            if not self._focus_input_field():
                return False
            uia.SendKeys('{Ctrl}v', waitTime=0.5)
            uia.SendKeys('{Enter}', waitTime=0.5)
            return True
        return False
    
    def send_text(self, obj: str, text: str) -> bool:
        if not text.strip() or not self.copy_text_to_clipboard(text):
            return False
        self._init_obj(obj)
        self._find_window()
        if not self._focus_input_field():
            return False
        uia.SendKeys('{Ctrl}v', waitTime=0.5)
        uia.SendKeys('{Enter}', waitTime=0.5)
        return True
    
    def polling_check(self, obj: str, interval: int = 5):
        self._show()
        self.obj_session = self.session.Control(AutomationId=f"session_item_{obj}")
        pattern = r'\[\d+条\]'
        while True:
            if re.search(pattern, self.obj_session.Name):
                break
            time.sleep(interval)

#-------------------------------------------------------------------------------------------
if __name__ == "__main__":
    wechat = WeChat("微信")
    # wechat.search_control(wechat.session)
    # print(wechat.session.GetChildren()[0].Name)
    a = wechat.get_message_list("丫丫")
    logger.info(a)
