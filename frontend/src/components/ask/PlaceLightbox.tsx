import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Star, X } from "lucide-react";
import { fetchBusiness } from "../../api/client";
import type { BusinessCard, ReviewItem, UiBusiness } from "../../api/types";
import { DebugLink } from "../../lib/debugQuery";
import { normalizeBusiness } from "../../lib/normalize";
import { REVIEW_PAGE_SIZE } from "../../lib/askFace";
import { usePagedReviews } from "../../lib/usePagedReviews";

export function PlaceLightbox({
  business,
  onClose,
}: {
  business: UiBusiness;
  onClose: () => void;
}) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const scrollerRef = useRef<HTMLDivElement>(null);
  const [detail, setDetail] = useState<UiBusiness | null>(null);
  const [settled, setSettled] = useState(0);
  const { reviews, initialLoading, loadingMore, hasMore, note, sentinelRef } = usePagedReviews(
    business.id,
    scrollerRef
  );
  const place = detail ?? business;

  useEffect(() => {
    setDetail(null);
    setSettled(0);
    let cancelled = false;
    void (async () => {
      try {
        const data = await fetchBusiness(business.id);
        if (!cancelled && data.business) {
          setDetail(normalizeBusiness(data.business as BusinessCard));
        }
      } catch {
        /* The rail card still fills the dialog when the catalog has no row. */
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [business.id]);

  useEffect(() => {
    setSettled(reviews.length);
  }, [reviews.length]);

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    dialogRef.current?.querySelector<HTMLElement>("[data-close]")?.focus();

    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const node = dialogRef.current;
      if (!node) return;
      const items = [...node.querySelectorAll<HTMLElement>("a, button")].filter(
        (item) => !item.hasAttribute("disabled")
      );
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      previous?.focus();
    };
  }, [onClose]);

  if (typeof document === "undefined") return null;

  const website = place.url.replace(/^https?:\/\//, "");

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center p-4 sm:items-center">
      <button type="button" className="absolute inset-0 bg-ink/40" aria-label="Close details" onClick={onClose} />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="place-dialog-title"
        className="relative flex max-h-full min-h-0 w-full max-w-lg flex-col overflow-hidden rounded-card border border-line bg-surface shadow-composer"
      >
        <img src={place.image} alt="" className="h-48 w-full shrink-0 object-cover" />
        <button
          type="button"
          data-close
          onClick={onClose}
          aria-label="Close"
          className="absolute top-3 right-3 grid size-10 place-items-center rounded-full bg-surface text-ink"
        >
          <X className="size-4" strokeWidth={2.25} />
        </button>
        <div className="shrink-0 px-5 pt-4">
          <div className="flex items-start justify-between gap-3">
            <h2 id="place-dialog-title" className="text-xl font-semibold tracking-tight text-ink">
              {place.title}
            </h2>
            <DebugLink
              to={`/business/${encodeURIComponent(place.id)}`}
              state={{ business: place.raw }}
              className="shrink-0 text-sm font-medium text-accent hover:text-accent-hover"
            >
              Full page
            </DebugLink>
          </div>
          {place.address || place.location ? (
            <p className="mt-2 text-sm leading-6 text-muted">{place.address || place.location}</p>
          ) : null}
          {place.url ? (
            <a
              href={place.url}
              target="_blank"
              rel="noreferrer"
              className="mt-1 inline-block text-sm font-medium text-accent hover:text-accent-hover"
            >
              {website}
            </a>
          ) : null}
          {place.rating != null ? (
            <p className="mt-3 flex items-center gap-2 pb-4 text-sm text-ink">
              <Stars value={place.rating} />
              <span className="font-semibold tabular-nums">{place.rating.toFixed(1)}</span>
              <span className="text-muted">
                {place.reviewCount || (reviews.length ? String(reviews.length) : "0")} reviews
              </span>
            </p>
          ) : (
            <div className="pb-4" />
          )}
        </div>
        <div ref={scrollerRef} className="min-h-0 flex-1 overflow-y-auto border-t border-line px-5 py-4">
          <h3 className="text-sm font-semibold text-ink">Reviews</h3>
          <ul className="mt-2 space-y-3">
            {reviews.map((review, index) => (
              <ReviewRow
                key={review.review_id || `${review.author}-${index}`}
                review={review}
                enter={index >= settled}
                delay={index - settled}
              />
            ))}
          </ul>
          {hasMore ? <div ref={sentinelRef} className="h-px" aria-hidden="true" /> : null}
          {initialLoading || loadingMore ? (
            <p className="mt-4 text-sm text-faint">Loading reviews…</p>
          ) : hasMore ? null : (
            <p className={reviews.length > REVIEW_PAGE_SIZE ? "review-enter mt-4 text-sm text-faint" : "mt-4 text-sm text-faint"}>
              {note || "End of reviews"}
            </p>
          )}
        </div>
      </div>
    </div>,
    document.body
  );
}

function ReviewRow({
  review,
  enter,
  delay,
}: {
  review: ReviewItem;
  enter: boolean;
  delay: number;
}) {
  const play = useRef(enter);
  const wait = useRef(delay);
  const stars = Number(review.stars);
  return (
    <li
      className={play.current ? "review-enter border-t border-line pt-3" : "border-t border-line pt-3"}
      style={play.current ? { animationDelay: `${wait.current * 70}ms` } : undefined}
    >
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm font-semibold text-ink">{review.author || "Reviewer"}</p>
        <p className="text-xs text-faint">{review.date}</p>
      </div>
      {Number.isFinite(stars) ? <Stars value={stars} /> : null}
      <p className="mt-1 text-sm leading-6 text-muted">{review.text}</p>
    </li>
  );
}

function Stars({ value }: { value: number }) {
  const filled = Math.round(value);
  return (
    <span className="inline-flex gap-0.5" aria-hidden="true">
      {Array.from({ length: 5 }, (_, index) => (
        <Star
          key={index}
          className={index < filled ? "size-3.5 fill-accent text-accent" : "size-3.5 text-line-strong"}
          strokeWidth={2}
        />
      ))}
    </span>
  );
}
