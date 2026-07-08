import unittest
import os
import tempfile
from unittest.mock import MagicMock, patch

from src.chat_client.wechat.client import WeChat


class WeChatSendTests(unittest.TestCase):
    def test_message_screenshot_creates_new_contact_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch(
                "src.chat_client.wechat.client.CONSERVATION_BASE_DIR", temp_dir
            ):
                client = object.__new__(WeChat)
                client.obj_pinyin = "newcontact"
                client.message = MagicMock()
                client._init_message_window = MagicMock(return_value=True)

                def capture(path):
                    self.assertTrue(os.path.isdir(os.path.dirname(path)))
                    with open(path, "wb") as image_file:
                        image_file.write(b"png")

                client.message.CaptureToImage.side_effect = capture

                image_path = client.get_message_image("新联系人")

                self.assertEqual(
                    image_path,
                    os.path.join(temp_dir, "newcontact", "shot.png"),
                )
                self.assertTrue(os.path.isfile(image_path))

    def test_lightweight_polling_does_not_capture_media(self):
        text_bubble = MagicMock()
        text_bubble.ClassName = "mmui::ChatTextItemView"
        text_bubble.Name = "文字消息"
        image_bubble = MagicMock()
        image_bubble.ClassName = "mmui::SearchUniqueSubtypeCellView"
        image_bubble.Name = ""

        client = object.__new__(WeChat)
        client.message = MagicMock()
        client.message.GetChildren.return_value = [text_bubble, image_bubble]
        client._init_message_window = MagicMock(return_value=True)
        client._save_image = MagicMock(return_value="captured.png")

        messages = client.get_message_list("联系人", capture_media=False)

        self.assertEqual(messages, ["文字消息", "[图片]"])
        client._save_image.assert_not_called()

    @patch("src.chat_client.wechat.client.uia.SendKeys")
    def test_send_text_focuses_input_before_paste(self, send_keys):
        client = object.__new__(WeChat)
        calls = []
        client.copy_text_to_clipboard = MagicMock(return_value=True)
        client._init_obj = MagicMock(side_effect=lambda _obj: calls.append("init"))
        client._find_window = MagicMock(side_effect=lambda: calls.append("find"))
        client._focus_input_field = MagicMock(
            side_effect=lambda: calls.append("focus") or True
        )
        send_keys.side_effect = lambda keys, **_kwargs: calls.append(keys)

        self.assertTrue(client.send_text("联系人", "回复内容"))
        self.assertEqual(calls, ["init", "find", "focus", "{Ctrl}v", "{Enter}"])

    @patch("src.chat_client.wechat.client.uia.SendKeys")
    def test_send_text_stops_when_input_cannot_be_focused(self, send_keys):
        client = object.__new__(WeChat)
        client.copy_text_to_clipboard = MagicMock(return_value=True)
        client._init_obj = MagicMock()
        client._find_window = MagicMock()
        client._focus_input_field = MagicMock(return_value=False)

        self.assertFalse(client.send_text("联系人", "回复内容"))
        send_keys.assert_not_called()

    @patch("src.chat_client.wechat.client.uia.SendKeys")
    def test_send_image_stops_when_clipboard_copy_fails(self, send_keys):
        client = object.__new__(WeChat)
        client._init_obj = MagicMock()
        client.copy_image_to_clipboard = MagicMock(return_value=False)
        client._find_window = MagicMock()
        client._focus_input_field = MagicMock(return_value=True)

        with tempfile.NamedTemporaryFile(suffix=".png") as image_file:
            self.assertFalse(client.send_image("联系人", image_file.name))
        client._find_window.assert_not_called()
        send_keys.assert_not_called()

    @patch("src.chat_client.wechat.client.uia.SendKeys")
    def test_send_image_focuses_input_before_paste(self, send_keys):
        client = object.__new__(WeChat)
        calls = []
        client._init_obj = MagicMock(side_effect=lambda _obj: calls.append("init"))
        client.copy_image_to_clipboard = MagicMock(
            side_effect=lambda _path: calls.append("copy") or True
        )
        client._find_window = MagicMock(side_effect=lambda: calls.append("find"))
        client._focus_input_field = MagicMock(
            side_effect=lambda: calls.append("focus") or True
        )
        send_keys.side_effect = lambda keys, **_kwargs: calls.append(keys)

        with tempfile.NamedTemporaryFile(suffix=".png") as image_file:
            self.assertTrue(client.send_image("联系人", image_file.name))
        self.assertEqual(
            calls, ["init", "copy", "find", "focus", "{Ctrl}v", "{Enter}"]
        )


if __name__ == "__main__":
    unittest.main()
