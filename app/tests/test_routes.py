"""HTTP tests through the real routes. The database is the test database. The LLM is a stub."""

import httpx


FAKE_CPR = "010170-1234"


async def test_topic_lookup_returns_retention_and_sources(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/topics/02.02.00")

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Byggetilladelse"
    assert body["preservation"] == "K"
    assert body["deletion_rule"] == "P1825D"
    assert body["sources"][0]["title"] == "Byggeloven"
    assert body["main_group"]["number"] == "02"


async def test_unknown_topic_gives_404_with_code(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/topics/99.99.99")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


async def test_facet_categories_are_listed(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/facet-categories")

    assert response.status_code == 200
    assert [c["number"] for c in response.json()] == ["A"]


async def test_search_endpoint_ranks_the_title_match_first(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/search", params={"q": "byggetilladelse", "limit": 5})

    assert response.status_code == 200
    assert response.json()[0]["number"] == "02.02.00"


async def test_suggestions_endpoint_returns_reranked_result(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/suggestions/text",
        json={"text": "Byggetilladelse til carport", "count": 2},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "llm"
    assert body["reranked"] is True
    assert len(body["suggestions"]) == 2


async def test_cpr_in_text_gives_422_without_the_number(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/suggestions/text",
        json={"text": f"Sag vedr. {FAKE_CPR}", "count": 3},
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "cpr_found"
    assert body["finding_count"] == 1
    assert "010170" not in response.text
    assert "1234" not in response.text


async def test_count_out_of_range_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/v1/suggestions/text", json={"text": "carport", "count": 0})

    assert response.status_code == 422
