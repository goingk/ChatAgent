# ChatAgent

基于 Windows UI Automation、视觉模型和 OpenAI Agents SDK 的微信自动回复工具。

微信消息组件只能读到气泡内容，不能直接判断说话人。本项目仅在启动时截取一次消息区，通过气泡位于左侧/右侧初始化 `user`/`assistant` 历史。之后轮询只读取组件增量：新增内容记为 `user`，机器人成功发送的内容本地记为 `assistant`。

回复由三个 Agent 协作完成：规划 Agent 根据上下文依次调用文字 Agent、图片 Agent或显式跳过；专门 Agent 再通过 `send_text`、`list_images`、`send_image` 工具直接操作微信。工具严格串行执行，单轮最多成功发送 4 条消息。发送前会定位并聚焦 `chat_input_field`，避免内容被粘贴到错误控件。

为控制上下文 token，自动回复只保留最近 40 条角色消息。普通文字轮询不会截图；检测到新图片时才截图保存、去重并在回复前调用视觉模型生成说明。全局图片库记录在 `conservation/.image_catalog.json`，启动监听前会为缺少说明的存量图片顺序补全元数据，图片 Agent 可以跨会话浏览并复用这些图片。

若初始化截图或视觉模型暂时失败，程序会重试一次；仍失败时使用“说话人未知”的组件历史建立基线并继续监听，不会回复这批旧消息。新图片说明失败时使用 `[图片：暂时无法识别]` 完成本轮，图片会在下次启动时再次尝试补全。

## 使用

要求 Python 3.11、Windows 微信桌面版，且微信已启动并登录。

```powershell
$env:QWEN_API_KEY="你的 API Key"
$env:QWEN_BASE_URL="兼容 OpenAI Responses API 的地址"
uv sync
uv run python main.py "联系人或群聊名称"
```

常用选项：

```powershell
# 每 5 秒检查一次
uv run python main.py "文件传输助手" --interval 5

# 启动时若最后一条是对方消息，也立即回复
uv run python main.py "文件传输助手" --reply-existing

# 只检查窗口、会话和模型配置，不持续监听
uv run python main.py "文件传输助手" --once
```

可用环境变量：`CHAT_MODEL`、`IMAGE_MODEL`、`TEMPERATURE`、`IMAGE_TEMPERATURE`、`CONSERVATION_BASE_DIR`。视觉模型必须支持图片输入和结构化输出。

> UI Automation 依赖微信桌面版的控件名称与类名。微信升级后若提示“未找到必要组件”，需同步更新 `src/chat_client/config/settings.py` 中的映射。
