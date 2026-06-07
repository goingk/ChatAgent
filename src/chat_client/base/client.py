import os
import win32gui
import uiautomation as uia
import io
import win32clipboard
from PIL import Image
from uiautomation import Control
from abc import ABC, abstractmethod

class base_client(ABC):
    def __init__(self, window_title: str):
        self.current_control = dict()
        self.HWND = win32gui.FindWindow(None, window_title)
        self.UiaAPI = uia.WindowControl(NativeWindowHandle=self.HWND, searchDepth=1)
        self._show()
        self._init_control()

#------------------------------------- abstract Methods -------------------------------------
    @abstractmethod
    def _init_control(self):
        raise NotImplementedError("子类必须实现 _init_control 方法来初始化组件。")
    
    @abstractmethod
    def _find_chat_window(self):
        raise NotImplementedError("子类必须实现 _find_chat_window 方法来定位聊天窗口。")
    
    @abstractmethod
    def _get_history(self):
        raise NotImplementedError("子类必须实现 _get_history 方法来获取聊天记录。")

    @abstractmethod
    def get_message_image(self):
        raise NotImplementedError("子类必须实现 get_message_image 方法来获取消息图片。")

#------------------------------------- abstract Methods -------------------------------------

    def _clear_contral(self):
        self.current_control.clear()

    def _show(self):
        win32gui.ShowWindow(self.HWND, 1)
        win32gui.SetWindowPos(self.HWND, -1, 0, 0, 0, 0, 3)
        win32gui.SetWindowPos(self.HWND, -2, 0, 0, 0, 0, 3)
        self.UiaAPI.SwitchToThisWindow()

    def _search_control(self, core_container: Control, deep_search: bool = False) -> dict | None:
        children = core_container.GetChildren()
        if not children:
            return
        
        for c in children:  
            if deep_search:
                self._search_control(c, deep_search=True)
            elif c.Name == "":
                self._search_control(c)
            self.current_control[c.Name] = c if c.Name != "" else None
            # print(f"Name: '{c.Name}' | 坐标: {c.BoundingRectangle}")

        return self.current_control
    
    def locate_chat(self, chat_obj: str):
        self.chat_obj = chat_obj
        self._find_chat_window()
    
    def send_image(self, obj:str, image_path: str | None = None):
        if image_path and os.path.exists(image_path):   
            self.copy_image_to_clipboard(image_path)
            self.locate_chat(obj)
            uia.SendKeys('{Ctrl}v', waitTime=0.5)
            uia.SendKeys('{Enter}', waitTime=0.5)
    
    def send_text(self, obj:str, text: str):
        self.locate_chat(obj)
        uia.SendKeys(text, waitTime=0.5)
        uia.SendKeys('{Enter}', waitTime=0.5)

    @staticmethod
    def copy_image_to_clipboard(image_path):
        """将指定路径的图片复制到系统剪贴板中 (支持 PNG, JPG 等)"""
        try:
            image = Image.open(image_path)
            if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
                alpha_removed = Image.new("RGB", image.size, (255, 255, 255))
                alpha_removed.paste(image, mask=image.split()[-1])
                image = alpha_removed
            else:
                image = image.convert("RGB")

            output = io.BytesIO()
            image.save(output, "BMP")
            data = output.getvalue()[14:]
            output.close()
            win32clipboard.OpenClipboard()
            try:
                win32clipboard.EmptyClipboard()
                win32clipboard.SetClipboardData(win32clipboard.CF_DIB, data)
                print("图片已成功复制到剪贴板！")
            finally:
                win32clipboard.CloseClipboard()

        except Exception as e:
            print(f"复制失败，错误原因: {e}")
