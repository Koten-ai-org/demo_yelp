import { useState } from "react";
import {
  Coffee,
  Dumbbell,
  Scissors,
  Smile,
  Sparkles,
  Stethoscope,
  UtensilsCrossed,
  type LucideIcon,
} from "lucide-react";
import { CATEGORIES } from "../../lib/askFace";

const ICONS: Record<(typeof CATEGORIES)[number]["id"], LucideIcon> = {
  restaurants: UtensilsCrossed,
  coffee: Coffee,
  clinics: Stethoscope,
  salons: Scissors,
  dental: Smile,
  fitness: Dumbbell,
};

export function CategoryExplorer({ onSelect }: { onSelect: (query: string) => void }) {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  return (
    <div className="max-w-xl">
      <div className="glass-thick rounded-card px-4 py-3">
        <div className="flex items-start gap-3">
          <span
            className="grid size-8 shrink-0 place-items-center rounded-lg bg-accent text-accent-fg"
            aria-hidden="true"
          >
            <Sparkles className="size-4" strokeWidth={2.25} />
          </span>
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-ink">Here are some places you can explore!</h2>
            <p className="mt-1 text-sm leading-6 text-muted">
              While I prepare your recommendations, browse these popular business categories.
            </p>
          </div>
        </div>
        <p className="mt-3 flex items-center gap-2 text-sm text-muted">
          <span
            className="finder-spin size-3.5 shrink-0 rounded-full border-2 border-line-strong border-t-accent"
            aria-hidden="true"
          />
          Finding places that match your search...
        </p>
      </div>
      <ul className="mt-3 grid grid-cols-1 gap-3 min-[420px]:grid-cols-2">
        {CATEGORIES.map((category) => {
          const Icon = ICONS[category.id];
          const selected = selectedId === category.id;
          return (
            <li key={category.id}>
              <button
                type="button"
                aria-pressed={selected}
                onClick={() => {
                  setSelectedId(category.id);
                  onSelect(category.searchQuery);
                }}
                className={
                  selected
                    ? "glass-thick flex w-full items-center gap-3 rounded-card px-3 py-3 text-left outline-2 outline-offset-2 outline-accent"
                    : "glass-thick flex w-full items-center gap-3 rounded-card px-3 py-3 text-left transition duration-150 outline-offset-2 motion-safe:hover:-translate-y-0.5 hover:outline-2 hover:outline-accent"
                }
              >
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent">
                  <Icon className="size-5" strokeWidth={2.25} aria-hidden="true" />
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-sm font-semibold text-ink">{category.name}</span>
                  <span className="block truncate text-xs text-muted">{category.subtitle}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
