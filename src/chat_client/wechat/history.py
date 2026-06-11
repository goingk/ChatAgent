import win32gui
import uiautomation as ui

from src.chat_client.base.client import base_client

class history_manager(base_client):

    def _init_control(self):
        self.conservation_history_control = self.UiaAPI.Control(Name="聊天记录")
        self.minimize_button = self.UiaAPI.Control(Name="最小化")
        self.detial_list = []
        self.content_list = []
        self.message_list = []
    
    def _find_window(self):
        self._show()

    def _get_history(self): 
        self._show()
        for c in self.conservation_history_control.GetChildren():
            CLASS_MAP = {
                "ChatBubbleReferItemView": "image",
                "ChatTextItemView": "text",
                "SearchUniqueSubtypeCellView": "other"
            }
            message = c.Name.split(' ')
            message_type = CLASS_MAP.get(c.ClassName, "unknown")
            content, date, time = ' '.join(message[:-2]).strip(), message[-2], message[-1]
            detail = {"content": content, "date": date, "time": time, "type": message_type, "control": c}
            self.detial_list.append(detail)
            self.content_list.append(content)

if __name__ == "__main__":
    test = history_manager("与“丫丫”的聊天记录")
    # test._search_control(deep_search=True)
    print(test.conservation_history_control.GetChildren())