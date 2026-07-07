"""ChatAgent package.

Heavy UI/model imports are lazy so pure coordination code can be tested without
opening WeChat or requiring API credentials.
"""

from typing import Any

__all__ = ["Workflow", "workflow"]


def __getattr__(name: str) -> Any:
    if name in {"Workflow", "workflow"}:
        from src.workflow import Workflow, workflow

        return Workflow if name == "Workflow" else workflow
    raise AttributeError(name)
