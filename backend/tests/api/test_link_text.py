from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from truthline_backend.api.app import app, get_link_reader_factory
from truthline_backend.pipeline.models import LinkText
from truthline_backend.pipeline.tavily_link_reader import LinkError


class FakeReader:
    def __init__(self, error: LinkError | None = None) -> None:
        self.urls: list[str] = []
        self._error = error

    async def read(self, url: str) -> LinkText:
        self.urls.append(url)
        if self._error:
            raise self._error
        return LinkText(title="A page", text="Some text.", total_chars=99)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def use(reader: FakeReader) -> None:
    app.dependency_overrides[get_link_reader_factory] = lambda: lambda: reader


def test_returns_the_text_in_camel_case(client: TestClient):
    reader = FakeReader()
    use(reader)

    response = client.post("/link-text", json={"url": "https://example.com/a"})

    assert response.status_code == 200
    assert response.json() == {
        "title": "A page",
        "text": "Some text.",
        "totalChars": 99,
    }
    assert reader.urls == ["https://example.com/a"]


def test_a_link_that_cannot_be_read_says_why(client: TestClient):
    use(FakeReader(LinkError("That video has no transcript to check.")))

    response = client.post("/link-text", json={"url": "https://youtu.be/a"})

    assert response.status_code == 502
    assert response.json()["detail"] == "That video has no transcript to check."


@pytest.mark.parametrize(
    "url", ["not a link", "ftp://example.com/a", "file:///etc/passwd"]
)
def test_anything_but_a_web_link_is_refused(client: TestClient, url: str):
    reader = FakeReader()
    use(reader)

    response = client.post("/link-text", json={"url": url})

    assert response.status_code == 422
    assert reader.urls == []
