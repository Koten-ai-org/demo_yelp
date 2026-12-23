import { useEffect, useState, type ReactNode } from "react";
import { MapContainer, Marker, TileLayer, useMap } from "react-leaflet";
import { List, Map as MapIcon, Star } from "lucide-react";
import L from "leaflet";
import type { UiBusiness } from "../../api/types";
import { escapePinAttr, pinInitials, placeRowMeta } from "../../lib/askFace";
import { mapPoints, RAIL_TILE_ATTRIBUTION, RAIL_TILE_URL } from "../../lib/exploreView";
import { PlaceLightbox } from "./PlaceLightbox";

type View = "listings" | "map";

export function PlaceRail({
  query,
  hits,
  pending = false,
}: {
  query: string;
  hits: UiBusiness[];
  pending?: boolean;
}) {
  const [view, setView] = useState<View>("listings");
  const [selectedId, setSelectedId] = useState<string | null>(hits[0]?.id ?? null);
  const [openId, setOpenId] = useState<string | null>(null);
  const hitKey = hits.map((hit) => hit.id).join("|");

  useEffect(() => {
    setSelectedId(hits[0]?.id ?? null);
    setOpenId(null);
  }, [hitKey, hits]);

  const openHit = hits.find((hit) => hit.id === openId) ?? null;

  function openPlace(id: string) {
    setSelectedId(id);
    setOpenId(id);
  }

  return (
    <>
      <aside className="flex h-full min-h-0 w-full flex-col">
        <div className="shrink-0 px-4 pt-4">
          <div className="glass relative grid grid-cols-2 rounded-full p-1" role="group" aria-label="Place view">
            <span
              aria-hidden
              className="view-pill pointer-events-none absolute inset-y-1 left-1 right-1/2 rounded-full bg-surface shadow-composer transition-transform duration-200"
              style={{ transform: view === "map" ? "translateX(100%)" : "translateX(0)" }}
            />
            <ViewTab
              active={view === "listings"}
              label="Listings"
              onClick={() => setView("listings")}
              icon={<List className="size-4" strokeWidth={2.25} />}
            />
            <ViewTab
              active={view === "map"}
              label="Map"
              onClick={() => setView("map")}
              icon={<MapIcon className="size-4" strokeWidth={2.25} />}
            />
          </div>
          <p className="photo-label mt-3 truncate text-sm font-medium">{query || "Closest places"}</p>
        </div>
        {view === "listings" ? (
          <ul className="mt-3 min-h-0 flex-1 space-y-2 overflow-y-auto px-3 pb-4">
            {hits.length === 0 ? (
              <li className="px-1 text-sm leading-6 text-white">
                {pending ? "Finding places that match your search..." : "No close places for that prompt."}
              </li>
            ) : (
              hits.map((hit, index) => {
                const active = hit.id === selectedId;
                const meta = placeRowMeta(hit.categories, hit.city);
                return (
                  <li key={hit.id} className="stagger-in" style={{ animationDelay: `${index * 55}ms` }}>
                    <button
                      type="button"
                      onClick={() => openPlace(hit.id)}
                      aria-pressed={active}
                      className={
                        active
                          ? "lift flex w-full items-center gap-3 rounded-card border border-accent bg-surface px-3 py-3 text-left"
                          : "lift flex w-full items-center gap-3 rounded-card border border-transparent bg-surface px-3 py-3 text-left hover:border-white"
                      }
                    >
                      <img src={hit.image} alt="" className="size-11 shrink-0 rounded-full object-cover" />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-semibold text-accent">{hit.title}</span>
                        {meta ? <span className="block truncate text-xs text-muted">{meta}</span> : null}
                        <Rating rating={hit.rating} reviewCount={hit.reviewCount} />
                      </span>
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        ) : (
          <div className="mt-3 flex min-h-0 flex-1 flex-col px-3 pb-3">
            <PlacesMap hits={hits} selectedId={selectedId} onSelect={openPlace} />
          </div>
        )}
      </aside>
      {openHit ? <PlaceLightbox business={openHit} onClose={() => setOpenId(null)} /> : null}
    </>
  );
}

function Rating({ rating, reviewCount }: { rating: number | null; reviewCount: string }) {
  if (rating == null && !reviewCount) return null;
  return (
    <span
      className="mt-1 flex items-center gap-1"
      aria-label={rating != null ? `${rating.toFixed(1)} out of 5 stars` : undefined}
    >
      {rating != null ? (
        <span className="inline-flex gap-0.5" aria-hidden="true">
          {Array.from({ length: 5 }, (_, index) => (
            <Star
              key={index}
              className={
                index < Math.round(rating) ? "size-3 fill-accent text-accent" : "size-3 text-line-strong"
              }
              strokeWidth={2}
            />
          ))}
        </span>
      ) : null}
      {rating != null ? (
        <span className="text-xs font-medium tabular-nums text-ink">{rating.toFixed(1)}</span>
      ) : null}
      {reviewCount ? <span className="text-xs text-muted">{reviewCount} reviews</span> : null}
    </span>
  );
}

function ViewTab({
  active,
  label,
  onClick,
  icon,
}: {
  active: boolean;
  label: string;
  onClick: () => void;
  icon: ReactNode;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={onClick}
      className={
        active
          ? "relative z-10 flex h-10 items-center justify-center gap-2 text-sm font-medium text-ink"
          : "relative z-10 flex h-10 items-center justify-center gap-2 text-sm font-medium text-muted"
      }
    >
      {icon}
      {label}
    </button>
  );
}

const PIN_W = 40;
const PIN_H = 52;
let pinSeq = 0;

function pinIcon(photo: string, name: string, selected: boolean) {
  const clipId = `pin-face-${pinSeq++}`;
  const stroke = selected ? "#3e46d4" : "#cfd3dc";
  const strokeWidth = selected ? "1.6" : "1";
  const face = photo
    ? `<image href="${escapePinAttr(photo)}" x="3.5" y="3.5" width="17" height="17" clip-path="url(#${clipId})" preserveAspectRatio="xMidYMid slice"/>`
    : `<circle cx="12" cy="12" r="8.5" fill="#3e46d4"/><text x="12" y="12.4" text-anchor="middle" dominant-baseline="central" fill="#f7f8ff" font-size="7" font-weight="700" font-family="Plus Jakarta Sans, sans-serif">${escapePinAttr(pinInitials(name))}</text>`;
  const html = `<svg class="place-pin-shape" xmlns="http://www.w3.org/2000/svg" width="${PIN_W}" height="${PIN_H}" viewBox="-1.2 -1.2 26.4 34.4" role="img" aria-label="${escapePinAttr(name)}"><defs><clipPath id="${clipId}"><circle cx="12" cy="12" r="8.5"/></clipPath></defs><path d="M12 0C5.4 0 0 5.4 0 12c0 7.2 12 20 12 20s12-12.8 12-20C24 5.4 18.6 0 12 0z" fill="#ffffff" stroke="${stroke}" stroke-width="${strokeWidth}"/>${face}</svg>`;
  return L.divIcon({
    className: "place-pin",
    html,
    iconSize: [PIN_W, PIN_H],
    iconAnchor: [20, 50],
  });
}

function InvalidateSize() {
  const map = useMap();
  useEffect(() => {
    const fit = () => map.invalidateSize();
    const id = window.requestAnimationFrame(fit);
    const timer = window.setTimeout(fit, 200);
    return () => {
      window.cancelAnimationFrame(id);
      window.clearTimeout(timer);
    };
  }, [map]);
  return null;
}

function PlacesMap({
  hits,
  selectedId,
  onSelect,
}: {
  hits: UiBusiness[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const plotted = mapPoints(hits);
  if (!plotted.length) {
    return <p className="px-1 text-sm leading-6 text-white">No map coordinates in these results.</p>;
  }
  const points = plotted.map((row) => [row.lat, row.lng] as [number, number]);
  return (
    <div className="relative min-h-80 flex-1 overflow-hidden rounded-card border border-line">
      <MapContainer center={points[0]} zoom={12} scrollWheelZoom className="absolute inset-0 h-full w-full">
        <TileLayer attribution={RAIL_TILE_ATTRIBUTION} url={RAIL_TILE_URL} maxZoom={19} />
        <InvalidateSize />
        <FitBounds points={points} />
        {plotted.map(({ item, lat, lng }) => (
          <Marker
            key={`${item.id}:${item.id === selectedId ? "1" : "0"}`}
            position={[lat, lng]}
            icon={pinIcon(item.images[0] || "", item.title, item.id === selectedId)}
            eventHandlers={{ click: () => onSelect(item.id) }}
          />
        ))}
      </MapContainer>
    </div>
  );
}

function FitBounds({ points }: { points: [number, number][] }) {
  const map = useMap();
  const key = points.map((point) => point.join(",")).join("|");
  useEffect(() => {
    const id = window.requestAnimationFrame(() => {
      map.invalidateSize();
      if (!points.length) return;
      if (points.length === 1) {
        map.setView(points[0], 15);
        return;
      }
      map.fitBounds(points, { padding: [36, 36] });
    });
    return () => window.cancelAnimationFrame(id);
    // key is the coordinate list. points is a new array every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, key]);
  return null;
}
