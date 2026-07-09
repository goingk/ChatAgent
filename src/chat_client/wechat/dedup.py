"""图片去重管理器 —— 基于 MD5 内容哈希，跨会话持久化。"""

import os
import json
import hashlib
from typing import Dict

from src.logging_config import get_logger

logger = get_logger(__name__)


class ImageDedupManager:
    """管理聊天图片的 MD5 去重与持久化映射。

    用法::

        dedup = ImageDedupManager(base_dir="conservation")
        filename = dedup.dedup(temp_path, chat_obj="张三")
    """

    def __init__(self, base_dir: str | None = None) -> None:
        if base_dir is None:
            base_dir = os.getenv("CONSERVATION_BASE_DIR", "conservation")
        self._base_dir = base_dir
        self._hash_maps: Dict[str, Dict[str, str]] = {}  # chat_obj → {md5: filename}

    # ------------------------------------------------------------------ public API

    def dedup(self, filepath: str, chat_obj: str) -> str:
        """对已截图文件做 MD5 去重，返回最终文件名（如 ``'abc123.png'``）。

        若图片已存在：删除 *filepath*，返回已记录的文件名。
        若图片为新图：将 *filepath* 保留在原位，记录映射并持久化。
        """
        self._ensure_loaded(chat_obj)
        hash_map = self._hash_maps[chat_obj]

        file_hash = self._compute_md5(filepath)

        if file_hash in hash_map:
            os.remove(filepath)
            logger.debug(f"图片已存在，删除重复文件: {filepath}，返回已记录文件名: {hash_map[file_hash]}")
            return hash_map[file_hash]

        # 新图：使用文件自身的 basename 作为记录名
        filename = os.path.basename(filepath)
        hash_map[file_hash] = filename
        self._persist(chat_obj)
        return filename

    # --------------------------------------------------------------- private helpers

    @staticmethod
    def _compute_md5(filepath: str) -> str:
        """8 KB 分块读取，返回 MD5 十六进制摘要。"""
        h = hashlib.md5()
        with open(filepath, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()

    def _hash_file_path(self, chat_obj: str) -> str:
        return os.path.join(self._base_dir, chat_obj, ".image_hashes.json")

    def _ensure_loaded(self, chat_obj: str) -> None:
        if chat_obj in self._hash_maps:
            return
        hash_file = self._hash_file_path(chat_obj)
        if not os.path.exists(hash_file):
            self._hash_maps[chat_obj] = {}
            return
        try:
            with open(hash_file, "r", encoding="utf-8") as f:
                self._hash_maps[chat_obj] = json.load(f)
        except (json.JSONDecodeError, IOError) as e:
            logger.warning(f"图片哈希映射文件损坏，将重新构建: {e}")
            self._hash_maps[chat_obj] = {}

    def _persist(self, chat_obj: str) -> None:
        hash_map = self._hash_maps.get(chat_obj, {})
        if not hash_map:
            return
        hash_file = self._hash_file_path(chat_obj)
        os.makedirs(os.path.dirname(hash_file), exist_ok=True)
        with open(hash_file, "w", encoding="utf-8") as f:
            json.dump(hash_map, f, ensure_ascii=False, indent=2)
