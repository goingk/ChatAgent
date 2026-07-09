"""Persistent, global catalog for reusable chat images."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.logging_config import get_logger

logger = get_logger(__name__)


ImageDescriber = Callable[[str], Awaitable[str]]
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
CATALOG_FILENAME = ".image_catalog.json"


@dataclass(frozen=True)
class CatalogImage:
    image_id: str
    description: str
    path: str


class ImageCatalog:
    """Index images below ``base_dir`` by content hash and description."""

    def __init__(self, base_dir: str | os.PathLike[str]) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.catalog_path = self.base_dir / CATALOG_FILENAME
        self._images: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if not self.catalog_path.is_file():
            return
        try:
            payload = json.loads(self.catalog_path.read_text(encoding="utf-8"))
            images = payload.get("images", {})
            if isinstance(images, dict):
                self._images = {
                    str(image_id): {
                        "description": str(record.get("description", "")).strip(),
                        "paths": [str(path) for path in record.get("paths", [])],
                    }
                    for image_id, record in images.items()
                    if isinstance(record, dict)
                }
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            logger.warning(f"图片目录读取失败，将重新扫描: {exc}")
            self._images = {}

    @staticmethod
    def _hash(path: Path) -> str:
        digest = hashlib.md5()
        with path.open("rb") as image_file:
            for chunk in iter(lambda: image_file.read(8192), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _is_catalog_image(self, path: Path) -> bool:
        name = path.name
        try:
            relative_parts = path.resolve().relative_to(self.base_dir).parts
        except ValueError:
            return False
        return (
            path.suffix.lower() in IMAGE_EXTENSIONS
            and not name.startswith(".")
            and name.lower() != "shot.png"
            and not path.stem.lower().endswith("_raw")
            and not any(part.startswith(".") for part in relative_parts)
        )

    def _relative(self, path: Path) -> str:
        resolved = path.resolve()
        try:
            return resolved.relative_to(self.base_dir).as_posix()
        except ValueError as exc:
            raise ValueError("图片必须位于 conservation 目录内") from exc

    def _save(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "images": self._images}
        temp_path = self.catalog_path.with_suffix(self.catalog_path.suffix + ".tmp")
        temp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temp_path, self.catalog_path)

    def scan(self) -> None:
        """Refresh paths while preserving descriptions for known hashes."""
        found: dict[str, list[str]] = {}
        if self.base_dir.is_dir():
            for path in self.base_dir.rglob("*"):
                if not path.is_file() or not self._is_catalog_image(path):
                    continue
                try:
                    image_id = self._hash(path)
                    relative_path = self._relative(path)
                except OSError as exc:
                    logger.warning(f"跳过无法读取的图片 {path}: {exc}")
                    continue
                found.setdefault(image_id, []).append(relative_path)

        refreshed: dict[str, dict[str, Any]] = {}
        for image_id, paths in found.items():
            existing = self._images.get(image_id, {})
            refreshed[image_id] = {
                "description": str(existing.get("description", "")).strip(),
                "paths": sorted(set(paths)),
            }
        if refreshed != self._images:
            self._images = refreshed
            self._save()

    def _register(self, image_path: str | os.PathLike[str]) -> tuple[str, Path]:
        path = Path(image_path).resolve()
        if not path.is_file() or not self._is_catalog_image(path):
            raise ValueError(f"不是可用的图片文件: {path}")
        relative_path = self._relative(path)
        image_id = self._hash(path)
        record = self._images.setdefault(
            image_id, {"description": "", "paths": []}
        )
        paths = record.setdefault("paths", [])
        if relative_path not in paths:
            paths.append(relative_path)
            paths.sort()
            self._save()
        return image_id, path

    async def describe_image(
        self, image_path: str | os.PathLike[str], describer: ImageDescriber
    ) -> str | None:
        """Register one image and fill its missing description."""
        image_id, path = self._register(image_path)
        record = self._images[image_id]
        existing = str(record.get("description", "")).strip()
        if existing:
            return existing

        description = str(await describer(str(path)) or "").strip()
        if not description:
            return None
        record["description"] = description
        self._save()
        return description

    async def backfill(self, describer: ImageDescriber) -> tuple[int, int]:
        """Scan and sequentially describe every image missing metadata."""
        self.scan()
        completed = 0
        failed = 0
        for image_id in sorted(self._images):
            record = self._images[image_id]
            if str(record.get("description", "")).strip():
                continue
            path = self._first_existing_path(record)
            if path is None:
                continue
            try:
                description = str(await describer(str(path)) or "").strip()
            except Exception as exc:
                logger.error(f"图片说明生成失败 {path}: {exc}")
                description = ""
            if description:
                record["description"] = description
                self._save()
                completed += 1
            else:
                failed += 1
        return completed, failed

    def _first_existing_path(self, record: dict[str, Any]) -> Path | None:
        for relative_path in record.get("paths", []):
            path = (self.base_dir / str(relative_path)).resolve()
            try:
                path.relative_to(self.base_dir)
            except ValueError:
                continue
            if path.is_file():
                return path
        return None

    def list_page(self, page: int, page_size: int = 20) -> dict[str, Any]:
        if page < 1:
            raise ValueError("page 必须从 1 开始")
        available = [
            (image_id, str(record.get("description", "")).strip())
            for image_id, record in sorted(self._images.items())
            if str(record.get("description", "")).strip()
            and self._first_existing_path(record) is not None
        ]
        total = len(available)
        total_pages = (total + page_size - 1) // page_size
        start = (page - 1) * page_size
        items = [
            {"image_id": image_id, "description": description}
            for image_id, description in available[start : start + page_size]
        ]
        return {
            "page": page,
            "page_size": page_size,
            "total_items": total,
            "total_pages": total_pages,
            "items": items,
        }

    def resolve(self, image_id: str) -> CatalogImage:
        record = self._images.get(image_id)
        if record is None:
            raise KeyError(f"图库中不存在图片: {image_id}")
        description = str(record.get("description", "")).strip()
        path = self._first_existing_path(record)
        if not description or path is None:
            raise KeyError(f"图片当前不可用: {image_id}")
        return CatalogImage(image_id=image_id, description=description, path=str(path))
