"""Headlines: the only thing kept per visitor's request, so it has to stay small."""
from app.core.news_fetcher import NewsFetcher

from tests.fakes import run


class Answer:
    text = "<item><title>Rain expected - The Paper</title><link>https://example.test/1</link></item>"

    def raise_for_status(self):
        pass


class Client:
    async def get(self, url):
        return Answer()


def test_only_the_latest_titles_are_kept():
    news = NewsFetcher()

    async def many():
        for i in range(news.CACHE_ENTRIES + 50):
            await news._fetch(Client(), f"title {i}")

    run(many())
    assert len(news._cache) == news.CACHE_ENTRIES and "title 0" not in news._cache
    assert news._cached(f"title {news.CACHE_ENTRIES + 49}")[0].source == "The Paper"
