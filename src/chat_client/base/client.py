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
    def _find_window(self):
        raise NotImplementedError("子类必须实现 _find_window 方法来定位窗口。")

#------------------------------------- abstract Methods -------------------------------------
    def _show(self):
        win32gui.ShowWindow(self.HWND, 1)
        win32gui.SetWindowPos(self.HWND, -1, 0, 0, 0, 0, 3)
        win32gui.SetWindowPos(self.HWND, -2, 0, 0, 0, 0, 3)
        self.UiaAPI.SwitchToThisWindow()

    def _search_control(self, core_container: Control | None = None, deep_search: bool = False) -> dict | None:
        """使用前应该先调用 _show 方法确保窗口处于可见状态，否则可能无法正确获取组件信息。"""
        core_container = core_container if core_container else self.UiaAPI
        children = core_container.GetChildren()
        if not children:
            return
        
        for c in children:  
            if deep_search:
                self._search_control(c, deep_search=True)
            elif c.Name == "":
                self._search_control(c)
            self.current_control[c.Name] = c if c.Name != "" else None
            # print(f"Name: '{c.Name}' | 坐标: {c.BoundingRectangle}") if c.Name != "" else None

        return self.current_control

    def search_control(self, core_container: Control | None = None, deep_search: bool = False) -> dict | None:
        """公开方法，调用前会先清空当前组件列表，确保获取到的组件信息是最新的。"""
        self.current_control.clear()
        return self._search_control(core_container, deep_search)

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
