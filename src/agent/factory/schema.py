from pydantic import BaseModel, Field
from typing import Literal
from openai.types.responses import ResponseInputTextParam


class ExtractMessage(BaseModel):
    role: Literal["user", "assistant"] = Field(description="The role of the message sender.")
    content: list[ResponseInputTextParam] = Field(description="The content of the message, which can include text or image descriptions.")

class ExtractOutput(BaseModel):
    """Structured output for the extract_agent — a list of extracted strings."""
    items: list[ExtractMessage] = Field(description="Extracted speaking content from the chat screenshot.")