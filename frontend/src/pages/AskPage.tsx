import { useCallback, useEffect, useMemo, useReducer, useRef, type RefObject } from "react";
import { Keyboard } from "lucide-react";
import { useLocation } from "react-router-dom";
import { agentSearch, isAbortError } from "../api/client";
import type { BusinessCard } from "../api/types";
import { CategoryExplorer } from "../components/ask/CategoryExplorer";
import { Composer } from "../components/ask/Composer";
import { PlaceRail } from "../components/ask/PlaceRail";
import { ErrorBanner } from "../components/common/States";
import {
  PUSH_MS,
  STARTERS,
  assistantBubble,
  latestUserQuery,
  railBusinesses,
  reduceAsk,
  initialAskState,
  splitPaneClass,
  type AskPane,
  type AskState,
} from "../lib/askFace";
import { debugQueryValue, useDebugNavigate } from "../lib/debugQuery";
import { normalizeBusiness, summaryFromResponse } from "../lib/normalize";
import { renderSimpleMarkdown } from "../lib/simpleMarkdown";
import { clearSession, getChatId, saveLastSearch, setChatId } from "../state/session";

type ChatLocState = {
  seedQuery?: string;
  autoSend?: boolean;
};

let turnSeq = 0;

/** Session-local turn ids. `crypto.randomUUID` is missing outside a secure context. */
function nextTurnId(): string {
  turnSeq += 1;
  return `t${turnSeq}`;
}

export default function AskPage() {
  const loc = useLocation();
  const nav = useDebugNavigate();
  const locState = (loc.state as ChatLocState | null) || null;
  const seedQuery = locState?.seedQuery?.trim() || "";
  const autoSend = Boolean(locState?.autoSend && seedQuery);
  const [state, dispatch] = useReducer(
    reduceAsk<BusinessCard>,
    undefined,
    initialAskState<BusinessCard>
  );
  const threadRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const genRef = useRef(0);
  const seedAppliedRef = useRef(false);
  const pendingRef = useRef(false);
  const summaryRef = useRef(true);
  pendingRef.current = state.pending;
  summaryRef.current = state.summaryOn;

  const sendQuery = useCallback(async (raw: string, opts?: { force?: boolean }) => {
    const query = raw.trim();
    if (!query) return;
    if (pendingRef.current && !opts?.force) return;
    pendingRef.current = true;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const gen = ++genRef.current;
    const summarize = summaryRef.current;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const userId = nextTurnId();
    const assistantId = nextTurnId();
    dispatch({
      type: "beginSend",
      query,
      userId,
      assistantId,
      summarize,
      reducedMotion,
      force: opts?.force,
    });

    try {
      const data = await agentSearch(query, getChatId(), {
        aiProcessResult: summarize,
        debug: debugQueryValue(window.location.search),
        signal: controller.signal,
      });
      if (gen !== genRef.current) return;
      if (typeof window.appendTraceCard === "function") {
        window.appendTraceCard(query, data);
        window.openDebugPanel?.();
      }
      const results = Array.isArray(data.results) ? data.results : [];
      const summary = summarize ? summaryFromResponse(data.answer, data.structured_answer) : "";
      setChatId(data.chat_id);
      saveLastSearch({
        query,
        answer: summary,
        results,
        chatId: data.chat_id,
      });
      dispatch({ type: "complete", assistantId, results, summary });
    } catch (err) {
      if (gen !== genRef.current) return;
      if (isAbortError(err) || controller.signal.aborted) {
        dispatch({ type: "stopped", assistantId });
        return;
      }
      const message = err instanceof Error ? err.message : String(err);
      dispatch({ type: "failed", assistantId, message });
    } finally {
      if (gen === genRef.current) abortRef.current = null;
    }
  }, []);

  useEffect(() => {
    if (!seedQuery || seedAppliedRef.current) return;
    seedAppliedRef.current = true;
    if (autoSend) {
      nav("/", { replace: true, state: { seedQuery, autoSend: false } });
      void sendQuery(seedQuery, { force: true });
      return;
    }
    dispatch({ type: "prefill", draft: seedQuery });
  }, [seedQuery, autoSend, nav, sendQuery]);

  useEffect(() => {
    if (state.view !== "leaving") return;
    const id = window.setTimeout(() => dispatch({ type: "finishPush" }), PUSH_MS);
    return () => window.clearTimeout(id);
  }, [state.view]);

  useEffect(() => {
    const node = threadRef.current;
    if (!node) return;
    node.scrollTop = node.scrollHeight;
  }, [state.turns, state.view]);

  function stopSearch() {
    abortRef.current?.abort();
  }

  function newSearch() {
    genRef.current += 1;
    abortRef.current?.abort();
    abortRef.current = null;
    pendingRef.current = false;
    clearSession();
    dispatch({ type: "newSearch" });
  }

  function onStarter(title: string) {
    dispatch({ type: "starter", title });
    requestAnimationFrame(() => {
      document.getElementById("ask-composer")?.focus();
    });
  }

  const railHits = useMemo(
    () => railBusinesses(state.turns).map((card, index) => normalizeBusiness(card, index)),
    [state.turns]
  );
  const railQuery = latestUserQuery(state.turns);
  const split = state.view !== "search";

  return (
    <div className="relative flex h-full min-h-0 flex-1 flex-col overflow-hidden">
      {split ? (
        <Split
          state={state}
          railHits={railHits}
          railQuery={railQuery}
          threadRef={threadRef}
          onDraft={(draft) => dispatch({ type: "setDraft", draft })}
          onToggle={() => dispatch({ type: "toggleSummary" })}
          onPane={(pane) => dispatch({ type: "setPane", pane })}
          onSubmit={() => void sendQuery(state.draft)}
          onCategory={(query) => void sendQuery(query, { force: true })}
          onStop={stopSearch}
          onNewSearch={newSearch}
        />
      ) : null}
      {state.view !== "chat" ? (
        <Hero
          state={state}
          onDraft={(draft) => dispatch({ type: "setDraft", draft })}
          onToggle={() => dispatch({ type: "toggleSummary" })}
          onSubmit={() => void sendQuery(state.draft)}
          onStarter={onStarter}
        />
      ) : null}
    </div>
  );
}

