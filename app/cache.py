from app import config
from langchain_openai import OpenAIEmbeddings
from langchain_redis import RedisSemanticCache
from langchain_core.outputs import Generation


class ResponseCache:
    def __init__(self):
        settings = config.get_settings()
        self.embedding_model = OpenAIEmbeddings(
            base_url="https://openrouter.ai/api/v1",
            model=settings.embedding_model,
            api_key=settings.openrouter_api_key,
            check_embedding_ctx_length=False
        )

        self.semantic_cache = RedisSemanticCache(
            embeddings=self.embedding_model,
            redis_url=settings.redis_url,
            distance_threshold=0.1,
            ttl=settings.cache_ttl_seconds,
            name="production_api_1_cache"
        )
        self.llm_string = (
            f"production_api_1:agent-v1:{settings.primary_model}:"
            f"{settings.fallback_model}:temperature=0.0"
        )

    def lookup(self, prompt: str) -> str | None:
        generations = self.semantic_cache.lookup(prompt, self.llm_string)
        if not generations:
            return None
        return generations[0].text

    def store(self, prompt: str, response: str) -> None:
        self.semantic_cache.update(
            prompt,
            self.llm_string,
            [Generation(text=response)],
        )
