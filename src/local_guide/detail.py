"""Business detail + AI review insight helpers."""
from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from local_guide.chat_store import CHATS
from local_guide.n1ql_hydrate import business_doc_keys, n1ql_hydrate_keys, query_service_from_env
from local_guide.search import run_search
from local_guide.zeus_config import get_runtime

logger = logging.getLogger("local_guide.detail")


class CouchbaseQueryConfig:
    """Query-service hydrate settings. Env wins over the JSON mapping."""

    def __init__(self, query_url: str, username: str = "Administrator", password: str = ""):
        self.query_url = query_url
        self.username = username
        self.password = password

    @classmethod
    def from_mapping(
        cls,
        raw,
        *,
        zeus_url: str = "",
        allow_host_default: bool = True,
    ):
        import os
        from urllib.parse import urlparse

        mapping = dict(raw or {})
        query_url = (
            (os.environ.get("COUCHBASE_QUERY_URL") or "").strip()
            or str(mapping.get("query_url") or "").strip()
        )
        if not query_url and allow_host_default and zeus_url:
            parsed = urlparse(zeus_url.rstrip("/"))
            host = parsed.hostname or "127.0.0.1"
            query_url = f"http://{host}:8093"
        if not query_url:
            return None
        username = (
            (os.environ.get("COUCHBASE_USERNAME") or "").strip()
            or str(mapping.get("username") or "Administrator").strip()
        )
        if os.environ.get("COUCHBASE_PASSWORD") is not None:
            password = os.environ.get("COUCHBASE_PASSWORD")
        else:
            password = mapping.get("password", "")
        return cls(query_url=query_url.rstrip("/"), username=username, password=str(password))


_GOOD_BAD = re.compile(
    r"(?is)\*\*\s*(the\s+good|good|pros)\s*\*\*\s*:?\s*(.+?)(?=\*\*\s*(the\s+bad|bad|cons|best)|$)"
)
_THE_BAD = re.compile(
    r"(?is)\*\*\s*(the\s+bad|bad|cons)\s*\*\*\s*:?\s*(.+?)(?=\*\*\s*(best|the\s+good)|$)"
)
_BEST_FOR = re.compile(r"(?is)\*\*\s*(best\s+for)\s*\*\*\s*:?\s*(.+?)(?=\*\*|$)")
_BULLET = re.compile(r"^\s*[-*•]\s+(.+)$", re.MULTILINE)

DEFAULT_REVIEW_LIMIT = 20
MAX_REVIEW_LIMIT = 50
# find_nodes rejects a limit above this. V2 find does not forward offset.
ZEUS_FIND_MAX = 200


def review_fetch_window(
    offset: int,
    limit: int,
    *,
    cap: int = ZEUS_FIND_MAX,
) -> tuple[int, int, int]:
    """Return ``(find_limit, start, stop)`` for one review page.

    ``stop`` is exclusive. ``find_limit`` includes one row past ``stop`` when
    the Zeus cap allows it, so a short find is the end of the reviews and the
    client does not send another request. ``find_limit`` of 0 means the offset
    is already past the cap.
    """
    off = max(0, int(offset))
    lim = max(1, int(limit))
    if off >= cap:
        return 0, off, off
    stop = min(off + lim, cap)
    find_limit = min(stop + 1, cap)
    return find_limit, off, stop


def review_page_has_more(found: int, stop: int) -> bool:
    """True when the find returned a row past this page."""
    return found > stop


def _review_page(
    business_id: str,
    reviews: list[dict[str, str]],
    *,
    offset: int,
    limit: int,
    next_offset: int,
    has_more: bool,
    source: str,
    error: str | None,
    sources: list[str] | None = None,
    req_id: str = "",
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "business_id": business_id,
        "reviews": reviews,
        "count": len(reviews),
        "offset": offset,
        "limit": limit,
        "next_offset": next_offset,
        "has_more": has_more,
        "source": source,
        "req_id": req_id,
        "ai_process_result": False,
        "error": error,
    }
    if sources is not None:
        body["sources"] = sources
    return body
# Graph project often omits review body; N1QL USE KEYS fills text/date.
_REVIEW_N1QL_FIELDS = (
    "text",
    "stars",
    "date",
    "user_id",
    "business_id",
    "review_id",
    "useful",
    "funny",
    "cool",
)
_REVIEW_PROJECT_FIELDS = (
    "text",
    "stars",
    "date",
    "user_id",
    "business_id",
    "review_id",
    "name",
    "useful",
    "funny",
    "cool",
    "doc_key",
    "entity_type",
)
# Yelp academic User source docs (keys: user:<user_id>).
_USER_N1QL_FIELDS = (
    "user_id",
    "name",
    "review_count",
    "average_stars",
    "yelping_since",
    "useful",
    "funny",
    "cool",
)
_USER_PROJECT_FIELDS = (
    "user_id",
    "name",
    "review_count",
    "average_stars",
    "yelping_since",
    "doc_key",
    "entity_type",
)
# Business source docs hold card fields; graph project is a thinner fallback.
_BUSINESS_N1QL_FIELDS = (
    "name",
    "city",
    "state",
    "stars",
    "review_count",
    "categories",
    "address",
    "latitude",
    "longitude",
    "business_id",
    "hours",
    "is_open",
    "attributes",
    "postal_code",
)
_BUSINESS_PROJECT_FIELDS = (
    "name",
    "city",
    "state",
    "stars",
    "review_count",
    "categories",
    "address",
    "latitude",
    "longitude",
    "business_id",
    "hours",
    "is_open",
    "doc_key",
    "entity_type",
)


