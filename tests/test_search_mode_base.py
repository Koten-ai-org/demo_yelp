"""Search enters the Zeus 2.5 pipeline and keeps secrets in env names."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from zeus_client import TurnStatus
from zeus_client.config.models import ClientSettings, DataTarget


def _sentinel_config() -> dict:
    return {
        "profile": "development",
        "zeus": {
            "url": "http://from-file:8080",
            "auth_mode": "ZEUS_AUTH_MODE",
            "username": "demo_1",
            "password_env": "ZEUS_PASSWORD",
        },
        "llm": {
            "provider": "xai",
            "base_url": "LLM_BASE_URL",
            "model": "LLM_MODEL",
            "api_key_env": "LLM_API_KEY",
            "api_key": "inline-api-key-do-not-pass",
        },
        "llm_provider": {
            "base_url": "LLM_BASE_URL",
            "api_key": "inline-api-key-do-not-pass",
            "models": ["LLM_MODEL"],
        },
        "settings": {
            "mode": "ZEUS_MODE",
            "durable_sessions": False,
            "ai_process_result": False,
            "max_rounds": 12,
        },
        "target": {
            "bucket": "yelp-demo",
            "scope": "_default",
            "collection": "_default",
        },
    }


class _Debug:
    def __init__(self) -> None:
        self.hops = ({"name": "search", "result_json": {"rows": []}},)
        self.session_id = ""
        self.rounds = 0
        self.contract_status = None

    def to_dict(self) -> dict:
        return {
            "notes": [],
            "hops": [dict(hop) for hop in self.hops],
            "session_id": self.session_id,
            "rounds": self.rounds,
            "contract_status": self.contract_status,
        }


class _Result:
    def __init__(self) -> None:
        self.answer = "ok"
        self.status = TurnStatus.OK
        self.debug = _Debug()
        self.messages: list = []
        self.layer_a = None
        self.error = None


_LIVE_CATALOG = {
    "messages": [
        {
            "role": "system",
            "content": "## SCOPE BRIEF\nyelp\n\n## MINI-SCHEMA\nBusiness\n",
        }
    ],
    "_lineage": {"base_id": "base-9.1"},
}


def _fake_runtime(settings: ClientSettings):
    remote = SimpleNamespace(
        fetch_chat_request=AsyncMock(return_value=dict(_LIVE_CATALOG)),
        last_req_id="req-live",
    )
    return SimpleNamespace(
        config=SimpleNamespace(
            settings=settings,
            target=DataTarget(bucket="yelp-demo", scope="_default", collection="_default"),
            llm=SimpleNamespace(model="grok-4.5-latest", provider="xai"),
            zeus=SimpleNamespace(url="http://from-env:8080"),
            client_floor="client-floor-6.1",
            allow_degraded_catalog=False,
        ),
        services=SimpleNamespace(catalog_remote=remote),
        catalog=SimpleNamespace(
            load_for_turn=AsyncMock(),
            _auth_headers=AsyncMock(return_value={}),
        ),
        agent=SimpleNamespace(run_turn=AsyncMock(return_value=_Result())),
    )


def _install_search_fakes(monkeypatch, search_mod, runtime):
    async def fake_get_runtime():
        return runtime

    monkeypatch.setattr(search_mod, "get_runtime", fake_get_runtime)
    monkeypatch.setattr(search_mod, "persist_chat", AsyncMock())
    monkeypatch.setattr(search_mod, "extract_businesses", lambda _t: [])
    monkeypatch.setattr(search_mod, "parse_markdown_answer", lambda _a: None)


def _set_search_env(monkeypatch, *, mode: str | None = "analytics", auth: str = "basic") -> None:
    monkeypatch.setenv("LLM_API_KEY", "from-env-llm-key")
    monkeypatch.setenv("ZEUS_URL", "http://from-env:8080")
    monkeypatch.setenv("ZEUS_AUTH_MODE", auth)
    monkeypatch.setenv("ZEUS_PASSWORD", "env-secret")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.x.ai/v1")
    monkeypatch.setenv("LLM_MODEL", "grok-4.5-latest")
    if mode is None:
        monkeypatch.delenv("ZEUS_MODE", raising=False)
    else:
        monkeypatch.setenv("ZEUS_MODE", mode)


@pytest.mark.asyncio
async def test_search_calls_run_turn_with_live_catalog(monkeypatch):
    from local_guide import search as search_mod

    _set_search_env(monkeypatch)
    settings = ClientSettings(
        ai_process_result=False,
        durable_sessions=False,
        max_rounds=12,
        mode="analytics",
    )
    runtime = _fake_runtime(settings)

    async def _turn_overwrites_req_id(*_args, **_kwargs):
        runtime.services.catalog_remote.last_req_id = "req-later"
        return _Result()

    runtime.agent.run_turn.side_effect = _turn_overwrites_req_id
    _install_search_fakes(monkeypatch, search_mod, runtime)

    out = await search_mod._search_async("pizza in Tampa", None, ai_process_result=False)

    runtime.catalog.load_for_turn.assert_not_awaited()
    fetch = runtime.services.catalog_remote.fetch_chat_request.await_args
    assert fetch.args == ("yelp-demo", "_default", "analytics")
    message, kwargs = runtime.agent.run_turn.await_args.args[0], runtime.agent.run_turn.await_args.kwargs
    assert message == "pizza in Tampa"
    assert kwargs["chat_request"]["messages"][0]["content"].startswith("## SCOPE BRIEF")
    assert "## MINI-SCHEMA" in kwargs["chat_request"]["messages"][0]["content"]
    assert "base_id" not in kwargs
    assert kwargs["target"] is runtime.config.target
    assert kwargs["model"] == "grok-4.5-latest"
    assert kwargs["enable_sessions"] is False
    assert kwargs["settings"].ai_process_result is False
    assert kwargs["settings"].durable_sessions is False
    assert kwargs["settings"].max_rounds == 12
    assert kwargs["rewind"] is False
    assert out["mode"] == "analytics"
    assert out["rewind"] is False
    assert "base_id" not in out
    assert out["target"] == "yelp-demo/_default/_default"
    assert out["zeus_url"] == "http://from-env:8080"
    assert out["model"] == "grok-4.5-latest"
    note = search_mod._catalog_note(_LIVE_CATALOG, "req-live")
    assert note in out["trace"]["notes"]
    assert "req-later" not in " ".join(out["trace"]["notes"])


@pytest.mark.asyncio
async def test_live_catalog_rejects_a_base_above_the_client_floor(monkeypatch):
    from local_guide import search as search_mod

    _set_search_env(monkeypatch)
    settings = ClientSettings(mode="analytics", durable_sessions=False, max_rounds=12)
    runtime = _fake_runtime(settings)
    runtime.config.client_floor = "client-floor-5"
    _install_search_fakes(monkeypatch, search_mod, runtime)

    out = await search_mod.run_search("pizza in Tampa", None)

    assert "error" in out
    assert _LIVE_CATALOG["_lineage"]["base_id"] in out["error"]
    assert "requires client-floor-6;" in out["error"]
    assert "client.floor is 'client-floor-5'" in out["error"]
    runtime.agent.run_turn.assert_not_awaited()


@pytest.mark.asyncio
async def test_search_defaults_mode_analytics_when_missing(monkeypatch):
    from local_guide import search as search_mod

    _set_search_env(monkeypatch, mode=None)
    settings = ClientSettings(mode="analytics", durable_sessions=False, max_rounds=12)
    runtime = _fake_runtime(settings)
    _install_search_fakes(monkeypatch, search_mod, runtime)

    out = await search_mod._search_async("coffee", None)

    fetch = runtime.services.catalog_remote.fetch_chat_request.await_args
    assert fetch.args == ("yelp-demo", "_default", "analytics")
    assert "base_id" not in runtime.agent.run_turn.await_args.kwargs
    assert "## MINI-SCHEMA" in runtime.agent.run_turn.await_args.kwargs["chat_request"]["messages"][0]["content"]
    assert runtime.agent.run_turn.await_args.kwargs["rewind"] is False
    assert out["mode"] == "analytics"
    assert out["rewind"] is False
    assert "base_id" not in out
    assert out["target"] == "yelp-demo/_default/_default"


@pytest.mark.asyncio
async def test_search_request_flag_overrides_ai_process_result(monkeypatch):
    from local_guide import search as search_mod

    _set_search_env(monkeypatch)
    settings = ClientSettings(
        ai_process_result=False,
        durable_sessions=False,
        max_rounds=12,
        mode="analytics",
    )
    runtime = _fake_runtime(settings)
    _install_search_fakes(monkeypatch, search_mod, runtime)

    await search_mod._search_async("pizza", None, ai_process_result=True)

    used = runtime.agent.run_turn.await_args.kwargs["settings"]
    assert used.ai_process_result is True
    assert used.durable_sessions is False
    assert used.max_rounds == 12
    assert runtime.agent.run_turn.await_args.kwargs["enable_sessions"] is False


@pytest.mark.asyncio
async def test_search_fills_coordinates_when_the_card_has_none(monkeypatch):
    from local_guide import search as search_mod

    _set_search_env(monkeypatch)
    settings = ClientSettings(mode="analytics", durable_sessions=False, max_rounds=12)
    runtime = _fake_runtime(settings)
    card = {
        "name": "Thunder Mug Cafe",
        "business_id": "dc98lqGzBSpZZExT_LSiCA",
        "city": "Philadelphia",
    }

    async def fake_get_runtime():
        return runtime

    seen: dict = {}

    async def fake_hydrate(cb, bucket, scope, collection, keys, *, fields=(), timeout_s=15.0):
        seen["keys"] = list(keys)
        seen["bucket"] = bucket
        seen["fields"] = fields
        return [
            {
                "doc_key": "biz:yelp:dc98lqGzBSpZZExT_LSiCA",
                "business_id": "dc98lqGzBSpZZExT_LSiCA",
                "latitude": 40.009,
                "longitude": -75.194,
            }
        ]

    monkeypatch.setattr(search_mod, "get_runtime", fake_get_runtime)
    monkeypatch.setattr(search_mod, "persist_chat", AsyncMock())
    monkeypatch.setattr(search_mod, "extract_businesses", lambda _t: [card])
    monkeypatch.setattr(search_mod, "parse_markdown_answer", lambda _a: None)
    monkeypatch.setattr(search_mod, "n1ql_hydrate_keys", fake_hydrate)
    monkeypatch.setattr(
        search_mod,
        "query_service_from_env",
        lambda: SimpleNamespace(query_url="http://couchbase:8093", username="u", password="p"),
    )

    out = await search_mod._search_async("cafe", None, ai_process_result=False)

    assert seen["keys"] == ["biz:yelp:dc98lqGzBSpZZExT_LSiCA"]
    assert seen["bucket"] == "yelp-demo"
    assert out["results"][0]["latitude"] == "40.009"
    assert out["results"][0]["longitude"] == "-75.194"
    assert out["structured_response"]["zeus_data"][0]["latitude"] == "40.009"


@pytest.mark.asyncio
async def test_coordinate_hydrate_logs_when_the_query_service_is_unset(monkeypatch, caplog):
    from local_guide import search as search_mod

    monkeypatch.setattr(search_mod, "query_service_from_env", lambda: None)
    runtime = SimpleNamespace(
        config=SimpleNamespace(
            target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default")
        )
    )
    cards = [{"name": "Thunder Mug Cafe", "business_id": "dc98lqGzBSpZZExT_LSiCA"}]

    with caplog.at_level("WARNING"):
        await search_mod._attach_coordinates(runtime, cards)

    assert "latitude" not in cards[0]
    assert "node_id" not in cards[0]
    assert any("COUCHBASE_QUERY_URL is unset" in rec.message for rec in caplog.records)


@pytest.mark.asyncio
async def test_project_fills_coordinates_when_n1ql_is_unset(monkeypatch):
    from local_guide import search as search_mod

    monkeypatch.setattr(search_mod, "query_service_from_env", lambda: None)
    runtime = SimpleNamespace(
        config=SimpleNamespace(
            target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default")
        )
    )
    cards = [
        {
            "name": "Four Green Fields Curtis Hixon Park",
            "business_id": "elHqNTiGlUk6gBVS45mkLg",
            "node_id": "n_941ab462e89b06",
        }
    ]
    seen: dict = {}

    class _Proj:
        ok = True
        error = None
        status_code = 200
        body = {
            "result": {
                "rows": [
                    {
                        "id": "n_941ab462e89b06",
                        "node_id": "n_941ab462e89b06",
                        "doc_key": "elHqNTiGlUk6gBVS45mkLg",
                        "latitude": 27.9484138,
                        "longitude": -82.4611228,
                    }
                ]
            }
        }

    async def fake_verb(_rt, name, body):
        seen["name"] = name
        seen["ids"] = list(body.get("ids") or [])
        seen["fields"] = list(body.get("fields") or [])
        return _Proj()

    monkeypatch.setattr("local_guide.detail._data_verb", fake_verb)

    await search_mod._attach_coordinates(runtime, cards)

    assert seen["name"] == "project"
    assert seen["ids"] == ["n_941ab462e89b06"]
    assert "latitude" in seen["fields"] and "longitude" in seen["fields"]
    assert cards[0]["latitude"] == "27.9484138"
    assert cards[0]["longitude"] == "-82.4611228"
    assert "node_id" not in cards[0]


@pytest.mark.asyncio
async def test_project_retries_a_node_the_batch_marked_missing(monkeypatch):
    """A multi-id project can flag a live node missing. One id still has coordinates."""
    from local_guide import search as search_mod

    monkeypatch.setattr(search_mod, "query_service_from_env", lambda: None)
    runtime = SimpleNamespace(
        config=SimpleNamespace(
            target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default")
        )
    )
    cards = [
        {"name": "Margaritas Mexican Restaurant", "business_id": "Jxe_xzKI4vFNHG_mG-04jg", "node_id": "n_a360a7a1020c9d"},
        {"name": "Jerk Hut Restaurant", "business_id": "_c-dGNiPXl82X0765DZsmA", "node_id": "n_1df6887760607d"},
    ]
    calls: list[list[str]] = []

    class _Proj:
        def __init__(self, rows):
            self.ok = True
            self.error = None
            self.status_code = 200
            self.body = {"result": {"rows": rows}}

    async def fake_verb(_rt, name, body):
        assert name == "project"
        ids = list(body.get("ids") or [])
        calls.append(ids)
        if ids == ["n_a360a7a1020c9d", "n_1df6887760607d"]:
            return _Proj([
                {"id": "n_a360a7a1020c9d", "missing": True, "doc_key": "n_a360a7a1020c9d"},
                {
                    "id": "n_1df6887760607d",
                    "doc_key": "_c-dGNiPXl82X0765DZsmA",
                    "latitude": 28.0538042,
                    "longitude": -82.4467522,
                },
            ])
        return _Proj([
            {
                "id": ids[0],
                "doc_key": "Jxe_xzKI4vFNHG_mG-04jg",
                "latitude": 27.9272327,
                "longitude": -82.453347,
            }
        ])

    monkeypatch.setattr("local_guide.detail._data_verb", fake_verb)

    await search_mod._attach_coordinates(runtime, cards)

    assert calls == [["n_a360a7a1020c9d", "n_1df6887760607d"], ["n_a360a7a1020c9d"]]
    assert cards[0]["latitude"] == "27.9272327"
    assert cards[0]["longitude"] == "-82.453347"
    assert cards[1]["latitude"] == "28.0538042"
    assert cards[1]["longitude"] == "-82.4467522"
    assert cards[0]["business_id"] == "Jxe_xzKI4vFNHG_mG-04jg"
    assert cards[1]["business_id"] == "_c-dGNiPXl82X0765DZsmA"
    assert "node_id" not in cards[0]
    assert "node_id" not in cards[1]


@pytest.mark.asyncio
async def test_project_stamps_yelp_business_id_from_doc_key(monkeypatch):
    """Pipeline rows only have a graph id. Reviews need the Yelp id on doc_key."""
    from local_guide import search as search_mod

    monkeypatch.setattr(search_mod, "query_service_from_env", lambda: None)
    runtime = SimpleNamespace(
        config=SimpleNamespace(
            target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default")
        )
    )
    cards = [
        {"name": "O Sandwiches", "node_id": "n_d2f593557c60bd"},
        {
            "name": "Already Identified",
            "business_id": "keep-this-id",
            "node_id": "n_keep",
        },
    ]

    class _Proj:
        ok = True
        error = None
        status_code = 200
        body = {
            "result": {
                "rows": [
                    {
                        "id": "n_d2f593557c60bd",
                        "node_id": "n_d2f593557c60bd",
                        "name": "O Sandwiches",
                        "doc_key": "qHBakpsiwB0doJ39Oo_h-Q",
                        "latitude": 39.9340448,
                        "longitude": -75.1582971,
                    },
                    {
                        "id": "n_keep",
                        "doc_key": "other-yelp-id",
                        "latitude": 9,
                        "longitude": 8,
                    },
                ]
            }
        }

    async def fake_verb(_rt, name, body):
        assert name == "project"
        assert "doc_key" in (body.get("fields") or [])
        return _Proj()

    monkeypatch.setattr("local_guide.detail._data_verb", fake_verb)

    await search_mod._attach_coordinates(runtime, cards)

    assert cards[0]["business_id"] == "qHBakpsiwB0doJ39Oo_h-Q"
    assert cards[0]["latitude"] == "39.9340448"
    assert cards[0]["longitude"] == "-75.1582971"
    assert cards[1]["business_id"] == "keep-this-id"
    assert cards[1]["latitude"] == "9"
    assert cards[1]["longitude"] == "8"
    assert "node_id" not in cards[0]
    assert "node_id" not in cards[1]


@pytest.mark.asyncio
async def test_project_fills_business_id_when_coordinates_are_already_present(monkeypatch):
    from local_guide import search as search_mod

    monkeypatch.setattr(search_mod, "query_service_from_env", lambda: None)
    runtime = SimpleNamespace(
        config=SimpleNamespace(
            target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default")
        )
    )
    cards = [
        {
            "name": "Cafe Saigon",
            "node_id": "n_saigon",
            "latitude": "39.95",
            "longitude": "-75.16",
        }
    ]
    seen: dict = {}

    class _Proj:
        ok = True
        error = None
        status_code = 200
        body = {
            "result": {
                "rows": [
                    {
                        "id": "n_saigon",
                        "doc_key": "biz:yelp:saigon-real-id",
                        "latitude": 1,
                        "longitude": 2,
                    }
                ]
            }
        }

    async def fake_verb(_rt, name, body):
        seen["ids"] = list(body.get("ids") or [])
        return _Proj()

    monkeypatch.setattr("local_guide.detail._data_verb", fake_verb)

    await search_mod._attach_coordinates(runtime, cards)

    assert seen["ids"] == ["n_saigon"]
    assert cards[0]["business_id"] == "saigon-real-id"
    assert cards[0]["latitude"] == "39.95"
    assert cards[0]["longitude"] == "-75.16"


@pytest.mark.asyncio
async def test_project_ignores_a_graph_doc_key(monkeypatch):
    from local_guide import search as search_mod

    monkeypatch.setattr(search_mod, "query_service_from_env", lambda: None)
    runtime = SimpleNamespace(
        config=SimpleNamespace(
            target=SimpleNamespace(bucket="yelp-demo", scope="_default", collection="_default")
        )
    )
    cards = [{"name": "No Source Key", "node_id": "n_blank"}]

    class _Proj:
        ok = True
        error = None
        status_code = 200
        body = {
            "result": {
                "rows": [
                    {
                        "id": "n_blank",
                        "doc_key": "n_blank",
                        "latitude": 10,
                        "longitude": 20,
                    }
                ]
            }
        }

    async def fake_verb(_rt, _name, _body):
        return _Proj()

    monkeypatch.setattr("local_guide.detail._data_verb", fake_verb)

    await search_mod._attach_coordinates(runtime, cards)

    assert "business_id" not in cards[0]
    assert cards[0]["latitude"] == "10"
    assert cards[0]["longitude"] == "20"


def test_auth_mode_prefers_env_then_file(monkeypatch):
    from local_guide.zeus_config import resolve_document

    monkeypatch.delenv("ZEUS_URL", raising=False)
    monkeypatch.delenv("ZEUS_AUTH_MODE", raising=False)
    file_mode = _sentinel_config()
    file_mode["zeus"]["auth_mode"] = "none"
    assert resolve_document(file_mode)["zeus"]["auth_mode"] == "none"

    monkeypatch.setenv("ZEUS_AUTH_MODE", "basic")
    file_mode["zeus"]["auth_mode"] = "bearer"
    assert resolve_document(file_mode)["zeus"]["auth_mode"] == "basic"


def test_resolved_config_keeps_secrets_in_env_names(monkeypatch):
    from zeus_client.config.loader import config_from_mapping

    from local_guide.zeus_config import resolve_document

    _set_search_env(monkeypatch, mode=None)
    resolved = resolve_document(_sentinel_config())
    assert resolved["zeus"]["auth_mode"] == "basic"
    assert resolved["zeus"]["url"] == "http://from-env:8080"
    assert resolved["zeus"]["password_env"] == "ZEUS_PASSWORD"
    assert "password" not in resolved["zeus"]
    assert "bearer_token" not in resolved["zeus"]
    assert resolved["llm"]["api_key_env"] == "LLM_API_KEY"
    assert "api_key" not in resolved["llm"]
    assert resolved["llm"]["base_url"] == "https://api.x.ai/v1"
    assert resolved["llm"]["model"] == "grok-4.5-latest"
    assert resolved["settings"]["mode"] == "analytics"
    assert resolved["settings"]["durable_sessions"] is False

    cfg = config_from_mapping(resolved)
    assert cfg.zeus.url == "http://from-env:8080"
    assert cfg.zeus.auth_mode == "basic"
    assert cfg.zeus.password_env == "ZEUS_PASSWORD"
    assert cfg.llm.api_key_env == "LLM_API_KEY"
    assert cfg.llm.base_url == "https://api.x.ai/v1"
    assert cfg.llm.model == "grok-4.5-latest"
    assert cfg.settings.mode == "analytics"
    assert cfg.settings.durable_sessions is False
    assert cfg.settings.max_rounds == 12
    assert cfg.settings.ai_process_result is False
    assert cfg.target.bucket == "yelp-demo"
    blob = repr(cfg)
    assert "env-secret" not in blob
    assert "from-env-llm-key" not in blob
    assert "inline-api-key-do-not-pass" not in blob


def test_bearer_token_stays_in_the_environment(monkeypatch):
    from zeus_client.config.loader import config_from_mapping

    from local_guide.zeus_config import resolve_document

    _set_search_env(monkeypatch, auth="bearer")
    monkeypatch.setenv("ZEUS_BEARER_TOKEN", "env-token")
    monkeypatch.delenv("ZEUS_PASSWORD", raising=False)
    resolved = resolve_document(_sentinel_config())
    cfg = config_from_mapping(resolved)

    assert resolved["zeus"]["auth_mode"] == "bearer"
    assert "bearer_token" not in resolved["zeus"]
    assert "password" not in resolved["zeus"]
    assert cfg.zeus.auth_mode == "bearer"
    assert cfg.zeus.token_env in (None, "ZEUS_BEARER_TOKEN")
    assert "env-token" not in repr(cfg)


@pytest.mark.asyncio
async def test_load_config_survives_a_second_call(monkeypatch):
    from local_guide import zeus_config

    monkeypatch.setattr(zeus_config, "_cached", None)
    monkeypatch.setattr(zeus_config, "_cached_token", None)
    first = await zeus_config.load_config()
    second = await zeus_config.load_config()

    assert first is second
    assert second["zeus"]["password_env"] == "ZEUS_PASSWORD"
    assert "password" not in second["zeus"]
    assert "api_key" not in second.get("llm", {})


@pytest.mark.asyncio
async def test_get_runtime_rebuilds_when_the_target_changes(monkeypatch, tmp_path):
    from local_guide import zeus_config

    (tmp_path / "config.json").write_text(json.dumps(_sentinel_config()), encoding="utf-8")
    monkeypatch.setattr(zeus_config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(zeus_config, "_cached", None)
    monkeypatch.setattr(zeus_config, "_cached_token", None)
    monkeypatch.setattr(zeus_config, "_runtime", None)
    monkeypatch.setattr(zeus_config, "_runtime_token", None)
    _set_search_env(monkeypatch)
    for name in (
        "ZEUS_CLIENT_URL",
        "ZEUS_CLIENT_BUCKET",
        "ZEUS_CLIENT_SCOPE",
        "ZEUS_CLIENT_COLLECTION",
        "ZEUS_CLIENT_AUTH_MODE",
        "ZEUS_CLIENT_MODE",
        "ZEUS_CLIENT_LLM_MODEL",
        "ZEUS_CLIENT_LLM_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ZEUS_BUCKET", "yelp-demo")

    first = await zeus_config.get_runtime()
    assert first.config.target.bucket == "yelp-demo"
    monkeypatch.setenv("ZEUS_BUCKET", "other-bucket")
    second = await zeus_config.get_runtime()

    assert second is not first
    assert second.config.target.bucket == "other-bucket"
    assert second.config.zeus.url == "http://from-env:8080"


def test_build_runtime_wires_pipeline_ports(monkeypatch):
    from local_guide.zeus_config import build_runtime, resolve_document

    _set_search_env(monkeypatch)
    rt = build_runtime(resolve_document(_sentinel_config()))

    assert rt.services.zeus is not None
    assert rt.services.llm is not None
    assert rt.services.catalog is not None
    assert rt.services.catalog_remote is not None
    assert rt.config.zeus.password_env == "ZEUS_PASSWORD"
    assert rt.config.llm.api_key_env == "LLM_API_KEY"
    assert rt.config.settings.durable_sessions is False
    assert "env-secret" not in repr(rt.config)
    assert "from-env-llm-key" not in repr(rt.config)
