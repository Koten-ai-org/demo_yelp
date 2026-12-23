import catalog from "../data/catalog.json";
import type {
  BusinessCard,
  HealthResponse,
  InsightResponse,
  ReviewItem,
  ReviewsResponse,
  SearchResponse,
  SuggestResponse,
} from "./types";

const BUSINESSES = catalog as BusinessCard[];

const STOP = new Set([
  "a", "an", "the", "for", "with", "and", "or", "to", "of", "in", "near", "on",
  "at", "me", "my", "best", "good", "find", "show", "what", "which", "are", "is",
  "i", "want", "looking", "places", "place", "some", "any", "about", "from", "by",
  "it", "this", "that", "tell", "should", "know", "before", "visiting", "now",
  "those", "them", "these", "spot", "spots", "please", "can", "you", "how",
]);

const AUTHORS: Array<[string, string]> = [
  ["Alex Morgan", "128"],
  ["Jordan Lee", "54"],
  ["Sam Patel", "312"],
  ["Riley Chen", "27"],
  ["Casey Nguyen", "89"],
];

function hash(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (Math.imul(h, 31) + s.charCodeAt(i)) >>> 0;
  return h;
}

function tokens(query: string): string[] {
  return query
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter((t) => t.length > 1 && !STOP.has(t));
}

function score(card: BusinessCard, words: string[]): number {
  if (!words.length) return 1;
  const name = (card.name || "").toLowerCase();
  const cats = (card.categories || "").toLowerCase();
  const city = `${card.city || ""} ${card.state || ""}`.toLowerCase();
  const address = (card.address || "").toLowerCase();
  const desc = (card.description || "").toLowerCase();
  let total = 0;
  for (const w of words) {
    if (name.includes(w)) total += 8;
    if (cats.includes(w)) total += 5;
    if (city.includes(w)) total += 6;
    if (address.includes(w)) total += 2;
    if (desc.includes(w)) total += 1;
  }
  return total;
}

function rank(query: string, pool: BusinessCard[], limit: number): BusinessCard[] {
  const words = tokens(query);
  const wantOpen = /\bopen\b/i.test(query);
  return pool
    .map((b) => ({ b, s: score(b, words) }))
    .filter((row) => (words.length ? row.s > 0 : true))
    .filter((row) => (wantOpen ? row.b.is_open !== "false" : true))
    .sort((a, b) => {
      if (b.s !== a.s) return b.s - a.s;
      const ra = Number(a.b.rating || 0);
      const rb = Number(b.b.rating || 0);
      if (rb !== ra) return rb - ra;
      return Number(b.b.review_count || 0) - Number(a.b.review_count || 0);
    })
    .slice(0, limit)
    .map((row) => row.b);
}

function reviewsFor(card: BusinessCard): ReviewItem[] {
  const id = card.business_id || card.name || "biz";
  const h = hash(id);
  const cat = (card.categories || "this place").split(",")[0]?.trim() || "this place";
  const city = card.city || "town";
  const texts = [
    `Came for the ${cat.toLowerCase()} and left impressed. ${card.name} feels looked-after, and the staff were easy to talk to.`,
    `Solid visit in ${city}. ${card.name} matched what I hoped for, especially if you care about ${cat.toLowerCase()}.`,
    `Would come back. ${card.address ? `The spot on ${card.address} was easy to find, and the visit was consistent.` : "The visit was consistent from start to finish."}`,
  ];
  const base = Number(card.rating || 5);
  return texts.map((text, i) => {
    const author = AUTHORS[(h + i) % AUTHORS.length];
    const stars = Math.max(3, Math.min(5, Math.round(base) - (i === 2 && h % 3 === 0 ? 1 : 0)));
    return {
      review_id: `${id}-r${i}`,
      author: author[0],
      stars: String(stars),
      text,
      date: ["Mar 2024", "Nov 2023", "Jun 2024"][i],
      user_review_count: author[1],
    };
  });
}