function Split({
  state,
  railHits,
  railQuery,
  threadRef,
  onDraft,
  onToggle,
  onPane,
  onSubmit,
  onCategory,
  onStop,
  onNewSearch,
}: {
  state: AskState<BusinessCard>;
  railHits: ReturnType<typeof normalizeBusiness>[];
  railQuery: string;
  threadRef: RefObject<HTMLDivElement | null>;
  onDraft: (draft: string) => void;
  onToggle: () => void;
  onPane: (pane: AskPane) => void;
  onSubmit: () => void;
  onCategory: (query: string) => void;
  onStop: () => void;
  onNewSearch: () => void;
}) {
  return (
    <div
      className={
        state.view === "leaving"
          ? "mode-push-in chat-pane absolute inset-0 z-10 flex min-h-0 flex-col lg:flex-row"
          : "chat-pane flex min-h-0 flex-1 flex-col lg:flex-row"
      }
    >
      <div className="pointer-events-none fixed inset-0 z-0 bg-black/20" aria-hidden="true" />
      <div className="flex shrink-0 gap-2 p-2 lg:hidden">
        <button
          type="button"
          onClick={() => onPane("places")}
          className={
            state.pane === "places"
              ? "h-10 flex-1 rounded-full bg-accent text-sm font-medium text-accent-fg"
              : "photo-label h-10 flex-1 rounded-full text-sm font-medium"
          }
        >
          Places
        </button>
        <button
          type="button"
          onClick={() => onPane("chat")}
          className={
            state.pane === "chat"
              ? "h-10 flex-1 rounded-full bg-accent text-sm font-medium text-accent-fg"
              : "photo-label h-10 flex-1 rounded-full text-sm font-medium"
          }
        >
          Chat
        </button>
      </div>
      <div
        className={`${splitPaneClass(state.pane, "places")} relative z-10 min-h-0 flex-1 flex-col lg:h-full lg:w-96 lg:flex-none lg:border-r lg:border-white/25`}
      >
        <PlaceRail query={railQuery} hits={railHits} pending={state.pending} />
      </div>
      <section
        className={`${splitPaneClass(state.pane, "chat")} relative z-10 min-h-0 min-w-0 flex-1 flex-col`}
      >
        <div className="stagger-in flex shrink-0 flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <p className="photo-label min-w-0 truncate text-sm font-medium">{railQuery}</p>
          <div className="flex shrink-0 items-center gap-3">
            <SummaryToggle checked={state.summaryOn} onChange={onToggle} variant="light" />
            {state.pending ? (
              <button
                type="button"
                onClick={onStop}
                className="h-10 rounded-full bg-surface px-4 text-sm font-medium text-ink"
              >
                Stop
              </button>
            ) : null}
            <button
              type="button"
              onClick={onNewSearch}
              className="h-10 rounded-full bg-surface px-4 text-sm font-medium text-ink transition-colors duration-150 hover:bg-white/80"
            >
              New Search
            </button>
          </div>
        </div>
        {state.banner ? (
          <div className="px-4 sm:px-6">
            <ErrorBanner message={state.banner} onDismiss={onNewSearch} />
          </div>
        ) : null}
        <div ref={threadRef} className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-6 sm:px-6">
          {state.turns.map((turn, index) =>
            turn.role === "user" ? (
              <p
                key={turn.id}
                className="stagger-in lift ml-auto w-fit max-w-md whitespace-pre-wrap rounded-full bg-accent px-4 py-2 text-sm leading-6 text-accent-fg"
                style={{ animationDelay: `${index * 70}ms` }}
              >
                {turn.text}
              </p>
            ) : (
              <AssistantBubble key={turn.id} turn={turn} index={index} onCategory={onCategory} />
            )
          )}
        </div>
        <div className="search-shell stagger-in shrink-0 px-4 pt-2 pb-4 sm:px-6">
          <div className="mx-auto w-full max-w-2xl">
            <Composer
              value={state.draft}
              onChange={onDraft}
              onSubmit={onSubmit}
              pending={state.pending}
            />
            <p className="photo-label mx-auto mt-2 flex w-fit items-center justify-center gap-2 text-center text-xs">
              <Keyboard className="size-3.5 shrink-0" strokeWidth={2.25} aria-hidden="true" />
              Press Enter to search · Shift + Enter for a new line
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}

function AssistantBubble({
  turn,
  index,
  onCategory,
}: {
  turn: Extract<AskState<BusinessCard>["turns"][number], { role: "assistant" }>;
  index: number;
  onCategory: (query: string) => void;
}) {
  const bubble = assistantBubble(turn);
  if (bubble.kind === "pending") {
    return (
      <div className="max-w-xl">
        <CategoryExplorer onSelect={onCategory} />
      </div>
    );
  }
  return (
    <div
      className="stagger-in lift max-w-xl rounded-card bg-surface px-4 py-4"
      style={{ animationDelay: `${index * 70}ms` }}
    >
      {bubble.kind === "markdown" ? (
        <div className="text-sm leading-6 text-ink">{renderSimpleMarkdown(bubble.text)}</div>
      ) : (
        <p className="text-sm leading-6 text-ink">{bubble.text}</p>
      )}
    </div>
  );
}

function Hero({
  state,
  onDraft,
  onToggle,
  onSubmit,
  onStarter,
}: {
  state: AskState<BusinessCard>;
  onDraft: (draft: string) => void;
  onToggle: () => void;
  onSubmit: () => void;
  onStarter: (title: string) => void;
}) {
  return (
    <div
      className={
        state.view === "leaving"
          ? "mode-push-out absolute inset-0 flex flex-col overflow-y-auto px-4 py-8 sm:px-6"
          : "relative flex min-h-0 flex-1 flex-col overflow-y-auto px-4 py-8 sm:px-6"
      }
    >
      <div className="pointer-events-none fixed inset-0 z-0 bg-black/20" aria-hidden="true" />
      <div className="landing relative z-10 m-auto w-full">
        <h1 className="hero-title text-center">
          Ask About Places in <span className="hero-accent">Philadelphia</span>
        </h1>
        <p className="photo-label mt-3 text-center text-xs">Powered by Yelp Demo Data</p>
        <p className="hero-lead mx-auto mt-4 text-center">
          Tell us what you're looking for. We'll find places that match your vibe.
        </p>
        <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
          <SummaryToggle checked={state.summaryOn} onChange={onToggle} variant="chip" />
        </div>
        <div className="search-shell mx-auto mt-8 max-w-2xl">
          <Composer value={state.draft} onChange={onDraft} onSubmit={onSubmit} pending={state.pending} />
          <p className="glass-dark mx-auto mt-3 flex w-fit max-w-full items-center justify-center gap-2 rounded-full px-3 py-1.5 text-center text-sm text-white/85">
            <Keyboard className="size-3.5 shrink-0" strokeWidth={2.25} aria-hidden="true" />
            Press Enter to search · Shift + Enter for a new line
          </p>
        </div>
        <div className="mt-8 grid grid-cols-2 gap-3 lg:grid-cols-4">
          {STARTERS.map((starter, index) => (
            <button
              key={starter.key}
              type="button"
              onClick={() => onStarter(starter.title)}
              className="glass-thick stagger-in flex min-h-16 items-center gap-3 rounded-card px-3 py-3 text-left transition duration-150 hover:-translate-y-0.5 hover:bg-white/95"
              style={{ animationDelay: `${index * 60}ms` }}
            >
              <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-accent-soft text-sm font-semibold text-accent">
                {starter.key}
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-ink">{starter.title}</span>
                <span className="block text-xs text-muted">{starter.note}</span>
              </span>
            </button>
          ))}
        </div>
        <div className="mt-7 flex items-center gap-4">
          <span className="hidden h-px min-w-8 flex-1 bg-white/45 sm:block" aria-hidden="true" />
          <p className="landing-note flex-1 text-center sm:flex-none">
            Not sure where to start? Try one of these suggestions.
          </p>
          <span className="hidden h-px min-w-8 flex-1 bg-white/45 sm:block" aria-hidden="true" />
        </div>
      </div>
    </div>
  );
}

function SummaryToggle({
  checked,
  onChange,
  variant,
}: {
  checked: boolean;
  onChange: () => void;
  variant: "chip" | "light";
}) {
  const id = variant === "chip" ? "ai-summary-hero" : "ai-summary";
  return (
    <div
      className={
        variant === "chip"
          ? "flex items-center gap-2 rounded-full bg-ink/40 px-3 py-1.5 text-sm text-white"
          : "photo-label flex items-center gap-2 text-sm font-medium"
      }
    >
      <span id={`${id}-label`}>AI summary</span>
      <button
        type="button"
        id={id}
        role="switch"
        aria-checked={checked}
        aria-labelledby={`${id}-label`}
        onClick={onChange}
        className={`relative h-6 w-11 shrink-0 rounded-full transition-colors duration-150 ${
          checked ? "bg-accent" : "bg-line"
        }`}
      >
        <span
          aria-hidden
          className={`block size-5 rounded-full bg-surface shadow-composer transition-transform duration-150 ${
            checked ? "translate-x-5" : "translate-x-0.5"
          }`}
        />
      </button>
    </div>
  );
}
