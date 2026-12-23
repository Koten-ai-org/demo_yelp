/** Explore filter and map point selection. The page and the map both use these. */

export const EXPLORE_TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
export const EXPLORE_TILE_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OSM</a>';

// Carto light_all returns an "API key required" tile. Esri still draws streets.
// Esri's path is {z}/{y}/{x}, which is the opposite of the usual XYZ order.
export const RAIL_TILE_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}";
export const RAIL_TILE_ATTRIBUTION =
  "&copy; Esri, HERE, Garmin, USGS, OSM contributors";

export type ExploreFilterItem = {
  isOpen: boolean | null;
  priceLabel: string;
  categories: string;
};

export function filterBusinesses<T extends ExploreFilterItem>(
  items: T[],
  opts: { openOnly: boolean; price: string | null; category: string }
): T[] {
  return items.filter((b) => {
    if (opts.openOnly && b.isOpen === false) return false;
    if (opts.price && b.priceLabel !== opts.price) return false;
    if (opts.category && !b.categories.toLowerCase().includes(opts.category.toLowerCase())) {
      return false;
    }
    return true;
  });
}

export type Mappable = { latitude: number | null; longitude: number | null };

export function mapPoints<T extends Mappable>(
  items: T[]
): Array<{ item: T; lat: number; lng: number }> {
  const points: Array<{ item: T; lat: number; lng: number }> = [];
  for (const item of items) {
    if (item.latitude == null || item.longitude == null) continue;
    points.push({ item, lat: item.latitude, lng: item.longitude });
  }
  return points;
}
