import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { Outlet } from "react-router-dom";
import { fetchHealth } from "../../api/client";
import { formatCorpusLabel, shellChrome } from "../../lib/askFace";
import { DebugNavLink } from "../../lib/debugQuery";
import { setCorpusFromHealth } from "../../state/corpus";

export default function AppShell() {
  const chrome = shellChrome();
  const [chromeLabel, setChromeLabel] = useState("");

  useEffect(() => {
    let cancelled = false;
    fetchHealth()
      .then((health) => {
        if (cancelled) return;
        setCorpusFromHealth(health || {});
        setChromeLabel(formatCorpusLabel(health || {}));
      })
      .catch(() => {
        /* The bar still renders without a catalog count. */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="flex h-svh flex-col overflow-hidden">
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <header className="glass-thick z-20 shrink-0 border-b-0">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <DebugNavLink to="/" className="flex min-w-0 items-center gap-2.5">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-accent text-accent-fg">
              <Sparkles className="size-4" strokeWidth={2.25} />
            </span>
            <span className="min-w-0">
              <span className="block text-base font-semibold leading-5 tracking-tight text-accent">
                {chrome.brand}
              </span>
              <span className="hidden text-xs font-medium tracking-widest text-faint sm:block">
                {chrome.kicker}
              </span>
            </span>
          </DebugNavLink>
          <div className="flex items-center gap-4">
            {chrome.links.map((link) => (
              <DebugNavLink
                key={link.to}
                to={link.to}
                className={({ isActive }) =>
                  `text-sm font-medium ${isActive ? "text-accent" : "text-muted hover:text-ink"}`
                }
              >
                {link.label}
              </DebugNavLink>
            ))}
            {chromeLabel ? <p className="text-sm text-muted">{chromeLabel}</p> : null}
          </div>
        </div>
      </header>
      <main id="content" className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        <Outlet />
      </main>
    </div>
  );
}