function insightFor(card: BusinessCard): InsightResponse {
  const cats = (card.categories || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  const primary = cats[0] || "Local business";
  const where = [card.city, card.state].filter(Boolean).join(", ");
  const reviews = reviewsFor(card);
  return {
    business_id: card.business_id || "",
    business: card,
    summary: `${card.name} is a ${primary.toLowerCase()} stop${where ? ` in ${where}` : ""}. It holds a ${card.rating || "strong"} rating across ${card.review_count || "local"} reviews.`,
    the_good: [
      card.rating
        ? `${card.rating}-star rating from ${card.review_count || "local"} reviews`
        : "Well regarded locally",
      `Known for ${primary.toLowerCase()}`,
      where ? `Based in ${where}` : "Convenient local stop",
    ],
    the_bad: [
      "Hours can change — confirm before you visit",
      cats.length > 3
        ? "A broad set of offerings, so call ahead for what you need"
        : "Popular times can mean a short wait",
    ],
    best_for: cats.slice(0, 3).length ? cats.slice(0, 3) : ["A local visit"],
    reviews,
  };
}

function findBusiness(businessId: string): BusinessCard | undefined {
  const id = decodeURIComponent(businessId || "").trim();
  return BUSINESSES.find((b) => b.business_id === id);
}

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  if (signal?.aborted) {
    return Promise.reject(new DOMException("Aborted", "AbortError"));
  }
  return new Promise((resolve, reject) => {
    const t = window.setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(t);
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

/** True when a search was cancelled via AbortController. */
export function isAbortError(e: unknown): boolean {
  if (!e || typeof e !== "object") return false;
  return (e as { name?: string }).name === "AbortError";
}

/** Header and search-loader count. The API counts Business documents in the database. */
export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch("/api/health");
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok || !body || typeof body !== "object") {
    throw new Error(`health failed (${res.status})`);
  }
  return body as HealthResponse;
}

/** Soft-fail typeahead — empty results on a short query. */
export async function fetchSuggest(query: string, limit = 8): Promise<SuggestResponse> {
  const q = (query || "").trim();
  const empty: SuggestResponse = { query: q, results: [], count: 0, source: "sample" };
  if (q.length < 2) return empty;
  await delay(120);
  const results = rank(q, BUSINESSES, Math.max(1, Math.min(limit, 20)));
  return {
    query: q,
    results,
    count: results.length,
    source: results.length ? "sample" : "empty",
    error: null,
  };
}

export type SearchOptions = {
  /** When true, include a short written summary with the cards. */
  summarize?: boolean;
  signal?: AbortSignal;
};

export type AgentSearchOptions = {
  /** Ask AI insight synthesis. The summary toggle on /chat. */
  aiProcessResult?: boolean;
  /** Truthy page debug value. Omitted or empty leaves rewind off. */
  debug?: string | null;
  signal?: AbortSignal;
};

function agentErrorMessage(body: unknown, status: number): string {
  if (body && typeof body === "object") {
    const rec = body as Record<string, unknown>;
    if (typeof rec.error === "string" && rec.error.trim()) return rec.error;
    const detail = rec.detail;
    if (typeof detail === "string" && detail.trim()) return detail;
    if (detail && typeof detail === "object") {
      const nested = detail as Record<string, unknown>;
      if (typeof nested.error === "string" && nested.error.trim()) return nested.error;
    }
  }
  return `search failed (${status})`;
}

/** Ask AI insight turn. Home and Explore use `search` on the same route. */
export async function agentSearch(
  query: string,
  chatId?: string | null,
  options?: AgentSearchOptions
): Promise<SearchResponse> {
  const q = query.trim();
  const payload: Record<string, unknown> = {
    query: q,
    chat_id: chatId || undefined,
    ai_process_result: options?.aiProcessResult ?? true,
  };
  if (options?.debug) payload.debug = options.debug;
  const res = await fetch("/api/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal: options?.signal,
  });
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) throw new Error(agentErrorMessage(body, res.status));
  if (body && typeof body === "object") {
    const err = (body as { error?: unknown }).error;
    if (typeof err === "string" && err.trim()) throw new Error(err);
  }
  return body as SearchResponse;
}

/** Home and Explore. One Zeus catalog turn. Does not mount a trace card. */
export async function search(
  query: string,
  chatId?: string | null,
  options?: SearchOptions
): Promise<SearchResponse> {
  const q = query.trim();
  const res = await fetch("/api/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      query: q,
      chat_id: chatId || undefined,
      ai_process_result: false,
    }),
    signal: options?.signal,
  });
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) throw new Error(agentErrorMessage(body, res.status));
  if (body && typeof body === "object") {
    const err = (body as { error?: unknown }).error;
    if (typeof err === "string" && err.trim()) throw new Error(err);
  }
  const data = body as SearchResponse;
  if (options?.summarize === false) {
    return { ...data, answer: "", structured_answer: null };
  }
  return data;
}

export async function fetchBusiness(businessId: string) {
  await delay(180);
  const business = findBusiness(businessId);
  if (!business) throw new Error("Business not found");
  return { business };
}

/** Business page. Zeus find, separate from the lightbox catalog lookup. */
export async function fetchBusinessPage(businessId: string, signal?: AbortSignal) {
  const res = await fetch(`/api/business/${encodeURIComponent(businessId)}`, { signal });
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok) throw new Error(agentErrorMessage(body, res.status));
  const business =
    body && typeof body === "object"
      ? (body as { business?: BusinessCard | null }).business
      : null;
  if (!business || !business.name) throw new Error("Business not found");
  return { business };
}

/** Reviews for one business. GET /api/business/{id}/reviews runs the Zeus find. */
export async function fetchReviews(
  businessId: string,
  limit = 20,
  signal?: AbortSignal,
  offset = 0
): Promise<ReviewsResponse> {
  const cap = Math.max(1, Math.min(limit, 50));
  const start = Math.max(0, Math.floor(offset) || 0);
  const empty: ReviewsResponse = {
    business_id: businessId,
    reviews: [],
    count: 0,
    offset: start,
    limit: cap,
    next_offset: start,
    has_more: false,
    source: "empty",
  };
  try {
    const res = await fetch(
      `/api/business/${encodeURIComponent(businessId)}/reviews?limit=${cap}&offset=${start}`,
      { signal }
    );
    const body: unknown = await res.json().catch(() => null);
    if (!res.ok || !body || typeof body !== "object") {
      return { ...empty, source: "error", error: `reviews failed (${res.status})` };
    }
    const data = body as ReviewsResponse;
    const reviews = Array.isArray(data.reviews) ? data.reviews : [];
    const hasMore = typeof data.has_more === "boolean" ? data.has_more : reviews.length >= cap;
    return {
      business_id: data.business_id || businessId,
      reviews,
      count: typeof data.count === "number" ? data.count : reviews.length,
      offset: start,
      limit: cap,
      next_offset: typeof data.next_offset === "number" ? data.next_offset : start + cap,
      has_more: hasMore && reviews.length > 0,
      source: data.source,
      error: data.error ?? null,
    };
  } catch (e) {
    if (isAbortError(e)) throw e;
    return {
      ...empty,
      source: "error",
      error: e instanceof Error ? e.message : String(e),
    };
  }
}

export async function fetchInsight(businessId: string): Promise<InsightResponse> {
  await delay(280);
  const business = findBusiness(businessId);
  if (!business) {
    return {
      business_id: businessId,
      summary: "",
      the_good: [],
      the_bad: [],
      best_for: [],
      reviews: [],
      error: "Business not found",
    };
  }
  return insightFor(business);
}
