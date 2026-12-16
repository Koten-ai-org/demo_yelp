/** Pure ask-screen decisions. The React page applies these; pytest runs them in Node. */

export const COMPOSER_MAX_HEIGHT = 208;
export const COMPOSER_MAX_LENGTH = 2000;
export const PUSH_MS = 780;
export const REVIEW_PAGE_SIZE = 3;

export const STOPPED_MESSAGE = "You stopped this search.";
export const NO_MATCH_MESSAGE =
  "Nothing in the catalog is close. Try a vibe — a quiet coffee, a patio, a late bite, somewhere for kids.";

export const STARTERS = [
  { key: "C", title: "A quiet coffee", note: "Low noise, morning light" },
  { key: "L", title: "A late bite", note: "Open after the kitchens close" },
  { key: "P", title: "A patio", note: "Air, shade, a table outside" },
  { key: "K", title: "Somewhere for kids", note: "Room for small guests" },
];

export const CATEGORIES = [
  { id: "restaurants", name: "Restaurants", subtitle: "Dining & food", searchQuery: "Find restaurants near me" },
  { id: "coffee", name: "Coffee shops", subtitle: "Coffee & cafés", searchQuery: "Find coffee shops near me" },
  { id: "clinics", name: "Clinics", subtitle: "Healthcare", searchQuery: "Find clinics near me" },
  { id: "salons", name: "Salons", subtitle: "Hair & beauty", searchQuery: "Find salons near me" },
  { id: "dental", name: "Dental care", subtitle: "Dentists", searchQuery: "Find dental clinics near me" },
  { id: "fitness", name: "Fitness", subtitle: "Gyms & wellness", searchQuery: "Find gyms and fitness centers near me" },
];

export type AskView = "search" | "leaving" | "chat";
export type AskPane = "places" | "chat";

export type UserTurn = { id: string; role: "user"; text: string };
export type AssistantTurn<T> = {
  id: string;
  role: "assistant";
  results: T[];
  summary: string;
  pending: boolean;
  error: string | null;
  stopped: boolean;
  summarize: boolean;
};
export type AskTurn<T> = UserTurn | AssistantTurn<T>;

export type AskState<T> = {
  draft: string;
  summaryOn: boolean;
  turns: AskTurn<T>[];
  pending: boolean;
  pane: AskPane;
  view: AskView;
  banner: string;
};

export type AskAction<T> =
  | { type: "setDraft"; draft: string }
  | { type: "toggleSummary" }
  | { type: "starter"; title: string }
  | { type: "prefill"; draft: string }
  | {
      type: "beginSend";
      query: string;
      userId: string;
      assistantId: string;
      summarize: boolean;
      reducedMotion: boolean;
      force?: boolean;
    }
  | { type: "complete"; assistantId: string; results: T[]; summary: string }
  | { type: "failed"; assistantId: string; message: string }
  | { type: "stopped"; assistantId: string }
  | { type: "finishPush" }
  | { type: "setPane"; pane: AskPane }
  | { type: "newSearch" };

export function initialAskState<T>(): AskState<T> {
  return {
    draft: "",
    summaryOn: true,
    turns: [],
    pending: false,
    pane: "chat",
    view: "search",
    banner: "",
  };
}

export function composerCanSend(value: string, pending: boolean): boolean {
  return Boolean(value.trim()) && !pending;
}

export function enterShouldSend(opts: {
  key: string;
  shiftKey: boolean;
  composing: boolean;
  coarsePointer: boolean;
}): boolean {
  if (opts.key !== "Enter" || opts.shiftKey || opts.composing) return false;
  if (opts.coarsePointer) return false;
  return true;
}

/** Cap the measured field. Past the cap, the textarea scrolls instead of growing. */
export function nextComposerHeight(
  scrollHeight: number,
  max = COMPOSER_MAX_HEIGHT
): { height: number; overflowY: "auto" | "hidden" } {
  const height = Math.min(Math.max(0, scrollHeight), max);
  return {
    height,
    overflowY: scrollHeight > max + 1 ? "auto" : "hidden",
  };
}

export function placeCountLabel(count: number): string {
  return `${count} place${count === 1 ? "" : "s"}`;
}

export function placeRowMeta(categories: string, city: string): string {
  const category = (categories || "").split(",")[0]?.trim() || "";
  return [category, (city || "").trim()].filter(Boolean).join(" · ");
}

export function escapePinAttr(value: string): string {
  return value.replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");
}

export type Bubble =
  | { kind: "pending" }
  | { kind: "text"; text: string }
  | { kind: "markdown"; text: string };

export function assistantBubble<T>(turn: AssistantTurn<T>): Bubble {
  if (turn.pending) return { kind: "pending" };
  if (turn.stopped) return { kind: "text", text: STOPPED_MESSAGE };
  if (turn.error) return { kind: "text", text: turn.error };
  if (turn.results.length === 0) {
    const summary = turn.summarize ? turn.summary.trim() : "";
    if (!summary) return { kind: "text", text: NO_MATCH_MESSAGE };
    return { kind: "markdown", text: `${summary}\n\n${NO_MATCH_MESSAGE}` };
  }
  if (!turn.summarize) return { kind: "text", text: placeCountLabel(turn.results.length) };
  return { kind: "markdown", text: turn.summary };
}

