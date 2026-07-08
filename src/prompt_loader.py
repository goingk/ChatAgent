"""Compose common and relationship-specific prompts into per-turn snapshots."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


_SAFE_KIND = re.compile(r"^[a-z][a-z0-9_-]*$")


class PromptBundleError(RuntimeError):
    """Raised when a relationship prompt bundle is missing or invalid."""


@dataclass(frozen=True)
class PromptBundle:
    relationship_kind: str
    planner: str
    reply: str
    image_reply: str


class PromptBundleProvider:
    """Load a consistent prompt snapshot and refresh it when files change."""

    def __init__(self, prompt_dir: str | Path) -> None:
        self.prompt_dir = Path(prompt_dir)
        self._cache: dict[
            str, tuple[tuple[tuple[int, int, int] | None, ...], PromptBundle]
        ] = {}

    @staticmethod
    def _signature(path: Path) -> tuple[int, int, int] | None:
        try:
            stat = path.stat()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise PromptBundleError(f"无法检查提示词文件 {path}: {exc}") from exc
        return stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size

    @staticmethod
    def _read_required(path: Path) -> str:
        try:
            content = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise PromptBundleError(f"无法读取必需的提示词文件 {path}: {exc}") from exc
        if not content:
            raise PromptBundleError(f"必需的提示词文件为空: {path}")
        return content

    @staticmethod
    def _read_optional(path: Path) -> str | None:
        if not path.is_file():
            return None
        try:
            content = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise PromptBundleError(f"无法读取提示词文件 {path}: {exc}") from exc
        return content or None

    @staticmethod
    def _compose(common: str, overlay: str | None) -> str:
        if not overlay:
            return common.rstrip() + "\n"
        return (
            common.rstrip()
            + "\n\n# 当前关系场景补充\n\n"
            + overlay.rstrip()
            + "\n"
        )

    def load(self, relationship_kind: str) -> PromptBundle:
        if not _SAFE_KIND.fullmatch(relationship_kind):
            raise PromptBundleError(f"非法的关系提示词标识: {relationship_kind!r}")

        common_dir = self.prompt_dir / "common"
        relationship_dir = self.prompt_dir / "relationships" / relationship_kind
        paths = (
            common_dir / "planner.md",
            common_dir / "reply.md",
            common_dir / "image_reply.md",
            relationship_dir / "planner.md",
            relationship_dir / "reply.md",
            relationship_dir / "image_reply.md",
        )
        signatures = tuple(self._signature(path) for path in paths)
        if signatures[4] is None:
            raise PromptBundleError(
                f"关系 {relationship_kind!r} 缺少必需提示词: {paths[4]}"
            )

        cached = self._cache.get(relationship_kind)
        if cached is not None and cached[0] == signatures:
            return cached[1]

        planner_common = self._read_required(paths[0])
        reply_common = self._read_required(paths[1])
        image_common = self._read_required(paths[2])
        planner_overlay = self._read_optional(paths[3])
        reply_overlay = self._read_required(paths[4])
        image_overlay = self._read_optional(paths[5])

        # Refuse a torn snapshot if a file changed while the bundle was read.
        final_signatures = tuple(self._signature(path) for path in paths)
        if final_signatures != signatures:
            raise PromptBundleError("提示词文件在读取过程中发生变化，请重试本轮")

        bundle = PromptBundle(
            relationship_kind=relationship_kind,
            planner=self._compose(planner_common, planner_overlay),
            reply=self._compose(reply_common, reply_overlay),
            image_reply=self._compose(image_common, image_overlay),
        )
        self._cache[relationship_kind] = (signatures, bundle)
        return bundle
