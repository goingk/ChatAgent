import os
import uuid
import time
import re
import uiautomation as uia
from src.chat_client.base.client import base_client
from src.chat_client.wechat.history import history_manager
from src.chat_client.wechat.dedup import ImageDedupManager
from src.chat_client.config.settings import CONSERVATION_BASE_DIR, MESSAGE_CLASS_MAP
from typing import Dict, List
from uiautomation import Control

def speaker_partition(image_path: str | None = None) -> tuple[str, str]:
    pass

def emojis2text(image: str) -> str:
    pass

def build_sharegpt_message(message_list: List[str], speaker_partition) -> dict:
    pass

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
            
            self.image_dedup = ImageDedupManager(base_dir=CONSERVATION_BASE_DIR)
            self.conservation_instance: Dict[str, dict] = {}
            self.history_manager_instance: Dict[str, history_manager] = {}

        except Exception as e:
            print(f"未找到组件，错误原因: {e}")
            
    def _find_window(self):
        self._show()
        find_flag = False
        for c in self.session.GetChildren():
            # AutomationId 形如 session_item_xxx
            if self.obj == c.AutomationId.split('_')[-1]:
                print(f"当前会话栏存在: {self.obj}")
                self.search_control(self.UiaAPI)
                if "消息" not in self.current_control.keys() or self.obj not in self.current_control.keys():
                    c.Click()
                    print(f"点击会话栏: {self.obj}")
                else:
                    print(f"当前已聚焦在: {self.obj}")
                find_flag = True
                break
            
        if not find_flag:
            print(f"当前会话栏不存在: {self.obj}，正在搜索...")
            uia.SendKeys('{Ctrl}f', waitTime=0.5)
            uia.SendKeys(self.obj, waitTime=0.5)
            self.search_control(self.UiaAPI, deep_search=True)
            if "功能" in self.current_control.keys():
                obj_control = self.UiaAPI.Control(AutomationId=f'search_item_function_{self.obj}')
                obj_control.Click(waitTime=0.5)
            elif "最常使用" in self.current_control.keys():
                uia.SendKeys('{Enter}', waitTime=0.5)
            print(f"搜索完成: {self.obj}")

        self.search_control(self.UiaAPI)
        message_controls = ["消息", "聊天记录"]
        if not all(control in self.current_control.keys() for control in message_controls):
            raise ValueError(f"未找到必要组件，请检查微信版本是否发生变化。必要组件包括: {message_controls}")
        else:
            self.message = self.UiaAPI.Control(Name="消息")
            self.history_button = self.UiaAPI.Control(Name="聊天记录")
   
    def _get_history(self):
        if self.history_button is None:
            print("当前未聚焦某一会话，无法获取历史消息。")
            return
        self.history_button.Click()
        self.history_manager_instance[self.obj] = history_manager(f"与“{self.obj}”的聊天记录")
        print(f"已打开历史消息窗口: 与“{self.obj}”的聊天记录")
    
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
            print("当前未聚焦某一会话")
            return False
        self.message.Click()
        return True
    
    def _get_message_image(self, obj: str) -> str | None:
        if self._init_message_window(obj) and self.message:
            timestamp = time.strftime("%Y%m%d%H%M%S", time.localtime())
            self.message.CaptureToImage(f'{CONSERVATION_BASE_DIR}/{self.obj_pinyin}/{timestamp}.png')
            print(f"已截图消息区域，保存至: {CONSERVATION_BASE_DIR}/{self.obj_pinyin}/{timestamp}.png")
            return f'{CONSERVATION_BASE_DIR}/{self.obj_pinyin}/{timestamp}.png'
        return None

    def _get_message_list(self, obj: str) -> List[str]:
        message_list_raw = []
        if self._init_message_window(obj) and self.message:
            for c in self.message.GetChildren():
                message_class = MESSAGE_CLASS_MAP.get(c.ClassName, "other")
                if message_class != "other":
                    content = c.Name.strip().split("\n引用")[0]
                    content = self._save_image(c) if message_class == "vision" else content
                    message_list_raw.append(content) if content else None
        return message_list_raw
    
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
    

#------------------------------------- Private Methods -------------------------------------

    def init_conservation(self, obj: str) -> dict | None:
        print(f"当前会话 '{obj}' 正在初始化...")
        message_list_analyzed = []
        message_list_raw = self._get_message_list(obj)
        image_path = self._get_message_image(obj)
        partition_result = speaker_partition(image_path)
        for content in message_list_raw:
            content = emojis2text(content) if content.endswith(".png") else content
            message_list_analyzed.append(content)
        sharegpt_message = build_sharegpt_message(message_list_analyzed, partition_result)
        self.conservation_instance[obj] = sharegpt_message

    def updata_conservation(self, obj: str, updata_message: List[dict]):
        if self.conservation_instance.get(obj, None) is None:
            self.init_conservation(obj)
        
        self.conservation_instance[obj].get("messages", []).extend(updata_message)


    def send_image(self, obj: str, image_path: str):
        self._init_obj(obj)
        if os.path.exists(image_path):   
            self.copy_image_to_clipboard(image_path)
            self._find_window()
            uia.SendKeys('{Ctrl}v', waitTime=0.5)
            uia.SendKeys('{Enter}', waitTime=0.5)
    
    def send_text(self, obj: str, text: str):
        self._init_obj(obj)
        self._find_window()
        uia.SendKeys(text, waitTime=0.5)
        uia.SendKeys('{Enter}', waitTime=0.5)
    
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
    a = wechat._get_message_list("丫丫")
    print(a)