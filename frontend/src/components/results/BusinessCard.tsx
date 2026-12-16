import { Star } from "lucide-react";
import type { UiBusiness } from "../../api/types";
import { DebugLink } from "../../lib/debugQuery";
import { placeRowMeta } from "../../lib/askFace";

type Props = {
  business: UiBusiness;
  compact?: boolean;
};

function Stars({ rating }: { rating: number | null }) {
  if (rating == null) return null;
  return (
    <span className="inline-flex items-center gap-1 text-accent font-semibold text-sm">
      <Star className="size-4 fill-accent text-accent" strokeWidth={2} aria-hidden="true" />
      {rating.toFixed(1)}
    </span>
  );
}

export default function BusinessCard({ business, compact }: Props) {
  const meta = placeRowMeta(business.categories, business.city);
  return (
    <DebugLink
      to={`/business/${encodeURIComponent(business.id)}`}
      state={{ business: business.raw }}
      className="group block overflow-hidden rounded-card border border-line bg-surface shadow-composer transition-shadow hover:shadow-md"
      target="_blank"
    >
      {!compact && (
        <div className="aspect-[16/10] overflow-hidden bg-canvas">
          <img
            src={business.image}
            alt=""
            className="w-full h-full object-cover group-hover:scale-[1.02] transition-transform"
          />
        </div>
      )}
      <div className={`p-4 ${compact ? "flex gap-3 items-start" : ""}`}>
        {compact && (
          <img
            src={business.image}
            alt=""
            className="w-16 h-16 rounded-xl object-cover shrink-0 bg-canvas"
          />
        )}
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <h3 className="font-semibold text-accent truncate">{business.title}</h3>
            <Stars rating={business.rating} />
          </div>
          <div className="mt-1 flex flex-wrap gap-x-2 gap-y-1 text-xs text-muted">
            {meta && <span>{meta}</span>}
            {business.priceLabel && <span>· {business.priceLabel}</span>}
            {business.isOpen === true && <span className="text-accent">· Open</span>}
            {business.isOpen === false && <span>· Closed</span>}
          </div>
          {business.location && (
            <p className="mt-1 text-sm text-muted truncate">{business.location}</p>
          )}
          {business.description && (
            <p className="mt-2 text-sm text-ink line-clamp-2">{business.description}</p>
          )}
          {business.reviewCount && (
            <p className="mt-2 text-xs text-muted">{business.reviewCount} reviews</p>
          )}
        </div>
      </div>
    </DebugLink>
  );
}
