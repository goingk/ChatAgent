from pydantic import BaseModel, Field

class ExtractOutput(BaseModel):
    """Structured output for the extract_agent — a list of extracted strings."""
    items: list[str] = Field(description="Extracted others speaking content from the chat screenshot.")