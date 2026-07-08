import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

os.environ.setdefault("QWEN_API_KEY", "test")
os.environ.setdefault("QWEN_BASE_URL", "https://example.invalid/v1")

from agents.model_settings import ModelSettings
from agents.tool_context import ToolContext

from src.agent.reply import ReplyAgentExecutor, send_image, send_text, skip_reply
from src.image_catalog import ImageCatalog
from src.reply_types import ReplyRunContext, SentAction


class FakeWeChat:
    def __init__(self):
        self.sent = []
        self.fail_text = False
        self.fail_image = False

    def send_text(self, contact, text):
        if self.fail_text:
            return False
        self.sent.append(("text", contact, text))
        return True

    def send_image(self, contact, path):
        if self.fail_image:
            return False
        self.sent.append(("image", contact, path))
        return True


def tool_context(runtime, name, arguments):
    payload = json.dumps(arguments, ensure_ascii=False)
    return ToolContext(
        context=runtime,
        tool_name=name,
        tool_call_id=f"call-{name}",
        tool_arguments=payload,
    ), payload


class ReplyToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_text_and_image_tools_record_ordered_actions(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "contact" / "image.png"
            image_path.parent.mkdir()
            image_path.write_bytes(b"image")
            catalog = ImageCatalog(temp_dir)

            async def describe(_path):
                return "小猫点头"

            await catalog.describe_image(image_path, describe)
            image_id = catalog.list_page(1)["items"][0]["image_id"]
            wechat = FakeWeChat()
            runtime = ReplyRunContext("联系人", wechat, catalog, [])

            ctx, payload = tool_context(runtime, "send_text", {"text": "先看这个"})
            self.assertEqual(await send_text.on_invoke_tool(ctx, payload), "文字已发送")
            ctx, payload = tool_context(runtime, "send_image", {"image_id": image_id})
            self.assertEqual(await send_image.on_invoke_tool(ctx, payload), "图片已发送")

            self.assertEqual([action.kind for action in runtime.ledger.actions], ["text", "image"])
            self.assertEqual(runtime.ledger.actions[1].raw_echo, "[图片]")
            self.assertEqual(
                runtime.ledger.actions[1].history_text, "[发送图片：小猫点头]"
            )
            self.assertEqual([item[0] for item in wechat.sent], ["text", "image"])

    async def test_skip_is_terminal_and_cannot_follow_a_send(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime = ReplyRunContext(
                "联系人", FakeWeChat(), ImageCatalog(temp_dir), []
            )
            ctx, payload = tool_context(runtime, "skip_reply", {"reason": "对话收尾"})
            self.assertEqual(
                await skip_reply.on_invoke_tool(ctx, payload), "本轮已明确跳过"
            )
            self.assertTrue(runtime.ledger.skipped)

            ctx, payload = tool_context(runtime, "send_text", {"text": "又回复"})
            output = await send_text.on_invoke_tool(ctx, payload)
            self.assertIn("已经选择跳过", output)
            self.assertEqual(runtime.ledger.actions, [])

    async def test_ledger_limits_successful_actions_to_four(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            runtime = ReplyRunContext(
                "联系人", FakeWeChat(), ImageCatalog(temp_dir), []
            )
            for index in range(4):
                ctx, payload = tool_context(
                    runtime, "send_text", {"text": f"message-{index}"}
                )
                await send_text.on_invoke_tool(ctx, payload)

            ctx, payload = tool_context(runtime, "send_text", {"text": "fifth"})
            output = await send_text.on_invoke_tool(ctx, payload)
            self.assertIn("最多发送 4 条", output)
            self.assertEqual(len(runtime.ledger.actions), 4)
            self.assertEqual(len(runtime.wechat.sent), 4)


class ReplyExecutorTests(unittest.IsolatedAsyncioTestCase):
    def make_executor(self):
        return ReplyAgentExecutor(
            model="test-model",
            base_settings=ModelSettings(),
            planner_prompt="plan",
            text_prompt="text",
            image_prompt="image",
        )

    async def test_graph_exposes_expected_tools_and_disables_parallel_calls(self):
        executor = self.make_executor()
        self.assertEqual(
            [tool.name for tool in executor.planner_agent.tools],
            ["text_reply", "image_reply", "skip_reply"],
        )
        self.assertFalse(executor.planner_agent.model_settings.parallel_tool_calls)
        self.assertEqual([tool.name for tool in executor.text_agent.tools], ["send_text"])
        self.assertEqual(
            [tool.name for tool in executor.image_agent.tools],
            ["list_images", "send_image"],
        )

    async def test_partial_actions_are_returned_when_runner_fails(self):
        executor = self.make_executor()

        async def fail_after_send(_agent, _messages, *, context, max_turns):
            self.assertEqual(max_turns, 12)
            context.ledger.record(SentAction("text", "已发送", "已发送"))
            raise RuntimeError("后续执行失败")

        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("src.agent.reply.Runner.run", new=AsyncMock(side_effect=fail_after_send)):
                result = await executor.execute(
                    contact="联系人",
                    wechat=FakeWeChat(),
                    image_catalog=ImageCatalog(temp_dir),
                    messages=[],
                )
        self.assertEqual(result.actions[0].history_text, "已发送")
        self.assertEqual(result.partial_error, "后续执行失败")

    async def test_empty_agent_run_is_rejected(self):
        executor = self.make_executor()
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("src.agent.reply.Runner.run", new=AsyncMock(return_value=None)):
                with self.assertRaisesRegex(RuntimeError, "未发送消息"):
                    await executor.execute(
                        contact="联系人",
                        wechat=FakeWeChat(),
                        image_catalog=ImageCatalog(temp_dir),
                        messages=[],
                    )


if __name__ == "__main__":
    unittest.main()
