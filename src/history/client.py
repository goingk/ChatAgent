import win32gui
import uiautomation as uia


class history_manager():
    def __init__(self, chat_obj: str):
        self.chat_obj = chat_obj
        self.HWND = win32gui.FindWindow(None, f'与“{self.chat_obj}”的聊天记录')
        self.UiaAPI = uia.WindowControl(NativeWindowHandle=self.HWND, searchDepth=1)
        self._show()
        self.conservation_history = self.UiaAPI.Control(Name="聊天记录")
        

    def _show(self):
        win32gui.ShowWindow(self.HWND, 1)
        win32gui.SetWindowPos(self.HWND, -1, 0, 0, 0, 0, 3)
        win32gui.SetWindowPos(self.HWND, -2, 0, 0, 0, 0, 3)
        self.UiaAPI.SwitchToThisWindow()


if __name__ == "__main__":
    test = history_manager("丫丫")
    print(test.conservation_history.GetChildren())