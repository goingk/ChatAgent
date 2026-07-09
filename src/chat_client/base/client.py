import win32gui
import uiautomation as uia
import io
import os
import cv2
import win32clipboard
import pyperclip
from PIL import Image
from uiautomation import Control
from abc import ABC, abstractmethod
from pypinyin import lazy_pinyin

from src.logging_config import get_logger

logger = get_logger(__name__)


class base_client(ABC):
    def __init__(self, window_title: str):
        self.window_title = window_title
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
        if not self.HWND:
            raise RuntimeError(f"未找到窗口: {self.window_title}。请先启动并登录微信。")
        win32gui.ShowWindow(self.HWND, 1)
        win32gui.SetWindowPos(self.HWND, -1, 0, 0, 0, 0, 3)
        win32gui.SetWindowPos(self.HWND, -2, 0, 0, 0, 0, 3)
        self.UiaAPI.SwitchToThisWindow()

    def _search_control(self, core_container: Control | None = None, deep_search: bool = False) -> dict | None:
        core_container = core_container if core_container else self.UiaAPI
        children = core_container.GetChildren()
        if not children:
            return
        
        for c in children:  
            if deep_search:
                self._search_control(c, deep_search=True)
            elif c.Name == "":
                self._search_control(c)
            self.current_control[c.Name] = c if c.Name != '' else None
            # print(f"Name: '{c.Name}' | 坐标: {c.BoundingRectangle}") if c.Name != "" else None

        return self.current_control

    def search_control(self, core_container: Control | None = None, deep_search: bool = False) -> dict | None:
        """公开方法，调用前会先清空当前组件列表，确保获取到的组件信息是最新的。"""
        self.current_control.clear()
        return self._search_control(core_container, deep_search)

    @staticmethod
    def copy_image_to_clipboard(image_path) -> bool:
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
                logger.info("图片已成功复制到剪贴板！")
            finally:
                win32clipboard.CloseClipboard()
            return True

        except Exception as e:
            logger.error(f"复制失败，错误原因: {e}")
            return False

    @staticmethod
    def copy_text_to_clipboard(text: str) -> bool:
        """Copy Unicode text safely without interpreting SendKeys metacharacters."""
        try:
            pyperclip.copy(text)
            return True
        except Exception as exc:
            logger.error(f"复制文本失败，错误原因: {exc}")
            return False

    @staticmethod
    def remove_solid_background(image_path: str, output_path: str, loc_width: int=0, white_threshold: int=249) -> bool:
        img = cv2.imread(image_path)
        if img is None:
            logger.error("图片读取失败，请检查路径。")
            return False
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        _, thresh = cv2.threshold(gray, white_threshold, 255, cv2.THRESH_BINARY_INV)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (20, 20))
        closed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if contours:
            largest_contour = max(contours, key=cv2.contourArea)
            x, y, w, h = cv2.boundingRect(largest_contour)
            if loc_width > 0 and w >= loc_width:
                logger.info(f"裁剪后宽度({w})未小于原始宽度({loc_width})，丢弃图片{image_path}。")
                os.remove(image_path)
                return False
            cropped_img = img[y:y+h, x:x+w]
            cv2.imwrite(output_path, cropped_img)
            logger.info(f"成功切除头像与底色！核心区域大小: {w}x{h}，已保存至: {output_path}")
            return True
        else:
            logger.warning("未能在图中识别出任何独立区块。")
            return False

    @staticmethod
    def _get_control_location(control: uia.Control) -> tuple:
        assert isinstance(control, uia.Control), "参数必须是 uia.Control 类型"
        location_str = str(control).split("Rect: (")[-1].split(")")[0].split(",")
        return tuple(int(v.strip()) for v in location_str)
    
    @staticmethod
    def _capture_bbox(bbox: tuple, save_path: str) -> bool:
        """按屏幕坐标截图并保存为 PNG。"""
        try:
            from PIL import ImageGrab

            img = ImageGrab.grab(bbox=bbox, all_screens=True)
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            img.save(save_path, "PNG")
            return True
        except Exception as e:
            logger.error(f"截图失败: {e}")
            return False
        
    @staticmethod
    def _translate_to_pinyin(text: str) -> str:
        """将中文文本转换为拼音，非中文部分保持不变。"""
        result = []
        for char in text:
            if '\u4e00' <= char <= '\u9fff':  # 判断是否为中文字符
                pinyin = lazy_pinyin(char)[0]  # 获取拼音
                result.append(pinyin)
            else:
                result.append(char)  # 非中文字符直接添加
        return ''.join(result)
