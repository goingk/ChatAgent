import os
import uuid
import time
import win32gui
import uiautomation as uia
from src.chat_client.base.client import base_client
from src.chat_client.wechat.history import history_manager
from src.chat_client.wechat.dedup import ImageDedupManager
from src.agent.config.settings import CONSERVATION_BASE_DIR
from typing import Dict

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
            self.history_manager_instance: Dict[str, history_manager] = {}
            self.image_dedup = ImageDedupManager(base_dir=CONSERVATION_BASE_DIR)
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
    
    def _init_obj(self, obj:str):
        self.obj = obj
        self.obj_pinyin = self.translate_to_pinyin(obj)

#------------------------------------- Private Methods -------------------------------------

    def get_conservation_image(self, obj: str):
        self._init_obj(obj)
        self._find_window()
        if self.message is None:
            print("当前未聚焦某一会话，无法获取消息图片。")
            return
        timestamp = time.strftime("%Y%m%d%H%M%S", time.localtime())
        self.message.CaptureToImage(f'{CONSERVATION_BASE_DIR}/{self.obj_pinyin}/{timestamp}.png')

    def get_message_list(self, obj: str):
        self._init_obj(obj)
        self._find_window()
        if self.message is None:
            print("当前未聚焦某一会话，无法获取消息列表。")
            return
        if self.history_manager_instance.get(self.obj) is None:
            self._get_history()
            self.history_manager_instance[self.obj].minimize_button.Click(waitTime=0.5)
        for c in self.message.GetChildren():
            if c.ClassName != "mmui::ChatItemView":
                content = c.Name.strip().split("\n引用")[0]
                if c.ClassName == "mmui::ChatBubbleReferItemView":
                    image_id = str(uuid.uuid4())
                    location = self._get_control_location(c)
                    raw_path = f"{CONSERVATION_BASE_DIR}/{self.obj_pinyin}/{image_id}_raw.png"
                    clean_path = f"{CONSERVATION_BASE_DIR}/{self.obj_pinyin}/{image_id}.png"
                    if self.capture_bbox(location, raw_path):
                        self.remove_solid_background(raw_path, clean_path)
                        dedup_path = clean_path if os.path.exists(clean_path) else raw_path
                        content = self.image_dedup.dedup(dedup_path, self.obj_pinyin)
                        if os.path.exists(raw_path) and os.path.exists(clean_path):
                            os.remove(raw_path)
                self.history_manager_instance[self.obj].message_list.append(content)
    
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

#-------------------------------------------------------------------------------------------
if __name__ == "__main__":
    wechat = WeChat("微信")
    wechat.get_message_list("丫丫")
    print(wechat.history_manager_instance["丫丫"].message_list)