def _business_ids_equal(a: str, b: str) -> bool:
    """Match bare Yelp ids, biz: keys, and exact string equality."""
    sa = (a or "").strip()
    sb = (b or "").strip()
    if not sa or not sb:
        return False
    if sa == sb:
        return True
    return normalize_yelp_business_id(sa) == normalize_yelp_business_id(sb)


def find_cached_business(business_id: str) -> dict[str, str] | None:
    """Return a card from in-memory chat last_results matching business_id."""
    bid = (business_id or "").strip()
    if not bid:
        return None
    for chat in CHATS.values():
        for card in chat.get("last_results") or []:
            if not isinstance(card, dict):
                continue
            if _business_ids_equal(str(card.get("business_id") or ""), bid):
                return dict(card)
            if str(card.get("name") or "").strip() == bid:
                return dict(card)
    return None


def _bullets(block: str) -> list[str]:
    raw = block or ""
    # ai_process JSON often embeds literal "\n-" sequences inside a string value.
    if "\\n" in raw and "\n" not in raw.replace("\\n", ""):
        raw = raw.replace("\\n", "\n").replace("\\t", "\t")
    elif "\\n-" in raw or "\\n*" in raw:
        raw = raw.replace("\\n", "\n").replace("\\t", "\t")
    items = [m.group(1).strip() for m in _BULLET.finditer(raw)]
    if items:
        cleaned: list[str] = []
        for it in items[:8]:
            # Drop JSON/control debris that leaks past section boundaries.
            if it.startswith('"') and ":" in it[:24]:
                continue
            if it in {"{", "}", "[", "]"}:
                continue
            cleaned.append(it.strip().strip('"').rstrip(","))
        return [c for c in cleaned if len(c) > 2][:8]
    parts = re.split(r"[;\n]+", raw)
    return [p.strip(" -*\t\"'") for p in parts if len(p.strip()) > 3][:8]


def _unwrap_insight_text(answer: str | None) -> str:
    """Normalize agent answer: strip fences, prefer JSON.summary prose when present."""
    text = answer if isinstance(answer, str) else str(answer or "")
    text = text.strip()
    if not text:
        return ""

    fence = re.match(r"^```(?:json|markdown|md)?\s*\n([\s\S]*?)\n```\s*$", text, re.I)
    if fence:
        text = fence.group(1).strip()
    elif text.startswith("```"):
        # Truncated / multi-fence: drop opening line fence only.
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    if text.startswith("{") and ("summary" in text or "the_good" in text):
        try:
            import json

            obj = json.loads(text)
            if isinstance(obj, dict):
                # Prefer explicit section arrays when the model returns structured JSON.
                if any(
                    isinstance(obj.get(k), list)
                    for k in ("the_good", "the_bad", "best_for", "good", "bad", "best_for")
                ):
                    parts: list[str] = []
                    if obj.get("summary"):
                        parts.append(str(obj["summary"]))
                    for title, keys in (
                        ("The Good", ("the_good", "good", "pros")),
                        ("The Bad", ("the_bad", "bad", "cons")),
                        ("Best For", ("best_for", "bestFor")),
                    ):
                        items: list[str] = []
                        for k in keys:
                            v = obj.get(k)
                            if isinstance(v, list):
                                items = [str(x).strip() for x in v if str(x).strip()]
                                break
                            if isinstance(v, str) and v.strip():
                                items = [v.strip()]
                                break
                        if items:
                            parts.append(f"**{title}**")
                            parts.extend(f"- {it}" for it in items)
                    return "\n".join(parts).strip()
                summary = obj.get("summary") or obj.get("answer") or obj.get("content")
                if isinstance(summary, str) and summary.strip():
                    return summary.strip()
        except Exception:
            # Fall through to regex on raw / partially unescaped text.
            pass

    # If still looks like a JSON blob with an escaped summary string, peel it out.
    m = re.search(
        r'"summary"\s*:\s*"((?:\\.|[^"\\])*)"',
        text,
        re.DOTALL,
    )
    if m:
        try:
            import json as _json

            return _json.loads(f'"{m.group(1)}"')
        except Exception:
            unescaped = (
                m.group(1)
                .replace("\\n", "\n")
                .replace("\\t", "\t")
                .replace('\\"', '"')
                .replace("\\\\", "\\")
            )
            return unescaped
    return text


