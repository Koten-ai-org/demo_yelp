"""ZD-39 ask face. UI decisions live in plain modules so pytest can run them."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASK = (ROOT / "frontend/src/lib/askFace.ts").as_uri()
EXPLORE = (ROOT / "frontend/src/lib/exploreView.ts").as_uri()


def node_eval(body: str) -> None:
    script = (
        f"import * as ask from {json.dumps(ASK)};\n"
        f"import * as explore from {json.dumps(EXPLORE)};\n"
        "function assert(cond, message) {\n"
        "  if (!cond) throw new Error(message || 'assertion failed');\n"
        "}\n"
        + body
    )
    proc = subprocess.run(
        ["node", "--experimental-strip-types", "--input-type=module", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stdout + "\n" + proc.stderr)


def test_accent_color_and_cafe_background():
    css = (ROOT / "frontend/src/index.css").read_text()
    assert "--color-accent: #3e46d4;" in css
    photo = ROOT / "frontend/public/background-cafe.jpg"
    assert photo.is_file()
    assert photo.stat().st_size > 100_000
    html = (ROOT / "frontend/index.html").read_text()
    assert "Plus+Jakarta+Sans" in html
    assert "favicon.svg" in html
    assert "family=Inter" not in html
    pkg = json.loads((ROOT / "frontend/package.json").read_text())
    assert "lucide-react" in pkg["dependencies"]


def test_body_cafe_photo_is_not_overflow_hidden():
    css = (ROOT / "frontend/src/index.css").read_text()
    start = css.index("body {")
    block = css[start : css.index("}", start)]
    assert "/background-cafe.jpg" in block
    assert "overflow" not in block
    shell = (ROOT / "frontend/src/components/layout/AppShell.tsx").read_text()
    assert "h-svh" in shell
    assert "overflow-hidden" in shell


def test_shell_shows_localai_count_and_explore_without_old_nav():
    shell = (ROOT / "frontend/src/components/layout/AppShell.tsx").read_text()
    assert "shellChrome" in shell
    assert "formatCorpusLabel" in shell
    assert "Ask AI" not in shell
    assert "Home" not in shell
    assert "sticky bottom-0" not in shell
    node_eval(
        """
        const chrome = ask.shellChrome();
        assert(chrome.brand === "LocalAI", "brand");
        assert(chrome.kicker === "DISCOVER LOCAL", "kicker");
        assert(chrome.links.length === 1, "one link");
        assert(chrome.links[0].label === "Explore", "explore label");
        assert(chrome.links[0].to === "/search", "explore path");
        assert(chrome.showHome === false, "no home");
        assert(chrome.showAskAi === false, "no ask ai");
        assert(chrome.showTabBar === false, "no tab bar");
        const label = ask.formatCorpusLabel({ business_count: 12, corpus_label: "businesses" });
        assert(label === "12 businesses", label);
        assert(ask.formatCorpusLabel({ business_count: 0 }) === "", "empty count");
        """
    )


def test_empty_composer_does_not_send():
    text = (ROOT / "frontend/src/components/ask/Composer.tsx").read_text()
    assert "composerCanSend" in text
    assert "enterShouldSend" in text
    node_eval(
        """
        assert(ask.composerCanSend("  ", false) === false, "blank");
        assert(ask.composerCanSend("", false) === false, "empty");
        assert(ask.composerCanSend("coffee", true) === false, "pending");
        assert(ask.composerCanSend("coffee", false) === true, "ready");
        assert(ask.enterShouldSend({ key: "Enter", shiftKey: true, composing: false, coarsePointer: false }) === false, "shift");
        assert(ask.enterShouldSend({ key: "Enter", shiftKey: false, composing: true, coarsePointer: false }) === false, "ime");
        assert(ask.enterShouldSend({ key: "Enter", shiftKey: false, composing: false, coarsePointer: true }) === false, "coarse");
        assert(ask.enterShouldSend({ key: "Enter", shiftKey: false, composing: false, coarsePointer: false }) === true, "send");
        const before = ask.initialAskState();
        const after = ask.reduceAsk(before, {
          type: "beginSend",
          query: "   ",
          userId: "u",
          assistantId: "a",
          summarize: true,
          reducedMotion: true,
        });
        assert(after.turns.length === 0, "no turn");
        assert(after.view === "search", "stays on hero");
        """
    )


def test_composer_height_stops_at_208():
    text = (ROOT / "frontend/src/components/ask/Composer.tsx").read_text()
    assert "nextComposerHeight" in text
    assert "max-h-52" in text
    node_eval(
        """
        assert(ask.COMPOSER_MAX_HEIGHT === 208, "cap");
        const long = ask.nextComposerHeight(480);
        assert(long.height === 208, "height " + long.height);
        assert(long.overflowY === "auto", "scrolls");
        const short = ask.nextComposerHeight(40);
        assert(short.height === 40, "short");
        assert(short.overflowY === "hidden", "no scroll");
        assert(ask.COMPOSER_MAX_LENGTH === 2000, "length");
        """
    )


def test_send_shows_split_summary_and_rail():
    page = (ROOT / "frontend/src/pages/AskPage.tsx").read_text()
    assert "renderSimpleMarkdown" in page
    assert "agentSearch" in page
    assert "railBusinesses" in page
    node_eval(
        """
        let state = ask.initialAskState();
        state = ask.reduceAsk(state, {
          type: "beginSend",
          query: "a quiet coffee",
          userId: "u1",
          assistantId: "a1",
          summarize: true,
          reducedMotion: false,
        });
        assert(state.view === "leaving", "split starts");
        assert(state.pending === true, "in flight");
        assert(ask.railBusinesses(state.turns).length === 0, "places hidden");
        assert(ask.assistantBubble(state.turns[1]).kind === "pending", "pending bubble");
        state = ask.reduceAsk(state, { type: "finishPush" });
        assert(state.view === "chat", "split settles");
        state = ask.reduceAsk(state, {
          type: "complete",
          assistantId: "a1",
          results: [{ id: "cafe", name: "Paper & Rye" }],
          summary: "A quiet room for one cup.",
        });
        const bubble = ask.assistantBubble(state.turns[1]);
        assert(bubble.kind === "markdown", "summary kind");
        assert(bubble.text === "A quiet room for one cup.", "summary text");
        assert(!bubble.text.includes("Paper"), "places stay out of the bubble");
        const rail = ask.railBusinesses(state.turns);
        assert(rail.length === 1 && rail[0].id === "cafe", "rail lists the business");
        assert(state.view === "chat", "stays in the split");
        """
    )


def test_follow_up_replaces_rail_and_keeps_earlier_summary():
    node_eval(
        """
        let state = ask.initialAskState();
        state = ask.reduceAsk(state, {
          type: "beginSend", query: "a quiet coffee", userId: "u1", assistantId: "a1",
          summarize: true, reducedMotion: true,
        });
        state = ask.reduceAsk(state, {
          type: "complete", assistantId: "a1",
          results: [{ id: "cafe", name: "Paper" }],
          summary: "Quiet cups.",
        });
        state = ask.reduceAsk(state, {
          type: "beginSend", query: "which of those are open late?", userId: "u2", assistantId: "a2",
          summarize: true, reducedMotion: true,
        });
        assert(ask.railBusinesses(state.turns).length === 0, "old rail hidden while in flight");
        assert(state.turns[1].summary === "Quiet cups.", "earlier summary stays");
        state = ask.reduceAsk(state, {
          type: "complete", assistantId: "a2",
          results: [{ id: "late", name: "Afterglow" }],
          summary: "Open late.",
        });
        const rail = ask.railBusinesses(state.turns);
        assert(rail.length === 1 && rail[0].id === "late", "rail is the new set");
        assert(state.turns[1].summary === "Quiet cups.", "transcript keeps the first summary");
        assert(ask.assistantBubble(state.turns[1]).text === "Quiet cups.", "first bubble");
        assert(ask.assistantBubble(state.turns[3]).text === "Open late.", "second bubble");
        assert(ask.latestUserQuery(state.turns) === "which of those are open late?", "latest question");
        """
    )


def test_chat_redirect_keeps_debug_query_and_location_state():
    app = (ROOT / "frontend/src/App.tsx").read_text()
    assert "redirectedAskLocation" in app
    assert 'path="/chat"' in app
    assert "AskPage" in app
    assert "LandingPage" not in app
    assert "ConversationalSearchPage" not in app
    node_eval(
        """
        const next = ask.redirectedAskLocation({
          pathname: "/chat",
          search: "?debug=true",
          hash: "",
          state: { seedQuery: "donuts in Tampa", autoSend: true },
        });
        assert(next.pathname === "/", next.pathname);
        assert(next.search === "?debug=true", next.search);
        assert(next.state.seedQuery === "donuts in Tampa", "seed");
        assert(next.state.autoSend === true, "autoSend");
        const other = ask.redirectedAskLocation({ pathname: "/search", search: "?debug=true", state: { q: 1 } });
        assert(other.pathname === "/search", "search stays");
        assert(other.state.q === 1, "other state");
        """
    )


def test_explore_filters_and_map_points():
    page = (ROOT / "frontend/src/pages/SearchResultsPage.tsx").read_text()
    chips = (ROOT / "frontend/src/components/search/FilterChips.tsx").read_text()
    results_map = (ROOT / "frontend/src/components/map/ResultsMap.tsx").read_text()
    assert "filterBusinesses" in page
    assert "search(" in page
    assert "ResultsMap" in page
    assert "bg-accent" in chips
    assert "EXPLORE_TILE_URL" in results_map
    assert "mapPoints" in results_map
    node_eval(
        """
        const items = [
          { id: "a", isOpen: true, priceLabel: "$$", categories: "Coffee, Tea", latitude: 1, longitude: 2 },
          { id: "b", isOpen: false, priceLabel: "$$", categories: "Coffee", latitude: null, longitude: null },
          { id: "c", isOpen: true, priceLabel: "$", categories: "Parks", latitude: 3, longitude: 4 },
        ];
        const open = explore.filterBusinesses(items, { openOnly: true, price: null, category: "" });
        assert(open.map((row) => row.id).join(",") === "a,c", "open filter");
        const price = explore.filterBusinesses(items, { openOnly: false, price: "$$", category: "coffee" });
        assert(price.map((row) => row.id).join(",") === "a,b", "price and category");
        const points = explore.mapPoints(price);
        assert(points.length === 1 && points[0].lat === 1 && points[0].lng === 2, "map plots coords only");
        assert(explore.EXPLORE_TILE_URL.includes("openstreetmap.org"), explore.EXPLORE_TILE_URL);
        assert(explore.RAIL_TILE_URL.includes("basemaps.cartocdn.com"), explore.RAIL_TILE_URL);
        """
    )


def test_ask_about_place_opens_split_and_sends():
    page = (ROOT / "frontend/src/pages/BusinessDetailsPage.tsx").read_text()
    assert "Ask about this place" in page
    assert "askAboutPlaceTarget" in page
    node_eval(
        """
        const target = ask.askAboutPlaceTarget("Trend Eye Care");
        assert(target.to === "/", "home");
        assert(target.state.autoSend === true, "sends");
        assert(target.state.seedQuery.includes("Trend Eye Care"), target.state.seedQuery);
        let state = ask.initialAskState();
        state = ask.reduceAsk(state, {
          type: "beginSend",
          query: target.state.seedQuery,
          userId: "u",
          assistantId: "a",
          summarize: true,
          reducedMotion: false,
          force: true,
        });
        assert(state.view === "leaving", "split");
        assert(state.pending === true, "request running");
        assert(state.turns[0].role === "user", "question");
        assert(state.turns[0].text === target.state.seedQuery, "query");
        const skipped = ask.reduceAsk(ask.initialAskState(), {
          type: "beginSend",
          query: target.state.seedQuery,
          userId: "u",
          assistantId: "a",
          summarize: true,
          reducedMotion: true,
        });
        assert(skipped.view === "chat", "reduced motion skips the push");
        """
    )


def test_starter_fills_draft_and_does_not_send():
    page = (ROOT / "frontend/src/pages/AskPage.tsx").read_text()
    assert "STARTERS" in page
    assert "A quiet coffee" not in page or "starter.title" in page
    node_eval(
        """
        assert(ask.STARTERS.map((row) => row.title).join("|") === "A quiet coffee|A late bite|A patio|Somewhere for kids", "starters");
        const state = ask.reduceAsk(ask.initialAskState(), { type: "starter", title: "A quiet coffee" });
        assert(state.draft === "A quiet coffee", "draft");
        assert(state.turns.length === 0, "does not send");
        assert(state.view === "search", "stays on the hero");
        assert(state.pending === false, "not in flight");
        """
    )


def test_summary_off_shows_count_and_keeps_rail():
    node_eval(
        """
        let state = ask.reduceAsk(ask.initialAskState(), { type: "toggleSummary" });
        assert(state.summaryOn === false, "off");
        state = ask.reduceAsk(state, {
          type: "beginSend", query: "a patio", userId: "u", assistantId: "a",
          summarize: state.summaryOn, reducedMotion: true,
        });
        state = ask.reduceAsk(state, {
          type: "complete", assistantId: "a",
          results: [{ id: "1" }, { id: "2" }],
          summary: "",
        });
        const bubble = ask.assistantBubble(state.turns[1]);
        assert(bubble.kind === "text" && bubble.text === "2 places", bubble.text);
        assert(ask.railBusinesses(state.turns).length === 2, "rail still lists them");
        assert(ask.placeCountLabel(1) === "1 place", "singular");
        const empty = ask.assistantBubble({
          id: "e", role: "assistant", results: [], summary: "Nothing quiet enough.",
          pending: false, error: null, stopped: false, summarize: true,
        });
        assert(empty.kind === "markdown", "empty still shows the summary");
        assert(empty.text.includes("Nothing quiet enough."), empty.text);
        assert(empty.text.includes(ask.NO_MATCH_MESSAGE), "no-match line");
        const bare = ask.assistantBubble({
          id: "e2", role: "assistant", results: [], summary: "",
          pending: false, error: null, stopped: false, summarize: false,
        });
        assert(bare.kind === "text" && bare.text === ask.NO_MATCH_MESSAGE, bare.text);
        """
    )


def test_stop_then_new_search_returns_to_hero():
    page = (ROOT / "frontend/src/pages/AskPage.tsx").read_text()
    assert "clearSession" in page
    assert 'type: "stopped"' in page
    assert 'type: "newSearch"' in page
    node_eval(
        """
        let state = ask.reduceAsk(ask.initialAskState(), {
          type: "beginSend", query: "a late bite", userId: "u", assistantId: "a",
          summarize: true, reducedMotion: true,
        });
        state = ask.reduceAsk(state, { type: "stopped", assistantId: "a" });
        const bubble = ask.assistantBubble(state.turns[1]);
        assert(bubble.kind === "text" && bubble.text === ask.STOPPED_MESSAGE, bubble.text);
        assert(state.view === "chat", "still in the split");
        assert(ask.railBusinesses(state.turns).length === 0, "no places");
        state = ask.reduceAsk(state, { type: "newSearch" });
        assert(state.view === "search", "hero");
        assert(state.turns.length === 0, "thread cleared");
        assert(state.draft === "", "draft cleared");
        assert(state.pending === false, "idle");
        """
    )


def test_phone_panes_switch_and_there_is_no_tab_bar():
    page = (ROOT / "frontend/src/pages/AskPage.tsx").read_text()
    assert "Places" in page and "Chat" in page
    assert "splitPaneClass" in page
    shell = (ROOT / "frontend/src/components/layout/AppShell.tsx").read_text()
    assert "<nav" not in shell
    node_eval(
        """
        assert(ask.splitPaneClass("places", "places") === "flex", "places on");
        assert(ask.splitPaneClass("places", "chat") === "hidden lg:flex", "chat off");
        assert(ask.splitPaneClass("chat", "chat") === "flex", "chat on");
        assert(ask.shellChrome().showTabBar === false, "no tab bar");
        """
    )


def test_category_replaces_the_inflight_search():
    page = (ROOT / "frontend/src/pages/AskPage.tsx").read_text()
    assert "force: true" in page
    assert "abortRef" in page
    node_eval(
        """
        const names = ask.CATEGORIES.map((row) => row.name);
        assert(names.join("|") === "Restaurants|Coffee shops|Clinics|Salons|Dental care|Fitness", names.join("|"));
        let state = ask.reduceAsk(ask.initialAskState(), {
          type: "beginSend", query: "a quiet coffee", userId: "u1", assistantId: "a1",
          summarize: true, reducedMotion: true,
        });
        const blocked = ask.reduceAsk(state, {
          type: "beginSend", query: "Find coffee shops near me", userId: "u2", assistantId: "a2",
          summarize: true, reducedMotion: true,
        });
        assert(blocked.turns.length === 2, "in-flight send is ignored");
        state = ask.reduceAsk(state, {
          type: "beginSend", query: "Find coffee shops near me", userId: "u2", assistantId: "a2",
          summarize: true, reducedMotion: true, force: true,
        });
        assert(state.turns.filter((turn) => turn.role === "assistant" && turn.pending).length === 1, "one pending");
        assert(state.turns[state.turns.length - 1].id === "a2", "new reply");
        assert(ask.latestUserQuery(state.turns) === "Find coffee shops near me", "category query");
        """
    )


def test_rail_row_has_no_similarity_score():
    rail = (ROOT / "frontend/src/components/ask/PlaceRail.tsx").read_text()
    assert "Similarity" not in rail
    assert "RAIL_TILE_URL" in rail
    assert "placeRowMeta" in rail
    lightbox = (ROOT / "frontend/src/components/ask/PlaceLightbox.tsx").read_text()
    assert "fetchBusiness" in lightbox
    assert "fetchReviews" in lightbox
    assert "Full page" in lightbox
    assert "REVIEW_PAGE_SIZE" in lightbox
    node_eval(
        """
        assert(ask.placeRowMeta("Coffee, Tea", "Tampa") === "Coffee · Tampa", "meta");
        assert(ask.REVIEW_PAGE_SIZE === 3, "page size");
        assert(ask.escapePinAttr('A & B "C"') === "A &amp; B &quot;C&quot;", "escape");
        assert(ask.NO_MATCH_MESSAGE.includes("Nothing in the catalog is close"), "no match");
        """
    )


def test_readme_features_describe_the_ask_face():
    text = (ROOT / "README.md").read_text()
    features = text.split("## Features", 1)[1].split("## ", 1)[0]
    lowered = features.lower()
    assert "home is the ask screen" in lowered
    assert "rail" in lowered
    assert "same chrome" in lowered
    assert "above the cards" not in lowered
    assert "navigates to explore" not in lowered
    assert "separate search" not in lowered


def test_debug_and_session_stay_on_the_ask_page():
    page = (ROOT / "frontend/src/pages/AskPage.tsx").read_text()
    assert "appendTraceCard" in page
    assert "openDebugPanel" in page
    assert "getChatId" in page
    assert "setChatId" in page
    assert "saveLastSearch" in page
    assert "seedQuery" in page
    assert "autoSend" in page
    node_eval(
        """
        const prefilled = ask.reduceAsk(ask.initialAskState(), { type: "prefill", draft: "parks in Tampa" });
        assert(prefilled.draft === "parks in Tampa", "prefill");
        assert(prefilled.view === "search", "hero");
        assert(prefilled.turns.length === 0, "does not send");
        """
    )
