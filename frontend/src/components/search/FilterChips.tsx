import { filterBusinesses } from "../../lib/exploreView";

export { filterBusinesses };

type Props = {
  openOnly: boolean;
  setOpenOnly: (v: boolean) => void;
  price: string | null;
  setPrice: (v: string | null) => void;
  category: string;
  setCategory: (v: string) => void;
  categories: string[];
};

function pill(active: boolean) {
  return active
    ? "h-10 rounded-full bg-accent px-4 text-sm font-medium text-accent-fg"
    : "h-10 rounded-full border border-line bg-surface px-4 text-sm font-medium text-muted hover:text-ink";
}

export default function FilterChips(props: Props) {
  const prices = ["$", "$$", "$$$", "$$$$"];
  return (
    <div className="flex flex-wrap gap-2 items-center" role="group" aria-label="Filters">
      <button
        type="button"
        aria-pressed={props.openOnly}
        onClick={() => props.setOpenOnly(!props.openOnly)}
        className={pill(props.openOnly)}
      >
        Open Now
      </button>
      {prices.map((p) => (
        <button
          key={p}
          type="button"
          aria-pressed={props.price === p}
          onClick={() => props.setPrice(props.price === p ? null : p)}
          className={pill(props.price === p)}
        >
          {p}
        </button>
      ))}
      {props.categories.slice(0, 6).map((c) => (
        <button
          key={c}
          type="button"
          aria-pressed={props.category === c}
          onClick={() => props.setCategory(props.category === c ? "" : c)}
          className={pill(props.category === c)}
        >
          {c}
        </button>
      ))}
    </div>
  );
}
