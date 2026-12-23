import { useEffect, useMemo, useState } from "react";
import { useLocation, useParams } from "react-router-dom";
import { askAboutPlaceTarget } from "../lib/askFace";
import { DebugLink, useDebugNavigate } from "../lib/debugQuery";
import { ErrorBanner, LoadingBlock } from "../components/common/States";
import PhotoCarouselModal from "../components/gallery/PhotoCarouselModal";
import ResultsMap from "../components/map/ResultsMap";
import { fetchBusinessPage, fetchInsight, isAbortError } from "../api/client";
import { normalizeBusiness } from "../lib/normalize";
import { usePagedReviews } from "../lib/usePagedReviews";
import type {
  BusinessCard,
  InsightResponse,
  ReviewItem,
  UiBusiness,
} from "../api/types";

type ReviewSort = "high" | "low";

export default function BusinessDetailsPage() {
  const { id = "" } = useParams();
  const loc = useLocation();
  const go = useDebugNavigate();
  const seeded = (loc.state as { business?: BusinessCard } | null)?.business;

  const [biz, setBiz] = useState<UiBusiness | null>(
    seeded ? normalizeBusiness(seeded) : null
  );
  const [insight, setInsight] = useState<InsightResponse | null>(null);
  const [loading, setLoading] = useState(!seeded);
  const [insightLoading, setInsightLoading] = useState(true);
  const [error, setError] = useState("");
  /** Modal carousel index only — hero grid tiles stay fixed at 0/1/2. */
  const [galleryIndex, setGalleryIndex] = useState(0);
  const [galleryOpen, setGalleryOpen] = useState(false);
  const [reviewSort, setReviewSort] = useState<ReviewSort>("high");
  const {
    reviews,
    initialLoading: reviewsLoading,
    loadingMore: reviewsLoadingMore,
    hasMore: hasMoreReviews,
    note: reviewsNote,
    sentinelRef: reviewsSentinelRef,
  } = usePagedReviews(id);
  const [favorited, setFavorited] = useState(false);
  const [shareHint, setShareHint] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    setGalleryIndex(0);
    setReviewSort("high");
    setInsight(null);

    async function load() {
      if (!id) return;

      const businessP = (async () => {
        if (seeded) return;
        setLoading(true);
        try {
          const data = await fetchBusinessPage(id, controller.signal);
          if (!cancelled && data.business) {
            setBiz(normalizeBusiness(data.business as BusinessCard));
          }
        } catch (e) {
          if (cancelled || isAbortError(e)) return;
          setError(e instanceof Error ? e.message : String(e));
        } finally {
          if (!cancelled) setLoading(false);
        }
      })();

      await businessP;

      try {
        setInsightLoading(true);
        const ins = await fetchInsight(id);
        if (!cancelled) {
          setInsight(ins);
          if (ins.business) {
            setBiz((prev) => prev || normalizeBusiness(ins.business as BusinessCard));
          }
        }
      } catch (e) {
        if (!cancelled && !isAbortError(e)) {
          // insight is optional UX
          console.warn(e);
        }
      } finally {
        if (!cancelled) setInsightLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  const gallery = useMemo(() => {
    if (!biz) return [] as string[];
    const imgs = biz.images.length ? biz.images : biz.image ? [biz.image] : [];
    return imgs;
  }, [biz]);

  const categoryBadge = useMemo(() => {
    if (!biz?.categories) return "";
    return biz.categories.split(",")[0]?.trim() || "";
  }, [biz]);

  async function onShare() {
    const url = window.location.href;
    const title = biz?.title || "Business";
    try {
      if (navigator.share) {
        await navigator.share({ title, url });
        return;
      }
    } catch {
      /* user cancelled or share failed — fall through to clipboard */
    }
    try {
      await navigator.clipboard.writeText(url);
      setShareHint("Link copied");
      window.setTimeout(() => setShareHint(""), 2000);
    } catch {
      setShareHint("Could not copy link");
      window.setTimeout(() => setShareHint(""), 2000);
    }
  }

  function openGalleryAt(i: number) {
    if (!gallery.length) return;
    const n = gallery.length;
    setGalleryIndex(((i % n) + n) % n);
    setGalleryOpen(true);
  }

  const sortedReviews = useMemo(
    () => sortReviewsByStars(reviews, reviewSort),
    [reviews, reviewSort]
  );
  const reviewSynthLabel = biz?.reviewCount
    ? `SYNTHESIZED FROM ${biz.reviewCount} REVIEWS`
    : "SYNTHESIZED FROM REVIEWS";

  const openLabel =
    biz?.isOpen === true
      ? biz.hoursToday
        ? `Open until ${biz.hoursToday}`
        : "Open now"
      : biz?.isOpen === false
        ? "Closed"
        : biz?.hoursToday || "";

  const websiteHost = displayWebsite(biz?.url || "");

  return (
    <div className="min-h-full bg-surface/95 pb-8 text-ink">
      <header className="glass-thick sticky top-0 z-20 border-b-0">
        <div className="mx-auto flex max-w-[1280px] items-center justify-between px-4 py-4 md:px-10">
          <DebugLink
            to="/search"
            className="flex items-center gap-2 text-muted transition-colors hover:text-accent"
          >
            <span className="material-symbols-outlined">arrow_back</span>
            <span className="font-mono text-xs uppercase tracking-wider">Back to search</span>
          </DebugLink>
          <div className="flex items-center gap-2 sm:gap-4">
            {shareHint && (
              <span className="text-xs font-mono text-accent" role="status">
                {shareHint}
              </span>
            )}
            <button
              type="button"
              onClick={() => void onShare()}
              className="text-muted transition-colors hover:text-accent p-1"
              aria-label="Share"
            >
              <span className="material-symbols-outlined">share</span>
            </button>
            <button
              type="button"
              onClick={() => setFavorited((v) => !v)}
              className="text-muted transition-colors hover:text-accent p-1"
              aria-label={favorited ? "Unfavorite" : "Favorite"}
              aria-pressed={favorited}
            >
              <span
                className="material-symbols-outlined"
                style={favorited ? { fontVariationSettings: "'FILL' 1" } : undefined}
              >
                {favorited ? "favorite" : "favorite_border"}
              </span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1280px] pb-8">
        {error && (
          <div className="px-4 md:px-10 mt-4">
            <ErrorBanner message={error} />
          </div>
        )}

        {/* Hero gallery */}
        {biz && (
          <section
            className={`mt-4 grid w-full gap-2 overflow-hidden rounded-3xl px-2 md:px-10 ${
              gallery.length >= 3
                ? "grid-cols-1 md:grid-cols-4 md:grid-rows-2 h-auto md:h-[614px]"
                : gallery.length === 2
                  ? "grid-cols-1 md:grid-cols-2 h-auto md:h-[420px]"
                  : "grid-cols-1 h-[280px] md:h-[420px]"
            }`}
          >
            <button
              type="button"
              onClick={() => openGalleryAt(0)}
              className={`relative overflow-hidden rounded-xl group text-left ${
                gallery.length >= 3
                  ? "md:col-span-2 md:row-span-2 md:rounded-l-3xl min-h-[240px] md:min-h-0"
                  : "min-h-[240px] md:min-h-0 md:rounded-l-3xl"
              }`}
              aria-label="Open photo gallery"
            >
              <img
                src={gallery[0] || biz.image}
                alt=""
                className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
              />
              <div className="pointer-events-none absolute inset-0 flex items-end bg-gradient-to-t from-black/40 to-transparent p-6 md:p-8">
                {categoryBadge && (
                  <span className="rounded-full bg-white/90 px-3 py-1 font-mono text-xs uppercase tracking-wider text-accent shadow-sm backdrop-blur">
                    {categoryBadge}
                  </span>
                )}
              </div>
            </button>

            {gallery.length >= 2 && (
              <div
                className={`relative hidden overflow-hidden rounded-xl group md:block ${
                  gallery.length === 2 ? "md:rounded-r-3xl" : ""
                }`}
              >
                <button
                  type="button"
                  className="h-full w-full"
                  onClick={() => openGalleryAt(1 % gallery.length)}
                  aria-label="Open photo 2"
                >
                  <img
                    src={gallery[1] || gallery[0]}
                    alt=""
                    className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                  />
                </button>
              </div>
            )}

            {gallery.length >= 3 && (
              <div className="relative hidden overflow-hidden rounded-r-3xl group md:block">
                <button
                  type="button"
                  className="h-full w-full"
                  onClick={() => openGalleryAt(2)}
                  aria-label={`View all ${gallery.length} photos`}
                >
                  <img
                    src={gallery[2] || gallery[0]}
                    alt=""
                    className="h-full w-full object-cover transition-transform duration-700 group-hover:scale-105"
                  />
                  <div className="absolute inset-0 flex items-center justify-center bg-black/20 opacity-0 backdrop-blur-sm transition-opacity duration-300 group-hover:opacity-100">
                    <span className="flex items-center gap-2 rounded-full bg-white px-4 py-2 font-mono text-xs uppercase tracking-wider text-accent shadow-l2">
                      <span
                        className="material-symbols-outlined text-[18px]"
                        style={{ fontVariationSettings: "'FILL' 1" }}
                      >
                        grid_view
                      </span>
                      View all {gallery.length} photos
                    </span>
                  </div>
                </button>
              </div>
            )}

            {/* Mobile multi-thumb strip — tap opens carousel at that index */}
            {gallery.length > 1 && (
              <div className="flex gap-2 overflow-x-auto pb-1 md:hidden col-span-full">
                {gallery.map((src, i) => (
                  <button
                    key={`${src}-${i}`}
                    type="button"
                    onClick={() => openGalleryAt(i)}
                    className={`h-16 w-20 shrink-0 overflow-hidden rounded-lg ring-2 ${
                      galleryOpen && i === galleryIndex
                        ? "ring-accent"
                        : "ring-transparent"
                    }`}
                    aria-label={`Open photo ${i + 1}`}
                  >
                    <img src={src} alt="" className="h-full w-full object-cover" />
                  </button>
                ))}
              </div>
            )}
          </section>
        )}

        {/* Main content grid */}
        <div className="mt-8 grid grid-cols-1 gap-6 px-4 md:mt-12 md:grid-cols-12 md:gap-6 md:px-10">
          {/* Left: primary info + AI + reviews */}
          <div className="space-y-12 md:col-span-8">
            {loading && !biz && <LoadingBlock label="Loading business…" />}
            {biz && (
              <div>
                <h1 className="text-3xl font-bold tracking-tight text-ink md:text-5xl md:leading-tight">
                  {biz.title}
                </h1>
                <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-muted">
                  {biz.rating != null && (
                    <span className="flex items-center font-bold text-accent">
                      <span
                        className="material-symbols-outlined mr-1 text-[20px] text-accent"
                        style={{ fontVariationSettings: "'FILL' 1" }}
                      >
                        star
                      </span>
                      {biz.rating.toFixed(1)}
                      {biz.reviewCount ? ` (${formatReviewCount(biz.reviewCount)} reviews)` : ""}
                    </span>
                  )}
                  {biz.priceLabel && (
                    <>
                      <span aria-hidden>•</span>
                      <span>{biz.priceLabel}</span>
                    </>
                  )}
                  {openLabel && (
                    <>
                      <span aria-hidden>•</span>
                      <span>{openLabel}</span>
                    </>
                  )}
                  {biz.location && (
                    <>
                      <span aria-hidden>•</span>
                      <span className="font-medium text-accent">{biz.location}</span>
                    </>
                  )}
                </div>
                {biz.description && (
                  <p className="mt-4 max-w-3xl text-ink leading-relaxed">{biz.description}</p>
                )}
                <button
                  type="button"
                  onClick={() => {
                    const target = askAboutPlaceTarget(biz.title);
                    go(target.to, { state: target.state });
                  }}
                  className="mt-4 inline-flex h-10 items-center rounded-full bg-accent px-4 text-sm font-medium text-accent-fg hover:bg-accent-hover"
                >
                  Ask about this place
                </button>
              </div>
            )}

            {/* AI Review Summary bento */}
            <section className="relative rounded-2xl bg-gradient-to-br from-secondary-container to-primary-container p-px shadow-l2">
              <div className="glass relative h-full overflow-hidden rounded-2xl p-6 md:p-8">
                <div
                  className="pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full bg-accent/10 blur-3xl"
                  aria-hidden
                />
                <div
                  className="pointer-events-none absolute -bottom-20 -left-20 h-48 w-48 rounded-full bg-secondary/10 blur-3xl"
                  aria-hidden
                />

                <div className="relative z-10 mb-6 flex items-center gap-3">
                  <div className="ai-gradient-bg ai-glow flex h-10 w-10 items-center justify-center rounded-full">
                    <span className="material-symbols-outlined text-white">auto_awesome</span>
                  </div>
                  <div>
                    <h2 className="ai-gradient-text text-xl font-semibold">AI Review Summary</h2>
                    <p className="mt-1 font-mono text-[12px] uppercase tracking-wider text-muted">
                      {reviewSynthLabel}
                    </p>
                  </div>
                </div>

                {insightLoading && (
                  <div className="relative z-10">
                    <LoadingBlock label="Synthesizing reviews…" />
                  </div>
                )}

                {!insightLoading && insight && (
                  <div className="relative z-10 space-y-6">
                    {insight.summary && !hasStructuredInsight(insight) && (
                      <p className="text-sm text-ink whitespace-pre-wrap line-clamp-8">
                        {insight.summary}
                      </p>
                    )}
                    <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
                      <InsightPanel
                        title="The Good"
                        icon="thumb_up"
                        tone="good"
                        items={insight.the_good}
                      />
                      <InsightPanel
                        title="The Bad"
                        icon="thumb_down"
                        tone="bad"
                        items={insight.the_bad}
                      />
                      <BestForPanel items={insight.best_for} />
                    </div>
                  </div>
                )}

                {!insightLoading && !insight && (
                  <p className="relative z-10 text-sm text-muted">
                    No insight available yet.
                  </p>
                )}
              </div>
            </section>

            <hr className="border-outline-variant/30" />

            {/* Recent Reviews. Solid card: the page sits on the cafe photo. */}
            <section className="rounded-2xl bg-white p-6 shadow-l1 md:p-8">
              <div className="mb-6 flex items-center justify-between gap-4">
                <h2 className="text-2xl font-bold tracking-tight text-ink md:text-[32px] md:leading-tight">
                  Recent Reviews
                </h2>
                {reviews.length > 0 && (
                  <label className="flex shrink-0 items-center gap-2 font-mono text-xs uppercase tracking-wider text-accent">
                    <span>Sort by</span>
                    <select
                      value={reviewSort}
                      aria-label="Sort reviews"
                      onChange={(event) => {
                        setReviewSort(event.target.value === "low" ? "low" : "high");
                      }}
                      className="rounded-lg border border-accent/20 bg-white px-3 py-2 font-mono text-xs uppercase tracking-wider text-accent"
                    >
                      <option value="high">Highest to lowest</option>
                      <option value="low">Lowest to highest</option>
                    </select>
                  </label>
                )}
              </div>

              {reviewsLoading && (
                <LoadingBlock label="Fetching reviews…" />
              )}

              {!reviewsLoading && reviews.length === 0 && (
                <p className="text-sm text-muted" role="status">
                  {reviewsNote || "No individual reviews returned for this place yet."}
                </p>
              )}

              <div className="space-y-8">
                {sortedReviews.map((r, i) => (
                  <ReviewRow key={r.review_id || r.user_id || `${r.author}-${i}`} review={r} />
                ))}
              </div>

              {hasMoreReviews ? <div ref={reviewsSentinelRef} className="h-px" aria-hidden="true" /> : null}
              {reviewsLoadingMore && (
                <p className="mt-6 text-sm text-muted" role="status">
                  Loading reviews…
                </p>
              )}
              {!reviewsLoading && !hasMoreReviews && reviews.length > 0 && (
                <p className="mt-6 text-sm text-muted" role="status">
                  End of reviews
                </p>
              )}
            </section>
          </div>

          {/* Right: sticky actions + details */}
          <div className="md:col-span-4">
            <div className="sticky top-36 space-y-6">

              <div className="overflow-hidden rounded-2xl border border-outline-variant/20 bg-white shadow-l1">
                <div className="h-48 w-full bg-surface-container-high">
                  {biz && biz.latitude != null && biz.longitude != null ? (
                    <ResultsMap items={[biz]} compact />
                  ) : (
                    <div className="flex h-full items-center justify-center gap-2 p-4 text-center text-sm text-muted">
                      <span className="material-symbols-outlined">map</span>
                      Map unavailable — no coordinates
                    </div>
                  )}
                </div>
                <div className="space-y-5 p-6">
                  {(biz?.address || biz?.location) && (
                    <div className="flex items-start gap-4">
                      <span className="material-symbols-outlined mt-1 text-outline">location_on</span>
                      <div>
                        {biz.address ? (
                          <>
                            <p className="text-ink">{biz.address}</p>
                            {(biz.city || biz.state) && (
                              <p className="text-sm text-muted">
                                {[biz.city, biz.state].filter(Boolean).join(", ")}
                              </p>
                            )}
                          </>
                        ) : (
                          <p className="text-ink">{biz.location}</p>
                        )}
                      </div>
                    </div>
                  )}

                  {(biz?.isOpen != null || biz?.hoursToday) && (
                    <div className="flex items-center gap-4">
                      <span className="material-symbols-outlined text-outline">schedule</span>
                      <div className="flex flex-1 items-center justify-between gap-2">
                        <p className="text-ink">
                          {biz.isOpen === true
                            ? "Open Now"
                            : biz.isOpen === false
                              ? "Closed"
                              : "Hours"}
                        </p>
                        {biz.hoursToday && (
                          <p className="text-sm text-muted">
                            {biz.isOpen === true ? `Closes ${biz.hoursToday}` : biz.hoursToday}
                          </p>
                        )}
                      </div>
                    </div>
                  )}

                  {websiteHost && biz?.url && (
                    <div className="flex items-center gap-4">
                      <span className="material-symbols-outlined text-outline">language</span>
                      <a
                        href={biz.url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-ink transition-colors hover:text-accent"
                      >
                        {websiteHost}
                      </a>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      </main>

      <PhotoCarouselModal
        images={gallery}
        index={galleryIndex}
        title={biz?.title}
        open={galleryOpen}
        onClose={() => setGalleryOpen(false)}
        onIndexChange={setGalleryIndex}
      />
    </div>
  );
}

function hasStructuredInsight(insight: InsightResponse): boolean {
  return (
    (insight.the_good?.length || 0) +
      (insight.the_bad?.length || 0) +
      (insight.best_for?.length || 0) >
    0
  );
}

function formatReviewCount(raw: string): string {
  const n = Number(String(raw).replace(/,/g, ""));
  if (!Number.isFinite(n)) return raw;
  return n.toLocaleString();
}

function displayWebsite(url: string): string {
  if (!url) return "";
  try {
    const u = new URL(url.startsWith("http") ? url : `https://${url}`);
    return u.hostname.replace(/^www\./, "");
  } catch {
    return url.replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0] || url;
  }
}

const MAX_INSIGHT_ITEMS_PER_COLUMN = 3;

function InsightPanel({
  title,
  icon,
  tone,
  items,
}: {
  title: string;
  icon: string;
  tone: "good" | "bad";
  items: string[];
}) {
  const heading =
    tone === "good" ? "text-accent" : "text-tertiary";
  const bulletIcon = tone === "good" ? "check_circle" : "warning";
  const bulletColor = tone === "good" ? "text-accent" : "text-tertiary";
  const visible = (items || []).slice(0, MAX_INSIGHT_ITEMS_PER_COLUMN);

  return (
    <div className="rounded-xl border border-white/40 bg-white/60 p-5">
      <h3
        className={`mb-3 flex items-center gap-2 font-mono text-xs font-bold uppercase tracking-wider ${heading}`}
      >
        <span className="material-symbols-outlined text-sm">{icon}</span>
        {title}
      </h3>
      <ul className="space-y-3 text-sm text-ink">
        {visible.length === 0 && (
          <li className="text-muted">—</li>
        )}
        {visible.map((it, i) => (
          <li key={i} className="flex items-start gap-2">
            <span className={`material-symbols-outlined mt-0.5 text-base ${bulletColor}`}>
              {bulletIcon}
            </span>
            <span>{it}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function BestForPanel({ items }: { items: string[] }) {
  const visible = (items || []).slice(0, MAX_INSIGHT_ITEMS_PER_COLUMN);
  return (
    <div className="rounded-xl border border-white/40 bg-white/60 p-5 md:col-span-1">
      <h3 className="mb-3 flex items-center gap-2 font-mono text-xs font-bold uppercase tracking-wider text-accent">
        <span className="material-symbols-outlined text-sm">target</span>
        Best For
      </h3>
      <div className="mt-2 flex flex-wrap gap-2">
        {visible.length === 0 && (
          <span className="text-sm text-muted">—</span>
        )}
        {visible.map((it, i) => (
          <span
            key={i}
            className="rounded-lg border border-accent/10 bg-surface-container px-3 py-1.5 font-mono text-xs uppercase tracking-wider text-accent"
          >
            {it}
          </span>
        ))}
      </div>
    </div>
  );
}

function ReviewRow({
  review,
}: {
  review: {
    author: string;
    stars: string;
    text: string;
    date: string;
    user_review_count?: string;
    yelping_since?: string;
  };
}) {
  const initials = initialsFrom(review.author);
  const stars = parseStars(review.stars);
  const reviewCountLabel = formatUserReviewCount(review.user_review_count);
  const meta = [reviewCountLabel, review.date].filter(Boolean).join(" · ");

  return (
    <div className="border-b border-outline-variant/30 pb-8 last:border-0">
      <div className="mb-4 flex items-start justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-surface-container-high text-lg font-semibold text-accent">
            {initials}
          </div>
          <div>
            <h4 className="text-lg font-semibold text-ink">{review.author || "Reviewer"}</h4>
            {meta && <p className="text-sm text-muted">{meta}</p>}
          </div>
        </div>
        {stars != null && <StarRow value={stars} />}
      </div>
      <p className="leading-relaxed text-ink">{review.text}</p>
    </div>
  );
}

function formatUserReviewCount(raw?: string): string {
  if (!raw) return "";
  const n = Number(String(raw).replace(/[^\d.]/g, ""));
  if (!Number.isFinite(n) || n <= 0) return "";
  const rounded = Math.round(n);
  return `${rounded.toLocaleString()} review${rounded === 1 ? "" : "s"}`;
}

function StarRow({ value }: { value: number }) {
  const full = Math.round(Math.min(5, Math.max(0, value)));
  return (
    <div className="flex shrink-0 text-accent" aria-label={`${value} stars`}>
      {Array.from({ length: 5 }, (_, i) => (
        <span
          key={i}
          className={`material-symbols-outlined text-[20px] ${
            i < full ? "text-accent" : "text-outline-variant"
          }`}
          style={i < full ? { fontVariationSettings: "'FILL' 1" } : undefined}
        >
          star
        </span>
      ))}
    </div>
  );
}

function parseStars(raw: string): number | null {
  if (!raw) return null;
  const n = Number(String(raw).replace(/[^\d.]/g, ""));
  return Number.isFinite(n) ? n : null;
}

function sortReviewsByStars(reviews: ReviewItem[], sort: ReviewSort): ReviewItem[] {
  const ranked = reviews.map((review, index) => ({ review, index }));
  ranked.sort((a, b) => {
    const av = parseStars(a.review.stars);
    const bv = parseStars(b.review.stars);
    const aMissing = av == null;
    const bMissing = bv == null;
    if (aMissing !== bMissing) return aMissing ? 1 : -1;
    if (av != null && bv != null && av !== bv) {
      return sort === "high" ? bv - av : av - bv;
    }
    return a.index - b.index;
  });
  return ranked.map((row) => row.review);
}

function initialsFrom(name: string): string {
  const parts = (name || "").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}
