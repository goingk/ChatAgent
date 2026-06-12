from src.chat_client.base.client import base_client
from src.chat_client.config.settings import MESSAGE_CLASS_MAP

class history_manager(base_client):

    def _init_control(self):
        self.chat_obj = self.window_title.split('与“')[-1].split('”的聊天记录')[0]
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
            message = c.Name.split(' ')
            message_class = MESSAGE_CLASS_MAP.get(c.ClassName, "other")
            content, date, time = ' '.join(message[:-2]).strip(), message[-2], message[-1]
            detail = {"content": content, "date": date, "time": time, "type": message_class, "control": c}
            if message_class != "other":
                self.detial_list.append(detail)
                self.content_list.append(content)

if __name__ == "__main__":
    test = history_manager("与“丫丫”的聊天记录")
    test._get_history()
    print(test.content_list)