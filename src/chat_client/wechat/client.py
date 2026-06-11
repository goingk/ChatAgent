import os
import win32gui
import uiautomation as uia
from src.chat_client.base.client import base_client
from src.chat_client.wechat.history import history_manager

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
            self.history_manager_instance = dict()
        except Exception as e:
            print(f"未找到组件，错误原因: {e}")
            
    def _find_window(self):
        self._show()
        find_flag = False
        for c in self.session.GetChildren():
            # AutomationId 形如 session_item_xxx
            if self.chat_obj == c.AutomationId.split('_')[-1]:
                print(f"当前会话栏存在: {self.chat_obj}")
                self.search_control(self.UiaAPI)
                if "消息" not in self.current_control.keys() or self.chat_obj not in self.current_control.keys():
                    c.Click()
                    print(f"点击会话栏: {self.chat_obj}")
                else:
                    print(f"当前已聚焦在: {self.chat_obj}")
                find_flag = True
                break
            
        if not find_flag:
            print(f"当前会话栏不存在: {self.chat_obj}，正在搜索...")
            uia.SendKeys('{Ctrl}f', waitTime=0.5)
            uia.SendKeys(self.chat_obj, waitTime=0.5)
            self.search_control(self.UiaAPI, deep_search=True)
            if "功能" in self.current_control.keys():
                obj_control = self.UiaAPI.Control(AutomationId=f'search_item_function_{self.chat_obj}')
                obj_control.Click(waitTime=0.5)
            elif "最常使用" in self.current_control.keys():
                uia.SendKeys('{Enter}', waitTime=0.5)
            print(f"搜索完成: {self.chat_obj}")

        # 点击会话后重新扫描 UI，确保获取到对话框内的组件
        self.search_control(self.UiaAPI)
        message_controls = ["消息", "聊天记录"]
        if not all(control in self.current_control.keys() for control in message_controls):
            raise ValueError(f"未找到必要组件，请检查微信版本是否发生变化。必要组件包括: {message_controls}")
        try:
            self.message = self.UiaAPI.Control(Name="消息")
            self.history_button = self.UiaAPI.Control(Name="聊天记录")
        except Exception as e:
            print(f"未找到消息组件，错误原因: {e}")
   
    def _get_history(self):
        if self.history_button is None:
            print("当前未聚焦某一会话，无法获取历史消息。")
            return
        self.history_button.Click()
        self.history_manager_instance[self.chat_obj] = history_manager(f"与“{self.chat_obj}”的聊天记录")
    
#------------------------------------- Private Methods -------------------------------------

    def get_conservation_image(self, obj:str):
        self.chat_obj = obj
        self._find_window()
        if self.message is None:
            print("当前未聚焦某一会话，无法获取消息图片。")
            return
        self.message.CaptureToImage(f'conservation/{self.chat_obj}.png')
    
    def send_image(self, obj:str, image_path: str):
        self.chat_obj = obj
        if os.path.exists(image_path):   
            self.copy_image_to_clipboard(image_path)
            self._find_window()
            uia.SendKeys('{Ctrl}v', waitTime=0.5)
            uia.SendKeys('{Enter}', waitTime=0.5)
    
    def send_text(self, obj:str, text: str):
        self.chat_obj = obj
        self._find_window()
        uia.SendKeys(text, waitTime=0.5)
        uia.SendKeys('{Enter}', waitTime=0.5)

#-------------------------------------------------------------------------------------------
if __name__ == "__main__":
    wechat = WeChat("微信")
    wechat.get_conservation_image("丫丫")
    wechat.search_control(wechat.message)
    print(wechat.current_control)