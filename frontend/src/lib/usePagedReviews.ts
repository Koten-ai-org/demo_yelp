import { useEffect, useRef, useState, type RefObject } from "react";
import { fetchReviews, isAbortError } from "../api/client";
import type { ReviewItem, ReviewsResponse } from "../api/types";
import { REVIEW_PAGE_SIZE, shouldRequestNextReviewPage } from "./askFace";

function reviewKey(review: ReviewItem): string {
  if (review.review_id) return `id:${review.review_id}`;
  return `row:${review.user_id || ""}|${review.author}|${review.date}|${review.stars}|${review.text}`;
}

/**
 * Load review pages of REVIEW_PAGE_SIZE. The first page loads with the business.
 * A later page loads only when the sentinel intersects and the previous page
 * reported more reviews. A short or empty page clears that flag, so the
 * sentinel unmounts and no further request is sent.
 */
export function usePagedReviews(
  businessId: string,
  rootRef?: RefObject<HTMLElement | null>
) {
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [initialLoading, setInitialLoading] = useState(Boolean(businessId));
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [note, setNote] = useState("");
  const sentinelRef = useRef<HTMLDivElement>(null);
  const offsetRef = useRef(0);
  const hasMoreRef = useRef(false);
  const loadingRef = useRef(false);
  const generationRef = useRef(0);
  const keysRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    const generation = ++generationRef.current;
    const controller = new AbortController();
    keysRef.current = new Set();
    offsetRef.current = 0;
    hasMoreRef.current = false;
    loadingRef.current = true;
    setReviews([]);
    setHasMore(false);
    setNote("");
    setLoadingMore(false);
    setInitialLoading(Boolean(businessId));

    if (!businessId) {
      loadingRef.current = false;
      setInitialLoading(false);
      return;
    }

    void (async () => {
      try {
        const rev = await fetchReviews(businessId, REVIEW_PAGE_SIZE, controller.signal, 0);
        if (generation !== generationRef.current) return;
        acceptPage(rev, generation);
      } catch (e) {
        if (generation !== generationRef.current || isAbortError(e)) return;
        setReviews([]);
        setNote("Reviews could not be loaded.");
        hasMoreRef.current = false;
        setHasMore(false);
      } finally {
        if (generation === generationRef.current) {
          loadingRef.current = false;
          setInitialLoading(false);
        }
      }
    })();

    return () => controller.abort();
  }, [businessId]);

  function acceptPage(rev: ReviewsResponse, generation: number) {
    if (generation !== generationRef.current) return;
    const rows = Array.isArray(rev.reviews) ? rev.reviews : [];
    const fresh: ReviewItem[] = [];
    for (const row of rows) {
      const key = reviewKey(row);
      if (keysRef.current.has(key)) continue;
      keysRef.current.add(key);
      fresh.push(row);
    }
    if (fresh.length) setReviews((prev) => prev.concat(fresh));
    const more = fresh.length > 0 && rev.has_more === true;
    hasMoreRef.current = more;
    setHasMore(more);
    offsetRef.current = typeof rev.next_offset === "number" ? rev.next_offset : offsetRef.current + REVIEW_PAGE_SIZE;
    if (!fresh.length && rev.error) setNote("Reviews could not be loaded.");
  }

  useEffect(() => {
    const sentinel = sentinelRef.current;
    if (!sentinel || !hasMore || initialLoading) return;
    const root = rootRef?.current ?? document.getElementById("content");
    const generation = generationRef.current;
    const controller = new AbortController();
    const observer = new IntersectionObserver(
      (entries) => {
        if (!entries.some((entry) => entry.isIntersecting)) return;
        if (
          !shouldRequestNextReviewPage({
            hasMore: hasMoreRef.current,
            loading: loadingRef.current,
          })
        ) {
          return;
        }
        const offset = offsetRef.current;
        loadingRef.current = true;
        setLoadingMore(true);
        void (async () => {
          try {
            const rev = await fetchReviews(businessId, REVIEW_PAGE_SIZE, controller.signal, offset);
            if (generation !== generationRef.current) return;
            acceptPage(rev, generation);
          } catch (e) {
            if (generation !== generationRef.current || isAbortError(e)) return;
            hasMoreRef.current = false;
            setHasMore(false);
            setNote("Reviews could not be loaded.");
          } finally {
            if (generation === generationRef.current) {
              loadingRef.current = false;
              setLoadingMore(false);
            }
          }
        })();
      },
      { root, rootMargin: "120px" }
    );
    observer.observe(sentinel);
    return () => {
      controller.abort();
      observer.disconnect();
    };
  }, [businessId, hasMore, initialLoading, reviews.length, rootRef]);

  return { reviews, initialLoading, loadingMore, hasMore, note, sentinelRef };
}
