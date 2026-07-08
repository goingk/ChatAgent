import unittest

from src.auto_reply import (
    AutoReplyCoordinator,
    ReplyTurnResult,
    SentAction,
    appended_raw_messages,
)


class FakeClient:
    def __init__(self, raw):
        self.raw = list(raw)

    def read(self):
        return list(self.raw)


def text_result(text: str, *, partial_error: str | None = None) -> ReplyTurnResult:
    return ReplyTurnResult(
        actions=(SentAction("text", text, text),), partial_error=partial_error
    )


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
    async def test_vision_runs_once_then_agent_action_becomes_assistant(self):
        client = FakeClient(["旧消息"])
        vision_calls = 0
        executed_histories = []

        async def initialize_messages(raw):
            nonlocal vision_calls
            vision_calls += 1
            return [{"role": "assistant", "content": raw[-1]}]

        async def execute(messages):
            executed_histories.append(messages)
            return text_result("你好呀")

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            execute_turn=execute,
        )
        await coordinator.initialize()
        client.raw.extend(["你好", "在吗"])
        result = await coordinator.check_once()
        self.assertEqual(result, text_result("你好呀"))
        self.assertEqual(vision_calls, 1)
        self.assertEqual(executed_histories[0][-1]["role"], "user")
        self.assertEqual(
            executed_histories[0][-1]["content"][0]["text"], "你好\n在吗"
        )
        self.assertEqual(coordinator.messages[-1]["role"], "assistant")

        client.raw.append("你好呀")
        self.assertIsNone(await coordinator.check_once())
        self.assertEqual(vision_calls, 1)
        self.assertEqual(len(executed_histories), 1)

    async def test_can_reply_to_existing_initial_user_message(self):
        client = FakeClient(["在吗"])

        async def initialize_messages(raw):
            return [{"role": "user", "content": raw[-1]}]

        async def execute(_messages):
            return text_result("在的")

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            execute_turn=execute,
        )
        result = await coordinator.initialize(reply_existing=True)
        self.assertEqual(result, text_result("在的"))

    async def test_failed_initial_extraction_degrades_without_replying_to_history(self):
        client = FakeClient(["消息"])

        async def initialize_messages(_raw):
            return []

        async def execute(_messages):
            return text_result("收到")

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            execute_turn=execute,
        )
        self.assertIsNone(await coordinator.initialize(reply_existing=True))
        self.assertTrue(coordinator.initialization_degraded)
        self.assertIn("说话人未知", coordinator.messages[0]["content"][0]["text"])

        client.raw.append("新的消息")
        self.assertEqual(await coordinator.check_once(), text_result("收到"))

    async def test_execution_failure_retries_same_component_delta(self):
        client = FakeClient([])
        attempts = 0

        async def initialize_messages(_raw):
            return []

        async def execute(_messages):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise RuntimeError("发送失败")
            return text_result("收到")

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            execute_turn=execute,
        )
        await coordinator.initialize()
        client.raw.append("请确认")
        with self.assertRaises(RuntimeError):
            await coordinator.check_once()
        self.assertEqual(await coordinator.check_once(), text_result("收到"))

    async def test_mixed_actions_preserve_order_and_predict_echoes(self):
        client = FakeClient([])

        async def initialize_messages(_raw):
            return []

        mixed = ReplyTurnResult(
            actions=(
                SentAction("text", "先看看", "先看看"),
                SentAction("image", "[发送图片：点头]", "[图片]", "id-1"),
                SentAction("text", "就这个", "就这个"),
            )
        )

        async def execute(_messages):
            return mixed

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            execute_turn=execute,
        )
        await coordinator.initialize()
        client.raw.append("哪个好")
        self.assertEqual(await coordinator.check_once(), mixed)
        self.assertEqual(
            [m["content"][0]["text"] for m in coordinator.messages],
            ["哪个好", "先看看", "[发送图片：点头]", "就这个"],
        )

        client.raw.extend(["先看看", "[图片]", "就这个"])
        self.assertIsNone(await coordinator.check_once())

    async def test_skip_consumes_incoming_without_assistant_message(self):
        client = FakeClient([])

        async def initialize_messages(_raw):
            return []

        async def execute(_messages):
            return ReplyTurnResult(skipped=True)

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            execute_turn=execute,
        )
        await coordinator.initialize()
        client.raw.append("知道了")
        result = await coordinator.check_once()
        self.assertTrue(result.skipped)
        self.assertEqual(len(coordinator.messages), 1)
        self.assertEqual(coordinator.messages[0]["role"], "user")
        self.assertIsNone(await coordinator.check_once())

    async def test_partial_success_is_committed(self):
        client = FakeClient([])

        async def initialize_messages(_raw):
            return []

        async def execute(_messages):
            return text_result("已发出的部分", partial_error="后续图片失败")

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            execute_turn=execute,
        )
        await coordinator.initialize()
        client.raw.append("继续")
        result = await coordinator.check_once()
        self.assertEqual(result.partial_error, "后续图片失败")
        client.raw.append("已发出的部分")
        self.assertIsNone(await coordinator.check_once())

    async def test_enriches_only_the_new_delta_before_execution(self):
        client = FakeClient([])
        received = []

        async def initialize_messages(_raw):
            return []

        async def enrich(items):
            self.assertEqual(items, ("看这个", "[图片]"))
            return ["看这个", "[图片：小猫点头]"]

        async def execute(messages):
            received.append(messages[-1]["content"][0]["text"])
            return ReplyTurnResult(skipped=True)

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            enrich_incoming=enrich,
            execute_turn=execute,
        )
        await coordinator.initialize()
        client.raw.extend(["看这个", "[图片]"])
        await coordinator.check_once()
        self.assertEqual(received, ["看这个\n[图片：小猫点头]"])

    async def test_history_is_bounded(self):
        client = FakeClient([])

        async def initialize_messages(_raw):
            return []

        async def execute(_messages):
            return text_result("ok")

        coordinator = AutoReplyCoordinator(
            read_raw=client.read,
            read_initial_messages=initialize_messages,
            execute_turn=execute,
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