def parse_insight_answer(answer: str | None) -> dict[str, Any]:
    text = _unwrap_insight_text(answer)
    good: list[str] = []
    bad: list[str] = []
    best: list[str] = []
    m = _GOOD_BAD.search(text)
    if m:
        good = _bullets(m.group(2))
    m = _THE_BAD.search(text)
    if m:
        bad = _bullets(m.group(2))
    m = _BEST_FOR.search(text)
    if m:
        best = _bullets(m.group(2))
    return {
        "summary": text.strip()[:1200] if text else "",
        "the_good": good,
        "the_bad": bad,
        "best_for": best,
    }


def _reviews_from_structured(structured_response: dict | None) -> list[dict[str, str]]:
    if not isinstance(structured_response, dict):
        return []
    rows = structured_response.get("zeus_data") or []
    out: list[dict[str, str]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        et = str(row.get("entity_type") or "").lower()
        text = str(row.get("text") or row.get("description") or "").strip()
        if et and et != "review" and not text:
            continue
        if not text:
            continue
        mapped = _review_row_to_ui(row)
        if not mapped.get("text"):
            continue
        out.append(mapped)
        if len(out) >= 10:
            break
    return out


def normalize_yelp_business_id(business_id: str) -> str:
    """Strip optional ``biz:`` prefix used by FTS/doc keys for Yelp academic data."""
    bid = (business_id or "").strip()
    if bid.startswith("biz:"):
        return bid[4:].strip()
    return bid


def normalize_yelp_user_id(user_id: str) -> str:
    """Strip optional ``user:`` prefix from Yelp academic user keys / ids."""
    uid = (user_id or "").strip()
    if uid.startswith("user:"):
        return uid[5:].strip()
    return uid


def yelp_user_doc_key(user_id: str) -> str:
    """Couchbase doc key for a Yelp user (``user:<bare_id>``)."""
    bare = normalize_yelp_user_id(user_id)
    return f"user:{bare}" if bare else ""


def _str_field(val: Any) -> str:
    if val is None:
        return ""
    text = str(val).strip()
    return "" if text.lower() in {"none", "null"} else text


def _looks_like_yelp_opaque_id(value: str) -> bool:
    """True for bare Yelp academic ids (∼22-char base64url), not human names."""
    s = (value or "").strip()
    if len(s) < 16 or " " in s:
        return False
    return all(c.isalnum() or c in "-_" for c in s)


def _user_lookup_keys(user_ids: list[str]) -> list[str]:
    """Unique ``user:<id>`` keys preserving first-seen order."""
    seen: set[str] = set()
    keys: list[str] = []
    for raw in user_ids:
        key = yelp_user_doc_key(_str_field(raw))
        if not key or key in seen:
            continue
        seen.add(key)
        keys.append(key)
    return keys


def _index_users_by_id(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Index hydrated User rows by bare ``user_id`` (and doc_key bare form)."""
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        uid = normalize_yelp_user_id(
            _str_field(row.get("user_id") or row.get("doc_key") or row.get("id"))
        )
        if not uid:
            continue
        out[uid] = row
    return out


def _review_row_to_ui(
    row: dict[str, Any],
    user: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Map Zeus/N1QL review row (+ optional User doc) → SPA review card shape."""
    text = _str_field(row.get("text") or row.get("description"))
    bare_uid = normalize_yelp_user_id(_str_field(row.get("user_id")))
    user_row = user if isinstance(user, dict) else None
    if user_row is None and bare_uid and isinstance(row.get("_user"), dict):
        user_row = row["_user"]  # type: ignore[assignment]

    display_name = ""
    user_review_count = ""
    user_average_stars = ""
    yelping_since = ""
    if user_row:
        display_name = _str_field(user_row.get("name") or user_row.get("user_name"))
        if user_row.get("review_count") is not None:
            user_review_count = _str_field(user_row.get("review_count"))
        if user_row.get("average_stars") is not None:
            user_average_stars = _str_field(user_row.get("average_stars"))
        yelping_since = _str_field(user_row.get("yelping_since"))

    author = display_name or _str_field(row.get("name") or row.get("author"))
    if not author or author == _str_field(row.get("review_id")):
        author = display_name or bare_uid or "Reviewer"
    # Opaque Yelp ids are not display names when User join missed.
    if not display_name and _looks_like_yelp_opaque_id(author):
        author = "Reviewer"
    return {
        "author": author or "Reviewer",
        "stars": _str_field(row.get("stars") if row.get("stars") is not None else row.get("rating")),
        "text": text[:2000],
        "date": _str_field(row.get("date")),
        "review_id": _str_field(row.get("review_id") or row.get("doc_key") or row.get("id")),
        "user_id": bare_uid,
        "user_review_count": user_review_count,
        "user_average_stars": user_average_stars,
        "yelping_since": yelping_since,
    }


def _find_result_keys(body: Any) -> tuple[list[str], list[str]]:
    """Extract (node_ids, doc_keys) from a V2 find response body."""
    if not isinstance(body, dict):
        return [], []
    result = body.get("result") if isinstance(body.get("result"), dict) else body
    if not isinstance(result, dict):
        return [], []
    node_ids: list[str] = []
    for raw in result.get("node_ids") or []:
        s = _str_field(raw)
        if s and s not in node_ids:
            node_ids.append(s)
    doc_keys: list[str] = []
    for item in result.get("items") or []:
        if not isinstance(item, dict):
            continue
        # Some find bodies omit result.node_ids and only put the graph id on the item.
        item_id = _str_field(item.get("id"))
        if (item_id.startswith("n_") or item_id.startswith("file::")) and item_id not in node_ids:
            node_ids.append(item_id)
        dk = _str_field(item.get("doc_key") or item.get("source") or item.get("id"))
        if dk and not dk.startswith("n_") and not dk.startswith("file::"):
            doc_keys.append(dk)
        elif dk.startswith("rev:"):
            doc_keys.append(dk)
    # Prefer source-style keys for N1QL USE KEYS.
    seen: set[str] = set()
    uniq_keys: list[str] = []
    for k in doc_keys:
        if k not in seen:
            seen.add(k)
            uniq_keys.append(k)
    return node_ids, uniq_keys


def _project_rows(body: Any) -> list[dict[str, Any]]:
    if not isinstance(body, dict):
        return []
    result = body.get("result") if isinstance(body.get("result"), dict) else body
    if not isinstance(result, dict):
        return []
    rows = result.get("rows") or result.get("items") or []
    return [r for r in rows if isinstance(r, dict) and not r.get("missing")]


def _review_match_key(row: dict[str, Any]) -> str:
    return _str_field(row.get("review_id") or row.get("doc_key") or row.get("name"))


def _rows_have_review_text(rows: list[dict[str, Any]]) -> bool:
    usable = [r for r in rows if isinstance(r, dict)]
    return bool(usable) and all(_str_field(r.get("text")) for r in usable)


def _snippet_review_docs(body: Any) -> list[dict[str, Any]]:
    """Review fields from a V2 ``get`` item ``snippet`` (JSON text of the source doc).

    Graph ``project`` returns stars and ids. The review body is on the source
    document, which ``get`` puts in ``snippet`` when N1QL cannot hydrate it.
    """
    if not isinstance(body, dict):
        return []
    result = body.get("result") if isinstance(body.get("result"), dict) else body
    if not isinstance(result, dict):
        return []
    docs: list[dict[str, Any]] = []
    for item in result.get("items") or []:
        if not isinstance(item, dict):
            continue
        snippet = item.get("snippet")
        doc: dict[str, Any] | None = None
        if isinstance(snippet, dict):
            doc = dict(snippet)
        elif isinstance(snippet, str) and snippet.strip():
            try:
                parsed = json.loads(snippet)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                doc = parsed
        if not doc:
            continue
        if not _str_field(doc.get("doc_key")):
            carried = _str_field(item.get("doc_key") or item.get("source"))
            if carried:
                doc["doc_key"] = carried
        if not _str_field(doc.get("review_id")) and _str_field(doc.get("doc_key")):
            doc["review_id"] = doc["doc_key"]
        docs.append(doc)
    return docs


def _merge_snippet_docs(
    rows: list[dict[str, Any]],
    snippets: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Fill empty review fields from snippet docs. Snippets stand alone when project is empty."""
    if not rows:
        return list(snippets)
    by_key: dict[str, dict[str, Any]] = {}
    for doc in snippets:
        key = _review_match_key(doc)
        if key:
            by_key[key] = doc
    merged: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        extra = by_key.get(_review_match_key(row))
        if not extra:
            merged.append(row)
            continue
        filled = dict(row)
        for field in (
            "text",
            "date",
            "stars",
            "user_id",
            "review_id",
            "business_id",
            "useful",
            "funny",
            "cool",
        ):
            if not _str_field(filled.get(field)) and extra.get(field) is not None:
                filled[field] = extra[field]
        merged.append(filled)
    return merged


def _target_triple(rt) -> tuple[str, str, str]:
    target = rt.config.target
    return (
        str(getattr(target, "bucket", "") or ""),
        str(getattr(target, "scope", "") or "_default"),
        str(getattr(target, "collection", "") or "_default"),
    )


# A 20-id get marks most review nodes missing and returns only a few snippets.
_GET_REVIEW_BATCH = 5


def _missing_node_ids(body: Any) -> list[str]:
    if not isinstance(body, dict):
        return []
    result = body.get("result") if isinstance(body.get("result"), dict) else body
    if not isinstance(result, dict):
        return []
    missing: list[str] = []
    for raw in result.get("missing_node_ids") or []:
        s = _str_field(raw)
        if s and s not in missing:
            missing.append(s)
    return missing


def _mode(rt) -> str:
    return str(getattr(rt.config.settings, "mode", "") or "analytics")


async def _data_verb(rt, name: str, body: dict):
    mode = _mode(rt)
    if name == "find":
        return await rt.data.find(body, mode_header=mode)
    return await rt.data.verb(name, body, mode_header=mode)


async def _load_review_snippets(rt, node_ids: list[str]) -> list[dict[str, Any]]:
    """Read review source JSON via ``get``, in small batches.

    One ``get`` of every review id returns a handful of snippets and marks the
    rest missing. Batches of five return the text. Ids still marked missing
    are tried once more, alone.
    """
    docs: list[dict[str, Any]] = []
    seen: set[str] = set()

    async def pull(ids: list[str]) -> list[str]:
        if not ids:
            return []
        try:
            got = await _data_verb(rt, "get", {"ids": ids, "include": ["body"]})
        except Exception as e:
            logger.warning("fetch_business_reviews get failed: %s", e)
            return []
        if not got.ok:
            logger.warning(
                "fetch_business_reviews get failed: %s",
                got.error or got.status_code,
            )
            return []
        for doc in _snippet_review_docs(got.body):
            key = _review_match_key(doc)
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            docs.append(doc)
        return _missing_node_ids(got.body)

    missing: list[str] = []
    for start in range(0, len(node_ids), _GET_REVIEW_BATCH):
        missing.extend(await pull(node_ids[start : start + _GET_REVIEW_BATCH]))
    for nid in missing:
        await pull([nid])
    return docs


async def fetch_business_reviews(
    business_id: str,
    *,
    limit: int = DEFAULT_REVIEW_LIMIT,
    offset: int = 0,
) -> dict[str, Any]:
    """Fetch one page of reviews for a business via Zeus V2 ``find`` (no LLM).

    Uses ``rt.data.find`` with ``entity_type=Review`` and ``where.business_id``.
    V2 find ignores ``offset`` and returns the first ``limit`` rows, so the
    find limit covers this page plus one extra row. That extra row sets
    ``has_more``. Only this page is hydrated. Review body text lives on
    source docs, so when ``COUCHBASE_QUERY_URL`` is set we hydrate with N1QL
    ``USE KEYS``. Falls back to ``project`` on find node ids when N1QL is
    unavailable.
    """
    raw_id = (business_id or "").strip()
    bare = normalize_yelp_business_id(raw_id)
    lim = max(1, min(int(limit or DEFAULT_REVIEW_LIMIT), MAX_REVIEW_LIMIT))
    find_limit, start, stop = review_fetch_window(int(offset or 0), lim)

    def pack(
        reviews: list[dict[str, str]],
        *,
        source: str,
        error: str | None,
        has_more: bool = False,
        sources: list[str] | None = None,
        req_id: str = "",
        page_business_id: str | None = None,
    ) -> dict[str, Any]:
        return _review_page(
            bare if page_business_id is None else page_business_id,
            reviews,
            offset=start,
            limit=lim,
            next_offset=stop,
            has_more=has_more,
            source=source,
            error=error,
            sources=sources,
            req_id=req_id,
        )

    if not bare:
        return pack([], source="none", error="empty business_id", page_business_id=raw_id)
    if find_limit <= 0:
        return pack([], source="zeus_find", error=None)

    try:
        rt = await get_runtime()
    except Exception as e:
        logger.warning("fetch_business_reviews runtime failed: %s", e)
        return pack([], source="error", error=str(e))

    find_res = await _data_verb(
        rt,
        "find",
        {
            "entity_type": "Review",
            "where": {"business_id": bare},
            "limit": find_limit,
        },
    )
    if not find_res.ok:
        err = find_res.error or f"find status {find_res.status_code}"
        logger.warning("fetch_business_reviews find failed: %s", err)
        return pack(
            [],
            source="zeus_find",
            error=err,
            req_id=find_res.req_id or "",
        )

    node_ids, doc_keys = _find_result_keys(find_res.body)
    found = max(len(node_ids), len(doc_keys))
    has_more = review_page_has_more(found, stop)
    node_ids = node_ids[start:stop]
    doc_keys = doc_keys[start:stop]
    rows: list[dict[str, Any]] = []
    source = "zeus_find"
    sources: list[str] = ["zeus_find"]

    bucket, scope, collection = _target_triple(rt)
    cb = query_service_from_env()

    if doc_keys and cb is not None:
        try:
            rows = await n1ql_hydrate_keys(
                cb,
                bucket,
                scope,
                collection,
                doc_keys[:lim],
                fields=_REVIEW_N1QL_FIELDS,
            )
            if rows:
                source = "zeus_find+n1ql"
                sources.append("n1ql_hydrate")
        except Exception as e:
            logger.warning("fetch_business_reviews n1ql hydrate failed: %s", e)

    if not rows and node_ids:
        proj = await _data_verb(
            rt,
            "project",
            {"ids": node_ids[:lim], "fields": list(_REVIEW_PROJECT_FIELDS)},
        )
        if proj.ok:
            rows = _project_rows(proj.body)
            if rows:
                source = "zeus_find+project"
                sources.append("zeus_project")

    # Project stores stars, not the review body. get.snippet is the source JSON.
    if node_ids and not _rows_have_review_text(rows):
        snippets = await _load_review_snippets(rt, node_ids[:lim])
        if snippets:
            rows = _merge_snippet_docs(rows, snippets)
            sources.append("zeus_get")
            if "zeus_project" in sources:
                source = "zeus_find+project+get"
            elif source == "zeus_find":
                source = "zeus_find+get"

    # Batch-join User docs via entity_fk user_id (N1QL USE KEYS user:<id>).
    # Soft-fail: reviews still render with generic author if users missing.
    users_by_id: dict[str, dict[str, Any]] = {}
    user_keys = _user_lookup_keys(
        [_str_field(r.get("user_id")) for r in rows if isinstance(r, dict)]
    )
    if user_keys and cb is not None:
        try:
            user_rows = await n1ql_hydrate_keys(
                cb,
                bucket,
                scope,
                collection,
                user_keys[:lim],
                fields=_USER_N1QL_FIELDS,
            )
            users_by_id = _index_users_by_id(user_rows)
            if users_by_id:
                sources.append("n1ql_user_hydrate")
                if "+users" not in source:
                    source = f"{source}+users"
        except Exception as e:
            logger.warning("fetch_business_reviews user n1ql hydrate failed: %s", e)
    if user_keys and not users_by_id and cb is None:
        # Pure-Zeus fallback: find each unique User (capped) then project.
        # Prefer N1QL when available — this path is slower and best-effort.
        try:
            found_user_node_ids: list[str] = []
            for uk in user_keys[: min(10, lim)]:
                bare_uid = normalize_yelp_user_id(uk)
                if not bare_uid:
                    continue
                ufind = await _data_verb(
                    rt,
                    "find",
                    {
                        "entity_type": "User",
                        "where": {"user_id": bare_uid},
                        "limit": 1,
                    },
                )
                if not ufind.ok:
                    continue
                u_nids, _ = _find_result_keys(ufind.body)
                found_user_node_ids.extend(u_nids[:1])
            if found_user_node_ids:
                uproj = await _data_verb(
                    rt,
                    "project",
                    {
                        "ids": found_user_node_ids[:lim],
                        "fields": list(_USER_PROJECT_FIELDS),
                    },
                )
                if uproj.ok:
                    users_by_id = _index_users_by_id(_project_rows(uproj.body))
                    if users_by_id:
                        sources.append("zeus_user_find_project")
                        if "+users" not in source:
                            source = f"{source}+users"
        except Exception as e:
            logger.warning("fetch_business_reviews user find/project failed: %s", e)

    reviews: list[dict[str, str]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        uid = normalize_yelp_user_id(_str_field(row.get("user_id")))
        mapped = _review_row_to_ui(row, user=users_by_id.get(uid))
        # Keep rows even without text if stars present (sparse graph project).
        if not mapped.get("text") and not mapped.get("stars"):
            continue
        reviews.append(mapped)
        if len(reviews) >= lim:
            break

    return pack(
        reviews,
        source=source,
        error=None,
        has_more=has_more and len(reviews) > 0,
        sources=sources,
        req_id=find_res.req_id or "",
    )


def _isolated_detail_chat_id() -> str:
    """Mint a throwaway chat id so detail/insight never share discovery history.

    Discovery multi-turn lives on landing/results/Ask AI ``chat_id`` values.
    Reusing those for insight dumps id-lookup tool payloads into the durable
    Zeus session and later synthesis turns (session poison). Business card
    seed uses direct V2 ``find`` (no chat).
    """
    return "detail_" + uuid.uuid4().hex[:12]


def _biz_doc_key(raw_id: str, bare: str) -> str:
    """Yelp academic source keys are ``biz:<id>``."""
    rid = (raw_id or "").strip()
    if rid.startswith("biz:"):
        return rid
    if bare:
        return f"biz:{bare}"
    return rid


def _card_from_find_item(item: dict[str, Any], *, raw_id: str, bare: str) -> dict[str, str] | None:
    """Minimal card from find ``items[]`` when hydrate/project is empty."""
    name = _str_field(item.get("name") or item.get("title"))
    if not name:
        return None
    doc_key = _str_field(item.get("doc_key") or item.get("source") or item.get("id"))
    bid = doc_key if doc_key.startswith("biz:") else (_biz_doc_key(raw_id, bare) or bare or raw_id)
    return {
        "name": name,
        "description": "",
        "image": "",
        "business_id": bid or bare or raw_id,
    }


def _row_to_business_card(row: dict[str, Any], *, fallback_id: str = "") -> dict[str, str] | None:
    """Map Zeus/N1QL business row → SPA BusinessCard shape."""
    from local_guide.results_parser import _normalize_row

    card = _normalize_row(row)
    if card:
        if not card.get("business_id") and fallback_id:
            card["business_id"] = fallback_id
        return card
    name = _str_field(row.get("name") or row.get("title"))
    if not name:
        return None
    bid = _str_field(row.get("business_id") or row.get("doc_key") or row.get("id") or fallback_id)
    return {
        "name": name,
        "description": "",
        "image": "",
        "business_id": bid or fallback_id,
    }


async def fetch_business_via_find(business_id: str) -> dict[str, Any]:
    """Fetch one business card via Zeus V2 ``find`` (no LLM).

    ``find`` entity_type=Business where business_id=<bare> (strip optional
    ``biz:``), then hydrate source fields with N1QL ``USE KEYS`` when
    ``COUCHBASE_QUERY_URL`` is set; else ``project`` on find node ids.
    Soft-fails with a minimal card when possible.
    """
    raw_id = (business_id or "").strip()
    bare = normalize_yelp_business_id(raw_id)
    if not bare:
        return {
            "business": None,
            "business_id": raw_id,
            "source": "none",
            "error": "empty business_id",
            "ai_process_result": False,
            "chat_id": None,
        }

    try:
        rt = await get_runtime()
    except Exception as e:
        logger.warning("fetch_business_via_find runtime failed: %s", e)
        return {
            "business": None,
            "business_id": bare,
            "source": "error",
            "error": str(e),
            "ai_process_result": False,
            "chat_id": None,
        }

    find_res = await _data_verb(
        rt,
        "find",
        {
            "entity_type": "Business",
            "where": {"business_id": bare},
            "limit": 1,
        },
    )
    if not find_res.ok:
        err = find_res.error or f"find status {find_res.status_code}"
        logger.warning("fetch_business_via_find find failed: %s", err)
        return {
            "business": None,
            "business_id": bare,
            "source": "zeus_find",
            "error": err,
            "req_id": find_res.req_id or "",
            "ai_process_result": False,
            "chat_id": None,
        }

    node_ids, doc_keys = _find_result_keys(find_res.body)
    prefer_key = _biz_doc_key(raw_id, bare)

    find_item: dict[str, Any] | None = None
    body = find_res.body if isinstance(find_res.body, dict) else {}
    result = body.get("result") if isinstance(body.get("result"), dict) else body
    if isinstance(result, dict):
        for item in result.get("items") or []:
            if isinstance(item, dict):
                find_item = item
                break

    rows: list[dict[str, Any]] = []
    source = "zeus_find"
    sources: list[str] = ["zeus_find"]

    bucket, scope, collection = _target_triple(rt)
    cb = query_service_from_env()

    keys_for_n1ql: list[str] = []
    for key in [*business_doc_keys(raw_id or bare), *doc_keys]:
        if key.startswith("biz:") and key not in keys_for_n1ql:
            keys_for_n1ql.append(key)
    if keys_for_n1ql and cb is not None:
        try:
            fetched_rows = await n1ql_hydrate_keys(
                cb,
                bucket,
                scope,
                collection,
                keys_for_n1ql,
                fields=_BUSINESS_N1QL_FIELDS,
            )
            by_key = {
                str(row.get("doc_key") or ""): row
                for row in fetched_rows
                if isinstance(row, dict)
            }
            picked = next((by_key[key] for key in keys_for_n1ql if key in by_key), None)
            if picked is not None:
                rows = [picked]
                source = "zeus_find+n1ql"
                sources.append("n1ql_hydrate")
        except Exception as e:
            logger.warning("fetch_business_via_find n1ql hydrate failed: %s", e)

    if not rows and node_ids:
        proj = await _data_verb(
            rt,
            "project",
            {"ids": node_ids[:1], "fields": list(_BUSINESS_PROJECT_FIELDS)},
        )
        if proj.ok:
            rows = _project_rows(proj.body)
            if rows:
                source = "zeus_find+project"
                sources.append("zeus_project")

    card: dict[str, str] | None = None
    if rows:
        card = _row_to_business_card(rows[0], fallback_id=prefer_key or bare)
    if not card and find_item:
        card = _card_from_find_item(find_item, raw_id=raw_id, bare=bare)

    if card:
        from local_guide.business_images import apply_local_images

        apply_local_images(card)

    return {
        "business": card,
        "business_id": bare,
        "source": source,
        "sources": sources,
        "req_id": find_res.req_id or "",
        "ai_process_result": False,
        "chat_id": None,
        "error": None if card else "business not found",
    }


async def get_business(business_id: str, chat_id: str | None = None) -> dict:
    """Return a business card via cache or direct V2 ``find`` (no LLM).

    ``chat_id`` is accepted for API compatibility but **ignored** — detail seed
    never binds discovery multi-turn history (see session isolation guide).
    """
    from local_guide.business_images import apply_local_images

    # Client may still send the landing/results chat_id; never reuse it here.
    _ = chat_id

    cached = find_cached_business(business_id)
    if cached:
        apply_local_images(cached)
        return {
            "business": cached,
            "chat_id": None,
            "source": "cache",
            "ai_process_result": False,
        }

    fetched = await fetch_business_via_find(business_id)
    card = fetched.get("business")
    if isinstance(card, dict) and card.get("name"):
        return {
            "business": card,
            "chat_id": None,
            "source": fetched.get("source") or "zeus_find",
            "sources": fetched.get("sources") or [],
            "req_id": fetched.get("req_id") or "",
            "ai_process_result": False,
            "error": None,
        }

    # Soft placeholder so deep-links still render chrome; SPA can show empty fields.
    raw = (business_id or "").strip()
    bare = normalize_yelp_business_id(raw)
    placeholder = {
        "name": raw or bare or "Business",
        "description": "",
        "image": "",
        "business_id": _biz_doc_key(raw, bare) or raw,
    }
    apply_local_images(placeholder)
    return {
        "business": placeholder,
        "chat_id": None,
        "source": fetched.get("source") or "none",
        "sources": fetched.get("sources") or [],
        "req_id": fetched.get("req_id") or "",
        "ai_process_result": False,
        "error": fetched.get("error") or "business not found",
    }


def _format_reviews_for_insight_prompt(
    reviews: list[dict[str, str]],
    *,
    max_reviews: int = 12,
    max_chars_each: int = 420,
) -> str:
    """Compact grounded review excerpts for the insight LLM (graph project omits text)."""
    lines: list[str] = []
    for i, rev in enumerate(reviews[:max_reviews], 1):
        if not isinstance(rev, dict):
            continue
        stars = str(rev.get("stars") or "").strip() or "?"
        author = str(rev.get("author") or "Reviewer").strip() or "Reviewer"
        date = str(rev.get("date") or "").strip()
        text = str(rev.get("text") or "").strip().replace("\n", " ")
        if len(text) > max_chars_each:
            text = text[: max_chars_each - 1].rstrip() + "…"
        if not text and stars == "?":
            continue
        head = f"{i}. ({stars}★) {author}"
        if date:
            head = f"{head} — {date}"
        lines.append(f"{head}: {text}" if text else f"{head}: (no body text)")
    return "\n".join(lines)


async def run_business_insight(business_id: str, chat_id: str | None = None) -> dict:
    """Agent turn summarizing reviews into good/bad/best-for.

    Isolated from discovery ``chat_id`` / Zeus session (``chat_id`` arg ignored).
    Individual review rows come from :func:`fetch_business_reviews` (direct V2
    ``find`` + N1QL), not from the agent ``zeus_data`` path.

    Graph ``project`` on Review nodes typically returns stars/ids but **not** full
    ``text``. We therefore hydrate reviews via the verb path first, ground the
    prompt with those excerpts, and run the agent with ``ai_process_result=True``
    so the cheap terminal envelope is not used (that path only returns the
    pipeline stub summary — empty Good/Bad/Best For panels).
    """
    _ = chat_id

    cached = find_cached_business(business_id)
    label = (cached or {}).get("name") or business_id
    bare = normalize_yelp_business_id(business_id)

    # Verb path first: full review bodies (N1QL) for the SPA list + prompt grounding.
    reviews_payload = await fetch_business_reviews(bare or business_id)
    reviews = list(reviews_payload.get("reviews") or [])
    excerpts = _format_reviews_for_insight_prompt(reviews)

    if excerpts:
        q = (
            f"For business '{label}' (id={bare or business_id}), write an AI review summary "
            "with sections **The Good**, **The Bad**, and **Best For** as markdown bullet lists. "
            "Ground every bullet ONLY in the real customer reviews below (already retrieved "
            "from Zeus). Do not invent reviews or facts. Prefer themes that appear more than "
            "once. If evidence is thin, keep bullets short and hedged.\n\n"
            "Output format (critical): plain markdown only — the three **Section** headers "
            "and `-` bullets. Do NOT wrap the answer in JSON or code fences.\n\n"
            f"Customer reviews:\n{excerpts}"
        )
    else:
        q = (
            f"For business '{label}' (id={bare or business_id}), no individual review bodies "
            "were available from the direct Review find. Try one pipeline to retrieve Review "
            "rows for this bare business_id, then write **The Good**, **The Bad**, and "
            "**Best For** as markdown bullet lists grounded only in Zeus data. Do not invent "
            "reviews. If still empty, say so briefly under each section. "
            "Plain markdown only — no JSON wrapper."
        )

    # Insight needs the Hub-style second LLM pass (Ask AI plane), not cheap search.
    result = await run_search(
        q,
        _isolated_detail_chat_id(),
        ai_process_result=True,
    )
    if result.get("error"):
        return result

    parsed = parse_insight_answer(result.get("answer"))
    if not reviews:
        reviews = _reviews_from_structured(result.get("structured_response"))
    business = cached
    if not business:
        for c in result.get("results") or []:
            if str(c.get("business_id") or "") == business_id or c.get("name") == label:
                business = c
                break
            if bare and normalize_yelp_business_id(str(c.get("business_id") or "")) == bare:
                business = c
                break

    if isinstance(business, dict):
        from local_guide.business_images import apply_local_images

        apply_local_images(business)

    return {
        "business_id": business_id,
        "business": business,
        "summary": parsed["summary"],
        "the_good": parsed["the_good"],
        "the_bad": parsed["the_bad"],
        "best_for": parsed["best_for"],
        "reviews": reviews,
        "reviews_source": reviews_payload.get("source"),
        "chat_id": result.get("chat_id"),
        "trace": result.get("trace"),
        "answer": result.get("answer"),
        "tool_order": result.get("tool_order"),
        "session_id": result.get("session_id"),
        "session_round": result.get("session_round"),
        "ai_process_result": True,
    }
