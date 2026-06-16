from openai import AsyncOpenAI
from agents import OpenAIResponsesModel
import src.agent.config.settings as settings


def _patch_extra_body(client: AsyncOpenAI, extra_body: dict) -> AsyncOpenAI:
    """Inject extra_body into every responses.create() call."""
    if not extra_body:
        return client
    original = client.responses.create

    async def patched(*args, **kwargs):
        body = kwargs.setdefault("extra_body", {})
        body.update(extra_body)
        return await original(*args, **kwargs)

    client.responses.create = patched
    return client


class ModelFactory:
    def __init__(self):
        self._client = AsyncOpenAI(
            api_key=settings.QWEN_API_KEY,
            base_url=settings.QWEN_BASE_URL,
        )
        self.chat_model = self._get_chat_model()
        self.image_model = self._get_image_model()

    def _get_chat_model(self):
        client = (
            _patch_extra_body(self._client, settings.EXTRA_BODY)
            if settings.EXTRA_BODY
            else self._client
        )
        return OpenAIResponsesModel(
            model=settings.CHAT_MODEL,
            openai_client=client,
        )

    def _get_image_model(self):
        return OpenAIResponsesModel(
            model=settings.IMAGE_MODEL,
            openai_client=self._client,
        )
