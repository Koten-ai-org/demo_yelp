import { useLayoutEffect, useRef } from "react";
import { ArrowUp } from "lucide-react";
import {
  COMPOSER_MAX_LENGTH,
  composerCanSend,
  enterShouldSend,
  nextComposerHeight,
} from "../../lib/askFace";

type ComposerProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  pending?: boolean;
  placeholder?: string;
};

export function Composer({
  value,
  onChange,
  onSubmit,
  pending = false,
  placeholder = "Ask about local places...",
}: ComposerProps) {
  const fieldRef = useRef<HTMLTextAreaElement>(null);

  useLayoutEffect(() => {
    const field = fieldRef.current;
    if (!field) return;
    field.style.height = "auto";
    const next = nextComposerHeight(field.scrollHeight);
    field.style.height = `${next.height}px`;
    field.style.overflowY = next.overflowY;
  }, [value]);

  function submit() {
    if (!composerCanSend(value, pending)) return;
    onSubmit();
  }

  return (
    <form
      className="w-full"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className="flex items-end gap-2 rounded-composer border border-line bg-surface p-2 pl-4 shadow-composer focus-within:border-ring">
        <label className="sr-only" htmlFor="ask-composer">
          Ask about local places
        </label>
        <textarea
          id="ask-composer"
          ref={fieldRef}
          rows={1}
          value={value}
          maxLength={COMPOSER_MAX_LENGTH}
          placeholder={placeholder}
          className="composer-field max-h-52 min-h-10 w-full flex-1 resize-none bg-transparent py-2 text-base leading-6 text-ink placeholder:text-faint"
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={(event) => {
            const send = enterShouldSend({
              key: event.key,
              shiftKey: event.shiftKey,
              composing: event.nativeEvent.isComposing,
              coarsePointer: window.matchMedia("(pointer: coarse)").matches,
            });
            if (!send) return;
            event.preventDefault();
            submit();
          }}
        />
        <button
          type="submit"
          aria-label="Send"
          disabled={!composerCanSend(value, pending)}
          className="grid size-10 shrink-0 place-items-center rounded-control bg-accent text-accent-fg transition-colors duration-150 hover:bg-accent-hover disabled:bg-line disabled:text-faint"
        >
          <ArrowUp className="size-5" strokeWidth={2.25} />
        </button>
      </div>
    </form>
  );
}
