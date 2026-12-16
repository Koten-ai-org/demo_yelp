import { Sparkles } from "lucide-react";
import { renderSimpleMarkdown } from "../../lib/simpleMarkdown";

type Props = { text: string; title?: string };

export default function AreaSummary({ text, title = "AI Area Summary" }: Props) {
  if (!text) return null;
  const display = text.length > 1200 ? text.slice(0, 1197) + "…" : text;
  return (
    <div className="glass rounded-card p-4 md:p-5">
      <div className="flex items-center gap-2 mb-2">
        <Sparkles className="size-5 text-accent" strokeWidth={2.25} aria-hidden="true" />
        <h2 className="font-semibold text-accent">{title}</h2>
      </div>
      <div className="text-sm md:text-base text-ink max-w-prose">
        {renderSimpleMarkdown(display)}
      </div>
    </div>
  );
}