/** Rail follows the latest assistant turn. Pending replies hide places. */
export function railBusinesses<T>(turns: AskTurn<T>[]): T[] {
  for (let i = turns.length - 1; i >= 0; i--) {
    const turn = turns[i];
    if (turn.role !== "assistant") continue;
    if (turn.pending) return [];
    return turn.results;
  }
  return [];
}

export function latestUserQuery<T>(turns: AskTurn<T>[]): string {
  for (let i = turns.length - 1; i >= 0; i--) {
    const turn = turns[i];
    if (turn.role === "user") return turn.text;
  }
  return "";
}

/** Phone width shows one pane. `lg` reveals both via the `lg:flex` class. */
export function splitPaneClass(selected: AskPane, pane: AskPane): string {
  return selected === pane ? "flex" : "hidden lg:flex";
}

export function reduceAsk<T>(state: AskState<T>, action: AskAction<T>): AskState<T> {
  switch (action.type) {
    case "setDraft":
      return { ...state, draft: action.draft };
    case "toggleSummary":
      return { ...state, summaryOn: !state.summaryOn };
    case "starter":
      return { ...state, draft: action.title };
    case "prefill":
      return { ...state, draft: action.draft };
    case "beginSend": {
      const query = action.query.trim();
      if (!query) return state;
      if (state.pending && !action.force) return state;
      const kept = state.turns.filter((turn) => !(turn.role === "assistant" && turn.pending));
      const view: AskView =
        state.view === "search" ? (action.reducedMotion ? "chat" : "leaving") : state.view;
      const assistant: AssistantTurn<T> = {
        id: action.assistantId,
        role: "assistant",
        results: [],
        summary: "",
        pending: true,
        error: null,
        stopped: false,
        summarize: action.summarize,
      };
      return {
        ...state,
        draft: "",
        pending: true,
        pane: "chat",
        view,
        banner: "",
        turns: [...kept, { id: action.userId, role: "user", text: query }, assistant],
      };
    }
    case "complete":
      return {
        ...state,
        pending: false,
        turns: state.turns.map((turn) =>
          turn.role === "assistant" && turn.id === action.assistantId
            ? {
                ...turn,
                pending: false,
                results: action.results,
                summary: action.summary,
                error: null,
                stopped: false,
              }
            : turn
        ),
      };
    case "failed": {
      const exists = state.turns.some(
        (turn) => turn.role === "assistant" && turn.id === action.assistantId
      );
      if (!exists) return { ...state, pending: false, banner: action.message };
      return {
        ...state,
        pending: false,
        banner: "",
        turns: state.turns.map((turn) =>
          turn.role === "assistant" && turn.id === action.assistantId
            ? { ...turn, pending: false, error: action.message, stopped: false, results: [] }
            : turn
        ),
      };
    }
    case "stopped":
      return {
        ...state,
        pending: false,
        turns: state.turns.map((turn) =>
          turn.role === "assistant" && turn.id === action.assistantId
            ? { ...turn, pending: false, stopped: true, error: null, results: [], summary: "" }
            : turn
        ),
      };
    case "finishPush":
      return state.view === "leaving" ? { ...state, view: "chat" } : state;
    case "setPane":
      return { ...state, pane: action.pane };
    case "newSearch":
      return { ...initialAskState<T>(), summaryOn: state.summaryOn };
    default:
      return state;
  }
}

export function shellChrome() {
  return {
    brand: "LocalAI",
    kicker: "DISCOVER LOCAL",
    links: [{ label: "Explore", to: "/search" }],
    showHome: false,
    showAskAi: false,
    showTabBar: false,
  };
}

export function formatCorpusLabel(health: {
  business_count?: number | null;
  corpus_label?: string | null;
}): string {
  if (typeof health.business_count !== "number" || !(health.business_count > 0)) return "";
  const noun = (health.corpus_label || "businesses").trim() || "businesses";
  return `${health.business_count.toLocaleString()} ${noun}`;
}

/** `/chat` becomes `/` with the query string and location state unchanged. */
export function redirectedAskLocation(input: {
  pathname: string;
  search: string;
  hash?: string;
  state?: unknown;
}): { pathname: string; search: string; hash: string; state: unknown } {
  const hash = input.hash ?? "";
  const state = input.state ?? null;
  if (input.pathname !== "/chat") {
    return { pathname: input.pathname, search: input.search, hash, state };
  }
  return { pathname: "/", search: input.search, hash, state };
}

export function askAboutPlaceTarget(name: string): {
  to: "/";
  state: { seedQuery: string; autoSend: true };
} {
  const place = name.trim() || "this place";
  return {
    to: "/",
    state: {
      seedQuery: `What should I know about ${place}?`,
      autoSend: true,
    },
  };
}
