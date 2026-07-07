import unittest

from src.auto_reply import (
    AutoReplyCoordinator,
    appended_raw_messages,
)


class FakeClient:
    def __init__(self, raw):
        self.raw = list(raw)
        self.sent = []

    def read(self):
        return list(self.raw)

    def send(self, text):
        self.sent.append(text)
        return True


class RawDeltaTests(unittest.TestCase):
    def test_all_messages_are_new_after_empty_baseline(self):
        delta = appended_raw_messages([], ["a", "b"])
        self.assertEqual(delta.messages, ("a", "b"))

    def test_normal_append(self):
        delta = appended_raw_messages(["a", "b"], ["a", "b", "c", "d"])
        self.assertEqual(delta.messages, ("c", "d"))

    def test_append_after_head_truncation(self):
        delta = appended_raw_messages(["a", "b", "c"], ["b", "c", "d"])
        self.assertEqual(delta.messages, ("d",))

    def test_waits_for_predicted_outbound_echo(self):
        delta = appended_raw_messages(["a", "reply"], ["a"])
        self.assertEqual(delta.messages, ())
        self.assertEqual(delta.snapshot, ("a", "reply"))

    def test_ambiguous_replacement_uses_latest_only(self):
        delta = appended_raw_messages(["a", "b"], ["x", "y"])
        self.assertEqual(delta.messages, ("y",))


class AutoReplyCoordinatorTests(unittest.IsolatedAsyncioTestCase):
    async def test_vision_runs_once_then_component_delta_becomes_user(self):
        client = FakeClient(["旧消息"])
        vision_calls = 0
        generated_histories = []

        async def initialize_messages(raw):
            nonlocal vision_calls
            vision_calls += 1
            return [{"role": "assistant", "content": raw[-1]}]

        async def generate(messages):
            generated_histories.append(messages)
            return "你好呀"

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            generate_reply=generate,
            send_reply=client.send,
        )
        await coordinator.initialize()
        client.raw.extend(["你好", "在吗"])
        self.assertEqual(await coordinator.check_once(), "你好呀")
        self.assertEqual(vision_calls, 1)
        self.assertEqual(generated_histories[0][-1]["role"], "user")
        self.assertEqual(
            generated_histories[0][-1]["content"][0]["text"], "你好\n在吗"
        )
        self.assertEqual(coordinator.messages[-1]["role"], "assistant")

        # The UI echo is already predicted locally, so it triggers neither
        # vision nor another reply.
        client.raw.append("你好呀")
        self.assertIsNone(await coordinator.check_once())
        self.assertEqual(vision_calls, 1)
        self.assertEqual(client.sent, ["你好呀"])

    async def test_can_reply_to_existing_initial_user_message(self):
        client = FakeClient(["在吗"])

        async def initialize_messages(raw):
            return [{"role": "user", "content": raw[-1]}]

        async def generate(_messages):
            return "在的"

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            generate_reply=generate,
            send_reply=client.send,
        )
        self.assertEqual(await coordinator.initialize(reply_existing=True), "在的")
        self.assertEqual(client.sent, ["在的"])

    async def test_failed_initial_extraction_degrades_without_replying_to_history(self):
        client = FakeClient(["消息"])

        async def initialize_messages(_raw):
            return []

        async def generate(_messages):
            return "unused"

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            generate_reply=generate,
            send_reply=client.send,
        )
        self.assertIsNone(await coordinator.initialize(reply_existing=True))
        self.assertTrue(coordinator.initialization_degraded)
        self.assertEqual(client.sent, [])
        self.assertIn("说话人未知", coordinator.messages[0]["content"][0]["text"])

        client.raw.append("新的消息")
        self.assertEqual(await coordinator.check_once(), "unused")
        self.assertEqual(client.sent, ["unused"])

    async def test_send_failure_retries_same_component_delta(self):
        client = FakeClient([])
        send_attempts = 0

        async def initialize_messages(_raw):
            return []

        async def generate(_messages):
            return "收到"

        def flaky_send(text):
            nonlocal send_attempts
            send_attempts += 1
            if send_attempts == 1:
                return False
            client.sent.append(text)
            return True

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            generate_reply=generate,
            send_reply=flaky_send,
        )
        await coordinator.initialize()
        client.raw.append("请确认")
        with self.assertRaises(RuntimeError):
            await coordinator.check_once()
        self.assertEqual(await coordinator.check_once(), "收到")
        self.assertEqual(client.sent, ["收到"])

    async def test_history_is_bounded(self):
        client = FakeClient([])

        async def initialize_messages(_raw):
            return []

        async def generate(_messages):
            return "ok"

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            generate_reply=generate,
            send_reply=client.send,
            max_history_messages=4,
        )
        await coordinator.initialize()
        for index in range(4):
            client.raw.append(f"u{index}")
            await coordinator.check_once()
            client.raw.append("ok")
        self.assertLessEqual(len(coordinator.messages), 4)


if __name__ == "__main__":
    unittest.main()
