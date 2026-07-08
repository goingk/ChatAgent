# 关系提示词扩展

每个关系类型使用安全的英文目录名，并与会话配置中的 `relationship.kind` 完全一致，例如 `friend` 或 `family`。

关系目录必须提供 `reply.md`；`planner.md` 和 `image_reply.md` 为可选覆盖层。运行时会先加载 `prompt/common/` 中的公共基座，再追加当前关系目录中的同名文件。

不要创建空的关系模板。只有完成相应场景提示词后，才在会话配置中使用该关系类型。
