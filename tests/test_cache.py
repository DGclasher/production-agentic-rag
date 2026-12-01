from types import SimpleNamespace

from app import cache as cache_module


class FakeSemanticCache:
    def __init__(self):
        self.entries = {}

    def lookup(self, prompt, llm_string):
        return self.entries.get((prompt, llm_string))

    def update(self, prompt, llm_string, generations):
        self.entries[(prompt, llm_string)] = generations


class TestResponseCache:
    def test_stored_response_is_returned_on_next_lookup(self, monkeypatch):
        settings = SimpleNamespace(
            embedding_model="test-embedding-model",
            openrouter_api_key="test-key",
            redis_url="redis://localhost:6379",
            cache_ttl_seconds=300,
            primary_model="test-primary-model",
            fallback_model="test-fallback-model",
        )
        fake_semantic_cache = FakeSemanticCache()

        monkeypatch.setattr(cache_module.config,
                            "get_settings", lambda: settings)
        monkeypatch.setattr(
            cache_module,
            "OpenAIEmbeddings",
            lambda **kwargs: object(),
        )
        monkeypatch.setattr(
            cache_module,
            "RedisSemanticCache",
            lambda **kwargs: fake_semantic_cache,
        )

        response_cache = cache_module.ResponseCache()
        prompt = "Who is the president of France?"
        response = "The president of France is ..."

        assert response_cache.lookup(prompt) is None

        response_cache.store(prompt, response)

        assert response_cache.lookup(prompt) == response
        assert (prompt, response_cache.llm_string) in fake_semantic_cache.entries
