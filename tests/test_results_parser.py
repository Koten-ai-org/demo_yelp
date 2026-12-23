from local_guide.n1ql_hydrate import apply_coordinate_rows, business_doc_keys
from local_guide.results_parser import extract_businesses, zeus_data_to_results


def test_zeus_data_maps_yelp_business():
    rows = [
        {
            "entity_type": "Business",
            "business_id": "b1",
            "name": "Lumina Roasters",
            "stars": 4.8,
            "review_count": 1284,
            "categories": "Coffee & Tea, Bakeries",
            "city": "Philadelphia",
            "state": "PA",
            "address": "123 Main",
            "latitude": 39.95,
            "longitude": -75.16,
            "is_open": 1,
            "attributes": {"RestaurantsPriceRange2": "2"},
            "description": "Great coffee",
        }
    ]
    cards = zeus_data_to_results(rows)
    assert len(cards) == 1
    c = cards[0]
    assert c["name"] == "Lumina Roasters"
    assert c["business_id"] == "b1"
    assert c["rating"] == "4.8"
    assert c["review_count"] == "1284"
    assert "description" in c and "image" in c
    assert c["latitude"] == "39.95"
    assert c["longitude"] == "-75.16"
    assert c["price"] == "$$"
    assert c["is_open"] == "true"
    assert "Coffee" in c["categories"]


def test_doc_key_business_id():
    rows = [{"name": "X", "doc_key": "biz:yelp:abc99", "stars": 5}]
    cards = zeus_data_to_results(rows)
    assert cards[0]["business_id"] == "abc99"


def test_prefers_biz_doc_key_over_file_node_id():
    """Ask AI / project rows: id+node_id are file::; durable key is doc_key biz:…"""
    rows = [
        {
            "name": "Green Locus",
            "city": "Tampa",
            "state": "FL",
            "stars": 5,
            "review_count": 38,
            "doc_key": "biz:ZuM1vcZ_ObCjCCGweYzItg",
            "id": "file::012bc3e2a9b379b9",
            "node_id": "file::012bc3e2a9b379b9",
            "is_open": 1,
            "latitude": 28.0576236,
            "longitude": -82.5821822,
        }
    ]
    cards = zeus_data_to_results(rows)
    assert len(cards) == 1
    assert cards[0]["business_id"] == "biz:ZuM1vcZ_ObCjCCGweYzItg"
    assert not cards[0]["business_id"].startswith("file:")


def test_ignores_graph_id_when_no_doc_key():
    rows = [{"name": "X", "id": "file::deadbeef", "stars": 4}]
    cards = zeus_data_to_results(rows)
    assert len(cards) == 1
    assert "business_id" not in cards[0]


def test_dedupe_by_id():
    rows = [
        {"name": "A", "business_id": "1"},
        {"name": "A", "business_id": "1"},
    ]
    assert len(zeus_data_to_results(rows)) == 1


def test_extract_from_trace():
    trace = {
        "tool_calls": [
            {
                "result_json": {
                    "rows": [
                        {"name": "Cafe One", "city": "Austin", "stars": 4.2},
                    ]
                }
            }
        ]
    }
    cards = extract_businesses(trace)
    assert len(cards) == 1
    assert cards[0]["name"] == "Cafe One"


def test_extract_from_hops_when_tool_calls_absent():
    trace = {
        "hops": [
            {
                "name": "find",
                "result_json": {"rows": [{"name": "Hop Cafe", "city": "Austin", "stars": 4.0}]},
            },
            "skip-me",
        ]
    }
    cards = extract_businesses(trace)
    assert len(cards) == 1
    assert cards[0]["name"] == "Hop Cafe"


def test_extract_cards_rows_for_listings():
    """Current pipeline hops put listing rows at result_json.cards.rows."""
    trace = {
        "hops": [
            {
                "name": "pipeline",
                "result_json": {
                    "status": "ok",
                    "cards": {
                        "doc_keys": [
                            "elHqNTiGlUk6gBVS45mkLg",
                            "missing-doc",
                        ],
                        "node_ids": ["n_941ab462e89b06"],
                        "rows": [
                            {
                                "name": "Four Green Fields Curtis Hixon Park",
                                "city": "Tampa",
                                "state": "FL",
                                "stars": 3.5,
                                "review_count": 57,
                                "doc_key": "elHqNTiGlUk6gBVS45mkLg",
                                "id": "n_941ab462e89b06",
                                "node_id": "n_941ab462e89b06",
                                "card": "Four Green Fields Curtis Hixon Park (city=Tampa, stars=3.5)",
                            },
                            {
                                "doc_key": "missing-doc",
                                "id": "n_missing",
                                "missing": True,
                                "node_id": "n_missing",
                            },
                        ],
                    },
                },
            }
        ]
    }
    cards = extract_businesses(trace)
    assert len(cards) == 1
    assert cards[0]["name"] == "Four Green Fields Curtis Hixon Park"
    assert cards[0]["city"] == "Tampa"
    assert cards[0]["state"] == "FL"
    assert cards[0]["rating"] == "3.5"
    assert cards[0]["review_count"] == "57"
    assert cards[0]["business_id"] == "elHqNTiGlUk6gBVS45mkLg"
    assert cards[0]["node_id"] == "n_941ab462e89b06"


