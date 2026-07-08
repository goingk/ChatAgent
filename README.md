# ChatAgent

基于 Windows UI Automation、视觉模型和 OpenAI Agents SDK 的微信自动回复工具。

微信消息组件只能读到气泡内容，不能直接判断说话人。本项目仅在启动时截取一次消息区，通过气泡位于左侧/右侧初始化 `user`/`assistant` 历史。之后轮询只读取组件增量：新增内容记为 `user`，机器人成功发送的内容本地记为 `assistant`。

回复由三个 Agent 协作完成：规划 Agent 根据上下文依次调用文字 Agent、图片 Agent或显式跳过；专门 Agent 再通过 `send_text`、`list_images`、`send_image` 工具直接操作微信。规划 Agent 调用两个专门 Agent 时使用严格 JSON Schema，必须明确本条消息的目的、语气或情绪、动作位置和内容约束，不能传递或改写双方身份。工具严格串行执行，单轮最多成功发送 4 条消息。发送前会定位并聚焦 `chat_input_field`，避免内容被粘贴到错误控件。

双方画像和关系保存在本地 `config/conversations.json`，按微信联系人精确名称匹配。每轮回复前都会检查配置和所选关系提示词是否变化，修改后下一轮生效；同一轮中的三个 Agent 始终使用同一份快照。联系人未配置、配置无效或关系提示词缺失时不会发送消息，也不会退回旧画像或通用关系模板。

为控制上下文 token，自动回复只保留最近 40 条角色消息。普通文字轮询不会截图；检测到新图片时才截图保存、去重并在回复前调用视觉模型生成说明。全局图片库记录在 `conservation/.image_catalog.json`，启动监听前会为缺少说明的存量图片顺序补全元数据，图片 Agent 可以跨会话浏览并复用这些图片。

若初始化截图或视觉模型暂时失败，程序会重试一次；仍失败时使用“说话人未知”的组件历史建立基线并继续监听，不会回复这批旧消息。新图片说明失败时使用 `[图片：暂时无法识别]` 完成本轮，图片会在下次启动时再次尝试补全。

## 使用

要求 Python 3.11、Windows 微信桌面版，且微信已启动并登录。

```powershell
$env:QWEN_API_KEY="你的 API Key"
$env:QWEN_BASE_URL="兼容 OpenAI Responses API 的地址"
uv sync
Copy-Item config/conversations.example.json config/conversations.json
# 编辑 conversations.json，使 contacts 的键与微信联系人名称完全一致
uv run python main.py "联系人名称"
```

常用选项：

```powershell
# 每 5 秒检查一次
uv run python main.py "文件传输助手" --interval 5

# 启动时若最后一条是对方消息，也立即回复
uv run python main.py "文件传输助手" --reply-existing

# 只检查窗口、会话和模型配置，不持续监听
uv run python main.py "文件传输助手" --once

# 使用另一份画像与关系配置
uv run python main.py "联系人名称" --conversation-config D:\private\conversations.json
```

`--conversation-config` 的优先级高于 `CHAT_AGENT_CONFIG` 环境变量；两者都未提供时使用 `config/conversations.json`。其他可用环境变量包括 `CHAT_MODEL`、`IMAGE_MODEL`、`TEMPERATURE`、`IMAGE_TEMPERATURE`、`CONSERVATION_BASE_DIR`。视觉模型必须支持图片输入和结构化输出。

## 画像与关系配置

配置版本当前固定为 `1`。`self_profile` 表示当前微信账号，联系人条目包含 `counterpart_profile` 和 `relationship`。画像必须填写 `name`，其余信息统一放在可扩展的 `attributes` 对象中；关系必须填写：

* `kind`：安全的英文标识，也是关系提示词目录名，例如 `couple`。
* `label`：双方实际关系阶段的自然语言描述。
* `attributes`：其他确实知道、且会影响沟通方式的信息。

首版只支持一对一聊天，不会从聊天内容自动猜测关系，也不支持群成员画像。

## 扩展关系提示词

公共提示词位于 `src/agent/prompt/common/`。每种关系在 `src/agent/prompt/relationships/<kind>/` 下建立目录，其中 `reply.md` 必需，`planner.md` 与 `image_reply.md` 可选。运行时会先加载公共基座，再追加当前关系的同名覆盖层。

仓库只提供从原提示词迁移的 `couple` 场景。需要朋友或亲戚场景时，分别完成 `friend/reply.md` 或 `family/reply.md` 等文件，再把联系人的 `relationship.kind` 改为对应目录名；不要使用空模板。

> UI Automation 依赖微信桌面版的控件名称与类名。微信升级后若提示“未找到必要组件”，需同步更新 `src/chat_client/config/settings.py` 中的映射。
