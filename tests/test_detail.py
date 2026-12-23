"""Unit tests for business detail / insight session isolation + reviews verb path."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from zeus_client.application.data_verb import VerbResult

from local_guide.detail import (
    _isolated_detail_chat_id,
    _review_row_to_ui,
    fetch_business_reviews,
    fetch_business_via_find,
    get_business,
    normalize_yelp_business_id,
    normalize_yelp_user_id,
    parse_insight_answer,
    review_fetch_window,
    review_page_has_more,
    run_business_insight,
    yelp_user_doc_key,
)


def test_parse_insight_sections():
    answer = """
Summary of reviews.

**The Good**
- Excellent espresso
- Friendly staff

**The Bad**
- Limited seating

**Best For**
- Solo work sessions
- Casual dates
"""
    parsed = parse_insight_answer(answer)
    assert "Excellent espresso" in parsed["the_good"]
    assert "Limited seating" in parsed["the_bad"]
    assert any("work" in x.lower() or "Solo" in x for x in parsed["best_for"])


def test_parse_insight_json_fence_with_summary_markdown():
    answer = '''```json
{
  "summary": "Intro line.\\n\\n**The Good**\\n- Fresh sushi\\n- Friendly service\\n\\n**The Bad**\\n- Pricey\\n\\n**Best For**\\n- Date night",
  "confidence": "high"
}
```'''
    parsed = parse_insight_answer(answer)
    assert any("sushi" in x.lower() for x in parsed["the_good"])
    assert any("riendly" in x.lower() or "service" in x.lower() for x in parsed["the_good"])
    assert any("ricey" in x.lower() or "Pricey" in x for x in parsed["the_bad"])
    assert any("date" in x.lower() for x in parsed["best_for"])


def test_parse_insight_truncated_json_peels_summary():
    # Live ai_process sometimes returns a fenced JSON object cut mid-stream.
    answer = (
        '```json\n{\n  "summary": "Hi.\\n\\n**The Good**\\n- Great rolls\\n\\n'
        '**The Bad**\\n- Slow service\\n\\n**Best For**\\n- Lunch",\n  "confidence": "hi'
    )
    parsed = parse_insight_answer(answer)
    assert any("rolls" in x.lower() for x in parsed["the_good"])
    assert any("slow" in x.lower() for x in parsed["the_bad"])
    assert any("unch" in x.lower() for x in parsed["best_for"])


def test_isolated_detail_chat_id_prefix():
    a = _isolated_detail_chat_id()
    b = _isolated_detail_chat_id()
    assert a.startswith("detail_")
    assert b.startswith("detail_")
    assert a != b


def test_normalize_yelp_business_id_strips_biz_prefix():
    assert normalize_yelp_business_id("biz:abc123") == "abc123"
    assert normalize_yelp_business_id("abc123") == "abc123"
    assert normalize_yelp_business_id("  biz:x  ") == "x"


def test_normalize_yelp_user_id_and_doc_key():
    assert normalize_yelp_user_id("user:abc") == "abc"
    assert normalize_yelp_user_id("abc") == "abc"
    assert yelp_user_doc_key("N-BU6kAHGxm3Fd4hpNHcjA") == "user:N-BU6kAHGxm3Fd4hpNHcjA"
    assert yelp_user_doc_key("user:N-BU6kAHGxm3Fd4hpNHcjA") == "user:N-BU6kAHGxm3Fd4hpNHcjA"


def test_review_row_to_ui_maps_fields():
    row = {
        "user_id": "user_short",
        "stars": 4,
        "text": "Great tacos",
        "date": "2018-01-02 12:00:00",
        "review_id": "revXYZ",
    }
    ui = _review_row_to_ui(row)
    assert ui["author"] == "user_short"
    assert ui["stars"] == "4"
    assert ui["text"] == "Great tacos"
    assert ui["date"].startswith("2018")
    assert ui["review_id"] == "revXYZ"
    assert ui["user_id"] == "user_short"
    assert ui["user_review_count"] == ""


def test_review_row_to_ui_prefers_joined_user_name():
    row = {
        "user_id": "N-BU6kAHGxm3Fd4hpNHcjA",
        "stars": 5,
        "text": "Loved it",
        "date": "2020-01-01",
        "review_id": "r1",
    }
    user = {
        "user_id": "N-BU6kAHGxm3Fd4hpNHcjA",
        "name": "Alex",
        "review_count": 142,
        "average_stars": 3.8,
        "yelping_since": "2012-03-01",
    }
    ui = _review_row_to_ui(row, user=user)
    assert ui["author"] == "Alex"
    assert ui["user_id"] == "N-BU6kAHGxm3Fd4hpNHcjA"
    assert ui["user_review_count"] == "142"
    assert ui["user_average_stars"] == "3.8"
    assert ui["yelping_since"].startswith("2012")


def test_review_row_to_ui_long_user_id_becomes_reviewer():
    row = {
        "user_id": "N-BU6kAHGxm3Fd4hpNHcjA",
        "stars": 1,
        "text": "meh",
        "date": "2011-01-01",
        "review_id": "r2",
    }
    ui = _review_row_to_ui(row)
    assert ui["author"] == "Reviewer"
    assert ui["user_id"] == "N-BU6kAHGxm3Fd4hpNHcjA"


@pytest.mark.asyncio
async def test_get_business_uses_find_not_agent(monkeypatch):
    """Detail seed must not call run_search / discovery chat plane."""
    search_calls: list = []

    async def fake_search(*args, **kwargs):
        search_calls.append((args, kwargs))
        raise AssertionError("get_business must not call run_search")

    async def fake_find(business_id: str):
        assert business_id == "1dSKEitDDgIkaApe6UNMSA"
        return {
            "business": {
                "name": "The Pepper Pott",
                "description": "Caribbean",
                "image": "",
                "business_id": "biz:1dSKEitDDgIkaApe6UNMSA",
                "city": "Tampa",
                "state": "FL",
                "rating": "4.5",
            },
            "business_id": "1dSKEitDDgIkaApe6UNMSA",
            "source": "zeus_find+n1ql",
            "sources": ["zeus_find", "n1ql_hydrate"],
            "req_id": "req_biz",
            "ai_process_result": False,
            "chat_id": None,
            "error": None,
        }

    monkeypatch.setattr("local_guide.detail.run_search", fake_search)
    monkeypatch.setattr("local_guide.detail.fetch_business_via_find", fake_find)
    monkeypatch.setattr("local_guide.detail.find_cached_business", lambda _bid: None)

    out = await get_business(
        "1dSKEitDDgIkaApe6UNMSA",
        chat_id="yelp_discovery_shared",
    )
    assert search_calls == []
    assert out["business"]["name"] == "The Pepper Pott"
    assert out["source"] == "zeus_find+n1ql"
    assert out["chat_id"] is None
    assert out["ai_process_result"] is False
    assert out.get("req_id") == "req_biz"


@pytest.mark.asyncio
async def test_get_business_prefers_cache(monkeypatch):
    async def boom(_bid):
        raise AssertionError("should not find when cache hits")

    monkeypatch.setattr(
        "local_guide.detail.find_cached_business",
        lambda _bid: {
            "name": "Cached Cafe",
            "business_id": "biz:c1",
            "description": "",
            "image": "",
        },
    )
    monkeypatch.setattr("local_guide.detail.fetch_business_via_find", boom)
    out = await get_business("biz:c1", chat_id="ignored")
    assert out["source"] == "cache"
    assert out["business"]["name"] == "Cached Cafe"
    assert out["chat_id"] is None


@pytest.mark.asyncio
async def test_insight_ignores_discovery_chat_id(monkeypatch):
    captured: dict = {}

    async def fake_search(query, chat_id=None, *, ai_process_result=False):
        captured["chat_id"] = chat_id
        captured["ai_process_result"] = ai_process_result
        captured["query"] = query
        return {
            "chat_id": chat_id,
            "answer": "**The Good**\n- Great food\n\n**The Bad**\n- Busy\n\n**Best For**\n- Lunch",
            "results": [],
            "structured_response": {"zeus_data": []},
            "trace": {"steps": []},
            "tool_order": {"v1": [], "v2": []},
            "session_id": "sess_insight",
            "session_round": 1,
        }

    async def fake_reviews(business_id, *, limit=20):
        return {
            "business_id": business_id,
            "reviews": [
                {
                    "author": "Reviewer",
                    "stars": "5",
                    "text": "Loved it",
                    "date": "2020-01-01",
                }
            ],
            "count": 1,
            "source": "zeus_find+n1ql",
        }

    monkeypatch.setattr("local_guide.detail.run_search", fake_search)
    monkeypatch.setattr("local_guide.detail.fetch_business_reviews", fake_reviews)
    monkeypatch.setattr(
        "local_guide.detail.find_cached_business",
        lambda _bid: {"name": "The Pepper Pott", "business_id": "biz:x"},
    )

    out = await run_business_insight("biz:x", chat_id="yelp_from_landing")
    assert captured["chat_id"] != "yelp_from_landing"
    assert str(captured["chat_id"]).startswith("detail_")
    # Insight must use Ask AI plane (second LLM pass), not cheap search envelope.
    assert captured["ai_process_result"] is True
    assert "Loved it" in captured["query"]
    assert "The Good" in captured["query"] or "**The Good**" in captured["query"]
    assert "Great food" in out["the_good"]
    assert out["session_id"] == "sess_insight"
    assert out["reviews"][0]["text"] == "Loved it"
    assert out["reviews_source"] == "zeus_find+n1ql"
    assert out["ai_process_result"] is True


def test_format_reviews_for_insight_prompt_truncates():
    from local_guide.detail import _format_reviews_for_insight_prompt

    long = "x" * 800
    text = _format_reviews_for_insight_prompt(
        [{"author": "A", "stars": "5", "text": long, "date": "2020-01-01"}],
        max_chars_each=50,
    )
    assert "5★" in text
    assert "A" in text
    assert "…" in text
    assert len(text) < 200


@pytest.mark.asyncio
async def test_api_insight_ignores_body_chat_id(monkeypatch, client):
    captured: dict = {}

    async def fake_insight(business_id, chat_id=None):
        captured["business_id"] = business_id
        captured["chat_id_arg"] = chat_id
        return {
            "business_id": business_id,
            "business": None,
            "summary": "ok",
            "the_good": [],
            "the_bad": [],
            "best_for": [],
            "reviews": [],
            "chat_id": "detail_abc",
            "trace": {},
            "answer": "ok",
            "session_id": "sess_x",
            "session_round": 1,
        }

    monkeypatch.setattr("local_guide.app.run_business_insight", fake_insight)
    res = client.post(
        "/api/business/biz%3Aabc/insight",
        json={"chat_id": "yelp_should_not_bind_session"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["chat_id"] == "detail_abc"
    # API still forwards the body value into the helper; helper isolates internally.
    assert captured["chat_id_arg"] == "yelp_should_not_bind_session"


@pytest.mark.asyncio
async def test_fetch_business_via_find_uses_find_verb(monkeypatch):
    calls: list[tuple] = []

    def verb_ok(name: str, body: dict) -> VerbResult:
        return VerbResult(
            verb=name,
            ok=True,
            status_code=200,
            req_id="r1",
            body=body,
            error=None,
        )

    class Data:
        async def find(self, body, **kwargs):
            calls.append(("find", body))
            assert body["entity_type"] == "Business"
            assert body["where"]["business_id"] == "-4dYswJy7SPcbcERvitmIg"
            assert body["limit"] == 1
            return verb_ok(
                "find",
                {
                    "result": {
                        "node_ids": ["file::a0b82eb7dd1d0e83"],
                        "items": [
                            {
                                "doc_key": "biz:-4dYswJy7SPcbcERvitmIg",
                                "source": "biz:-4dYswJy7SPcbcERvitmIg",
                                "name": "Pathmark",
                                "type": "Business",
                            }
                        ],
                    }
                },
            )

        async def verb(self, name, body, **kwargs):
            calls.append((name, body))
            if name == "project":
                return verb_ok("project", {"result": {"rows": []}})
            raise AssertionError(f"unexpected verb {name}")

    async def fake_n1ql(cb, bucket, scope, collection, keys, **kwargs):
        assert keys == [
            "biz:yelp:-4dYswJy7SPcbcERvitmIg",
            "biz:-4dYswJy7SPcbcERvitmIg",
        ]
        assert bucket == "yelp-data"
        return [
            {
                "doc_key": "biz:-4dYswJy7SPcbcERvitmIg",
                "name": "Pathmark",
                "city": "Philadelphia",
                "state": "PA",
                "stars": 2.5,
                "review_count": 34,
                "categories": "Food, Grocery",
                "address": "3021 Grays Ferry Ave",
                "latitude": 39.9404026,
                "longitude": -75.1932966,
                "business_id": "-4dYswJy7SPcbcERvitmIg",
                "is_open": 0,
                "attributes": {"RestaurantsPriceRange2": "2"},
            }
        ]

    async def fake_runtime():
        return SimpleNamespace(
            config=SimpleNamespace(
                target=SimpleNamespace(bucket="yelp-data", scope="_default", collection="_default"),
                settings=SimpleNamespace(mode="analytics"),
            ),
            data=Data(),
        )

    monkeypatch.setenv("COUCHBASE_QUERY_URL", "http://127.0.0.1:8093")
    monkeypatch.setattr("local_guide.detail.get_runtime", fake_runtime)
    monkeypatch.setattr("local_guide.detail.n1ql_hydrate_keys", fake_n1ql)

    out = await fetch_business_via_find("biz:-4dYswJy7SPcbcERvitmIg")
    assert calls and calls[0][0] == "find"
    assert out["source"] == "zeus_find+n1ql"
    assert out["business"]["name"] == "Pathmark"
    assert out["business"]["city"] == "Philadelphia"
    assert out["business"]["price"] == "$$"
    assert out["business"]["rating"] == "2.5"
    assert out["ai_process_result"] is False
    assert out["error"] is None


@pytest.mark.asyncio
async def test_fetch_business_reviews_uses_find_verb(monkeypatch):
    calls: list[tuple] = []

    def verb_ok(name: str, body: dict) -> VerbResult:
        return VerbResult(
            verb=name,
            ok=True,
            status_code=200,
            req_id="r1",
            body=body,
            error=None,
        )

    class Data:
        async def find(self, body, **kwargs):
            calls.append(("find", body))
            assert body["entity_type"] == "Review"
            assert body["where"]["business_id"] == "bdth7r1brx9yRU7sYwF9jQ"
            return verb_ok(
                "find",
                {
                    "result": {
                        "node_ids": ["file::aaa"],
                        "items": [
                            {
                                "doc_key": "rev:Fo0Io6wKKac9rDzFFAHUzg",
                                "source": "rev:Fo0Io6wKKac9rDzFFAHUzg",
                                "type": "Review",
                            }
                        ],
                    }
                },
            )

        async def verb(self, name, body, **kwargs):
            calls.append((name, body))
            if name == "project":
                return verb_ok("project", {"result": {"rows": []}})
            raise AssertionError(f"unexpected verb {name}")

    async def fake_n1ql(cb, bucket, scope, collection, keys, **kwargs):
        assert bucket == "yelp-data"
        # First call: review docs; second: user docs.
        if keys and str(keys[0]).startswith("rev:"):
            assert keys == ["rev:Fo0Io6wKKac9rDzFFAHUzg"]
            return [
                {
                    "doc_key": "rev:Fo0Io6wKKac9rDzFFAHUzg",
                    "text": "Ok, so they have GREAT sushi.",
                    "stars": 1,
                    "date": "2011-04-01 13:11:37",
                    "user_id": "N-BU6kAHGxm3Fd4hpNHcjA",
                    "business_id": "bdth7r1brx9yRU7sYwF9jQ",
                    "review_id": "Fo0Io6wKKac9rDzFFAHUzg",
                }
            ]
        if keys and str(keys[0]).startswith("user:"):
            assert keys == ["user:N-BU6kAHGxm3Fd4hpNHcjA"]
            return [
                {
                    "doc_key": "user:N-BU6kAHGxm3Fd4hpNHcjA",
                    "user_id": "N-BU6kAHGxm3Fd4hpNHcjA",
                    "name": "SushiFan",
                    "review_count": 88,
                    "average_stars": 3.2,
                    "yelping_since": "2010-01-01",
                }
            ]
        return []

    async def fake_runtime():
        return SimpleNamespace(
            config=SimpleNamespace(
                target=SimpleNamespace(bucket="yelp-data", scope="_default", collection="_default"),
                settings=SimpleNamespace(mode="analytics"),
            ),
            data=Data(),
        )

    monkeypatch.setenv("COUCHBASE_QUERY_URL", "http://127.0.0.1:8093")
    monkeypatch.setattr("local_guide.detail.get_runtime", fake_runtime)
    monkeypatch.setattr("local_guide.detail.n1ql_hydrate_keys", fake_n1ql)

    out = await fetch_business_reviews("biz:bdth7r1brx9yRU7sYwF9jQ", limit=5)
    assert calls and calls[0][0] == "find"
    assert out["count"] == 1
    assert out["source"] == "zeus_find+n1ql+users"
    assert "n1ql_user_hydrate" in (out.get("sources") or [])
    assert "GREAT sushi" in out["reviews"][0]["text"]
    assert out["reviews"][0]["author"] == "SushiFan"
    assert out["reviews"][0]["user_id"] == "N-BU6kAHGxm3Fd4hpNHcjA"
    assert out["reviews"][0]["user_review_count"] == "88"
    assert out["business_id"] == "bdth7r1brx9yRU7sYwF9jQ"
    assert out["ai_process_result"] is False


@pytest.mark.asyncio
async def test_fetch_business_reviews_reads_text_from_get_snippet(monkeypatch):
    """Project has stars only. Review text comes from get snippet JSON."""
    snippet = json.dumps(
        {
            "review_id": "pYSLCr1S1lR0aU2UlRilxA",
            "business_id": "bP8UcyrWB_8jVv5Wfaolag",
            "user_id": "gXLTS8ftAAAA",
            "stars": 3,
            "date": "2014-11-18 00:47:45",
            "text": "The patio was loud and the food was fine.",
        }
    )

    class Data:
        async def find(self, body, **kwargs):
            assert body["entity_type"] == "Review"
            return VerbResult(
                verb="find",
                ok=True,
                status_code=200,
                req_id="r1",
                body={
                    "result": {
                        "node_ids": ["n_809c945b69f5aa"],
                        "items": [
                            {
                                "doc_key": "pYSLCr1S1lR0aU2UlRilxA",
                                "source": "pYSLCr1S1lR0aU2UlRilxA",
                                "type": "Review",
                            }
                        ],
                    }
                },
                error=None,
            )

        async def verb(self, name, body, **kwargs):
            if name == "project":
                return VerbResult(
                    verb="project",
                    ok=True,
                    status_code=200,
                    req_id="r2",
                    body={
                        "result": {
                            "rows": [
                                {
                                    "doc_key": "pYSLCr1S1lR0aU2UlRilxA",
                                    "id": "n_809c945b69f5aa",
                                    "stars": 3,
                                    "user_id": "gXLTS8ftAAAA",
                                }
                            ]
                        }
                    },
                    error=None,
                )
            if name == "get":
                assert body["ids"] == ["n_809c945b69f5aa"]
                assert body["include"] == ["body"]
                return VerbResult(
                    verb="get",
                    ok=True,
                    status_code=200,
                    req_id="r3",
                    body={
                        "result": {
                            "items": [
                                {
                                    "doc_key": "pYSLCr1S1lR0aU2UlRilxA",
                                    "id": "n_809c945b69f5aa",
                                    "snippet": snippet,
                                    "type": "Review",
                                }
                            ]
                        }
                    },
                    error=None,
                )
            raise AssertionError(f"unexpected verb {name}")

    async def fake_n1ql(*_args, **_kwargs):
        return []

    async def fake_runtime():
        return SimpleNamespace(
            config=SimpleNamespace(
                target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default"),
                settings=SimpleNamespace(mode="analytics"),
            ),
            data=Data(),
        )

    monkeypatch.setenv("COUCHBASE_QUERY_URL", "http://127.0.0.1:8093")
    monkeypatch.setattr("local_guide.detail.get_runtime", fake_runtime)
    monkeypatch.setattr("local_guide.detail.n1ql_hydrate_keys", fake_n1ql)

    out = await fetch_business_reviews("bP8UcyrWB_8jVv5Wfaolag", limit=5)
    assert out["count"] == 1
    assert out["source"] == "zeus_find+project+get"
    assert out["reviews"][0]["text"] == "The patio was loud and the food was fine."
    assert out["reviews"][0]["stars"] == "3"
    assert out["reviews"][0]["date"] == "2014-11-18 00:47:45"
    assert out["error"] is None


@pytest.mark.asyncio
async def test_fetch_business_reviews_uses_item_graph_id(monkeypatch):
    """Find can omit result.node_ids and put the graph id on items[].id."""
    calls: list[list[str]] = []

    class Data:
        async def find(self, body, **kwargs):
            return VerbResult(
                verb="find",
                ok=True,
                status_code=200,
                req_id="r1",
                body={
                    "result": {
                        "node_ids": [],
                        "items": [
                            {
                                "doc_key": "NgwQAQD_nnkULfpyDwvgtw",
                                "id": "n_d57b5856761690",
                                "source": "NgwQAQD_nnkULfpyDwvgtw",
                                "type": "Review",
                            }
                        ],
                    }
                },
                error=None,
            )

        async def verb(self, name, body, **kwargs):
            if name == "project":
                return VerbResult(
                    verb="project",
                    ok=True,
                    status_code=200,
                    req_id="r2",
                    body={"result": {"rows": []}},
                    error=None,
                )
            if name == "get":
                calls.append(list(body["ids"]))
                return VerbResult(
                    verb="get",
                    ok=True,
                    status_code=200,
                    req_id="r3",
                    body={
                        "result": {
                            "items": [
                                {
                                    "doc_key": "NgwQAQD_nnkULfpyDwvgtw",
                                    "id": "n_d57b5856761690",
                                    "snippet": json.dumps(
                                        {
                                            "review_id": "NgwQAQD_nnkULfpyDwvgtw",
                                            "stars": 4,
                                            "text": "Aldo's sandwiches are the reason we go.",
                                            "date": "2016-12-08 20:27:07",
                                        }
                                    ),
                                }
                            ]
                        }
                    },
                    error=None,
                )
            raise AssertionError(name)

    async def fake_runtime():
        return SimpleNamespace(
            config=SimpleNamespace(
                target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default"),
                settings=SimpleNamespace(mode="analytics"),
            ),
            data=Data(),
        )

    monkeypatch.delenv("COUCHBASE_QUERY_URL", raising=False)
    monkeypatch.setattr("local_guide.detail.get_runtime", fake_runtime)
    out = await fetch_business_reviews("I79keuDOkqf1CFjYDMRMNg", limit=5)
    assert calls == [["n_d57b5856761690"]]
    assert out["count"] == 1
    assert out["reviews"][0]["text"] == "Aldo's sandwiches are the reason we go."


@pytest.mark.asyncio
async def test_fetch_business_reviews_gets_text_in_small_batches(monkeypatch):
    ids = [f"n_{i:02d}" for i in range(6)]
    batches: list[list[str]] = []

    class Data:
        async def find(self, body, **kwargs):
            return VerbResult(
                verb="find",
                ok=True,
                status_code=200,
                req_id="r1",
                body={
                    "result": {
                        "node_ids": ids,
                        "items": [
                            {"doc_key": f"rev{i}", "id": nid, "type": "Review"}
                            for i, nid in enumerate(ids)
                        ],
                    }
                },
                error=None,
            )

        async def verb(self, name, body, **kwargs):
            if name == "project":
                return VerbResult(
                    verb="project",
                    ok=True,
                    status_code=200,
                    req_id="r2",
                    body={"result": {"rows": [{"doc_key": f"rev{i}", "stars": 5} for i in range(6)]}},
                    error=None,
                )
            if name == "get":
                batches.append(list(body["ids"]))
                items = []
                for nid in body["ids"]:
                    i = ids.index(nid)
                    items.append(
                        {
                            "id": nid,
                            "doc_key": f"rev{i}",
                            "snippet": json.dumps(
                                {"review_id": f"rev{i}", "stars": 5, "text": f"Review {i}"}
                            ),
                        }
                    )
                return VerbResult(
                    verb="get",
                    ok=True,
                    status_code=200,
                    req_id="r3",
                    body={"result": {"items": items, "missing_node_ids": []}},
                    error=None,
                )
            raise AssertionError(name)

    async def fake_runtime():
        return SimpleNamespace(
            config=SimpleNamespace(
                target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default"),
                settings=SimpleNamespace(mode="analytics"),
            ),
            data=Data(),
        )

    monkeypatch.delenv("COUCHBASE_QUERY_URL", raising=False)
    monkeypatch.setattr("local_guide.detail.get_runtime", fake_runtime)
    out = await fetch_business_reviews("I79keuDOkqf1CFjYDMRMNg", limit=20)
    assert batches == [ids[:5], ids[5:]]
    assert out["count"] == 6
    assert [r["text"] for r in out["reviews"]] == [f"Review {i}" for i in range(6)]


def test_review_fetch_window_marks_the_end_without_another_page():
    find_limit, start, stop = review_fetch_window(0, 10)
    assert (find_limit, start, stop) == (11, 0, 10)
    assert review_page_has_more(11, stop) is True
    assert review_page_has_more(10, stop) is False
    assert review_page_has_more(4, stop) is False

    find_limit, start, stop = review_fetch_window(10, 10)
    assert (find_limit, start, stop) == (21, 10, 20)
    assert review_page_has_more(21, stop) is True
    assert review_page_has_more(14, stop) is False

    # The last window that still fits under the find cap.
    find_limit, start, stop = review_fetch_window(195, 10)
    assert (find_limit, start, stop) == (200, 195, 200)
    assert review_page_has_more(200, stop) is False

    # Past the cap there is no find, and nothing left to request.
    assert review_fetch_window(200, 10) == (0, 200, 200)
    assert review_fetch_window(240, 10) == (0, 240, 240)


@pytest.mark.asyncio
async def test_fetch_business_reviews_returns_the_next_page_only(monkeypatch):
    """Offset selects the next batch. A short find sets has_more false."""
    ids = [f"n_{i:02d}" for i in range(6)]
    find_limits: list[int] = []
    got_ids: list[list[str]] = []

    class Data:
        async def find(self, body, **kwargs):
            find_limits.append(body["limit"])
            return VerbResult(
                verb="find",
                ok=True,
                status_code=200,
                req_id="r1",
                body={
                    "result": {
                        "node_ids": ids,
                        "items": [
                            {"doc_key": f"rev{i}", "id": nid, "type": "Review"}
                            for i, nid in enumerate(ids)
                        ],
                    }
                },
                error=None,
            )

        async def verb(self, name, body, **kwargs):
            if name == "project":
                return VerbResult(
                    verb="project",
                    ok=True,
                    status_code=200,
                    req_id="r2",
                    body={
                        "result": {
                            "rows": [
                                {"doc_key": f"rev{ids.index(nid)}", "id": nid, "stars": 4}
                                for nid in body["ids"]
                            ]
                        }
                    },
                    error=None,
                )
            if name == "get":
                got_ids.append(list(body["ids"]))
                items = []
                for nid in body["ids"]:
                    i = ids.index(nid)
                    items.append(
                        {
                            "id": nid,
                            "doc_key": f"rev{i}",
                            "snippet": json.dumps(
                                {"review_id": f"rev{i}", "stars": 4, "text": f"Review {i}"}
                            ),
                        }
                    )
                return VerbResult(
                    verb="get",
                    ok=True,
                    status_code=200,
                    req_id="r3",
                    body={"result": {"items": items, "missing_node_ids": []}},
                    error=None,
                )
            raise AssertionError(name)

    async def fake_runtime():
        return SimpleNamespace(
            config=SimpleNamespace(
                target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default"),
                settings=SimpleNamespace(mode="analytics"),
            ),
            data=Data(),
        )

    monkeypatch.delenv("COUCHBASE_QUERY_URL", raising=False)
    monkeypatch.setattr("local_guide.detail.get_runtime", fake_runtime)

    first = await fetch_business_reviews("I79keuDOkqf1CFjYDMRMNg", limit=2, offset=0)
    assert find_limits == [3]
    assert got_ids == [ids[:2]]
    assert [row["text"] for row in first["reviews"]] == ["Review 0", "Review 1"]
    assert first["has_more"] is True
    assert first["next_offset"] == 2

    second = await fetch_business_reviews("I79keuDOkqf1CFjYDMRMNg", limit=2, offset=4)
    assert find_limits == [3, 7]
    assert got_ids[-1] == ids[4:]
    assert [row["text"] for row in second["reviews"]] == ["Review 4", "Review 5"]
    assert second["has_more"] is False
    assert second["next_offset"] == 6

    done = await fetch_business_reviews("I79keuDOkqf1CFjYDMRMNg", limit=10, offset=200)
    assert find_limits == [3, 7]
    assert done["reviews"] == []
    assert done["has_more"] is False


@pytest.mark.asyncio
async def test_api_business_reviews_passes_offset(monkeypatch, client):
    seen: dict[str, int] = {}

    async def fake_fetch(business_id, *, limit=20, offset=0):
        seen["limit"] = limit
        seen["offset"] = offset
        return {
            "business_id": business_id,
            "reviews": [],
            "count": 0,
            "offset": offset,
            "limit": limit,
            "next_offset": offset + limit,
            "has_more": False,
            "source": "zeus_find",
            "error": None,
            "ai_process_result": False,
        }

    monkeypatch.setattr("local_guide.app.fetch_business_reviews", fake_fetch)
    res = client.get("/api/business/biz%3Aabc/reviews", params={"limit": 10, "offset": 20})
    assert res.status_code == 200
    assert seen == {"limit": 10, "offset": 20}
    assert res.json()["has_more"] is False


@pytest.mark.asyncio
async def test_api_business_reviews_endpoint(monkeypatch, client):
    async def fake_fetch(business_id, *, limit=20, offset=0):
        return {
            "business_id": business_id,
            "reviews": [
                {
                    "author": "Reviewer",
                    "stars": "5",
                    "text": "Nice",
                    "date": "2021-01-01",
                }
            ],
            "count": 1,
            "source": "zeus_find+n1ql",
            "error": None,
            "ai_process_result": False,
        }

    monkeypatch.setattr("local_guide.app.fetch_business_reviews", fake_fetch)
    res = client.get("/api/business/biz%3Aabc/reviews?limit=10")
    assert res.status_code == 200
    data = res.json()
    assert data["count"] == 1
    assert data["reviews"][0]["text"] == "Nice"
    assert data["source"] == "zeus_find+n1ql"


@pytest.mark.asyncio
async def test_api_business_endpoint_find_path(monkeypatch, client):
    async def fake_get(business_id, chat_id=None):
        return {
            "business": {
                "name": "Pathmark",
                "business_id": business_id,
                "description": "",
                "image": "",
            },
            "chat_id": None,
            "source": "zeus_find+n1ql",
            "ai_process_result": False,
            "error": None,
        }

    monkeypatch.setattr("local_guide.app.get_business", fake_get)
    res = client.get("/api/business/biz%3A-4dYswJy7SPcbcERvitmIg")
    assert res.status_code == 200
    data = res.json()
    assert data["business"]["name"] == "Pathmark"
    assert data["source"] == "zeus_find+n1ql"
    assert data["chat_id"] is None