def test_extract_search_scored_nodes_keep_the_graph_node():
    """A search hop stores each business under result.items[].node, plus a score."""
    trace = {
        "hops": [
            {
                "name": "search",
                "result_json": {
                    "result": {
                        "items": [
                            {
                                "node": {
                                    "doc_key": "bP8UcyrWB_8jVv5Wfaolag",
                                    "id": "n_e2477f3b06189c",
                                    "name": "Galerie Restaurant",
                                    "source": "bP8UcyrWB_8jVv5Wfaolag",
                                    "type": "Business",
                                },
                                "score": 0.74,
                            }
                        ]
                    }
                },
            }
        ]
    }
    cards = extract_businesses(trace)
    assert len(cards) == 1
    assert cards[0]["name"] == "Galerie Restaurant"
    assert cards[0]["business_id"] == "bP8UcyrWB_8jVv5Wfaolag"
    assert cards[0]["node_id"] == "n_e2477f3b06189c"


def test_extract_find_result_items_keep_the_graph_node():
    """A find hop stores businesses at result_json.result.items, without coordinates."""
    trace = {
        "hops": [
            {
                "name": "find",
                "result_json": {
                    "result": {
                        "items": [
                            {
                                "doc_key": "c6uQt1YDKKhAtIA4_rFVCw",
                                "id": "n_7cd2d152261d54",
                                "name": "Gentle Dentistry",
                                "source": "c6uQt1YDKKhAtIA4_rFVCw",
                                "type": "Business",
                            }
                        ]
                    }
                },
            }
        ]
    }
    cards = extract_businesses(trace)
    assert len(cards) == 1
    assert cards[0]["name"] == "Gentle Dentistry"
    assert cards[0]["business_id"] == "c6uQt1YDKKhAtIA4_rFVCw"
    assert cards[0]["node_id"] == "n_7cd2d152261d54"
    assert "latitude" not in cards[0]


def test_extract_nested_pipeline_rows():
    """Zeus pipeline hops wrap businesses at result_json.data.rows.rows."""
    trace = {
        "tool_calls": [
            {
                "result_json": {
                    "summary": "Top pizza places in Tampa",
                    "data": {
                        "meta": {"took_ms": 12},
                        "job_fingerprint": {"kind": "pipeline"},
                        "status": "ok",
                        "warnings": [
                            {"at_step": "search", "code": "partial", "message": "truncated"}
                        ],
                        "rows": {
                            "doc_keys": ["biz:oggi"],
                            "node_ids": ["file::abc"],
                            "rows": [
                                {
                                    "name": "Oggi Italian",
                                    "city": "Tampa",
                                    "state": "FL",
                                    "stars": 4.5,
                                    "review_count": 100,
                                    "doc_key": "biz:oggi",
                                    "id": "file::abc",
                                    "node_id": "file::abc",
                                    "is_open": 1,
                                }
                            ],
                        },
                    },
                }
            }
        ]
    }
    cards = extract_businesses(trace)
    assert len(cards) == 1
    assert cards[0]["name"] == "Oggi Italian"
    assert cards[0]["city"] == "Tampa"
    assert cards[0]["business_id"] == "biz:oggi"


def test_business_doc_keys_prefer_the_live_yelp_key():
    assert business_doc_keys("dc98lqGzBSpZZExT_LSiCA") == [
        "biz:yelp:dc98lqGzBSpZZExT_LSiCA",
    ]
    assert business_doc_keys("biz:ZuM1vcZ_ObCjCCGweYzItg") == [
        "biz:yelp:ZuM1vcZ_ObCjCCGweYzItg",
        "biz:ZuM1vcZ_ObCjCCGweYzItg",
    ]


def test_apply_coordinate_rows_fills_cards_missing_a_pin():
    cards = [
        {"name": "Thunder Mug Cafe", "business_id": "dc98lqGzBSpZZExT_LSiCA", "city": "Philadelphia"},
        {"name": "Already", "business_id": "keep", "latitude": "1", "longitude": "2"},
    ]
    filled = apply_coordinate_rows(
        cards,
        [
            {
                "doc_key": "biz:yelp:dc98lqGzBSpZZExT_LSiCA",
                "business_id": "dc98lqGzBSpZZExT_LSiCA",
                "latitude": 40.0093857912,
                "longitude": -75.1948174462,
            }
        ],
    )
    assert filled == 1
    assert cards[0]["latitude"] == "40.0093857912"
    assert cards[0]["longitude"] == "-75.1948174462"
    assert cards[1]["latitude"] == "1"
    assert cards[1]["longitude"] == "2"


def test_apply_coordinate_rows_skips_a_key_with_no_coordinates():
    cards = [{"name": "Legacy", "business_id": "biz:ZuM1vcZ_ObCjCCGweYzItg"}]
    filled = apply_coordinate_rows(
        cards,
        [
            {"doc_key": "biz:yelp:ZuM1vcZ_ObCjCCGweYzItg", "latitude": None, "longitude": None},
            {"doc_key": "biz:ZuM1vcZ_ObCjCCGweYzItg", "latitude": 1.5, "longitude": -2.5},
        ],
    )
    assert filled == 1
    assert cards[0]["latitude"] == "1.5"
    assert cards[0]["longitude"] == "-2.5"
