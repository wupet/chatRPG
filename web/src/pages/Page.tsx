import type { ReactNode } from "react";

import type { Problem } from "../api";
import { Notice } from "../ui/Notice";

/** The plain page around everything except a chat. */
export function Page({ className = "", children }: { className?: string; children: ReactNode }) {
  return (
    <main className="main">
      <div className={`wrap ${className}`}>{children}</div>
    </main>
  );
}

export function Loading({ what }: { what: string }) {
  return (
    <div role="status">
      <span className="visually-hidden">{what}</span>
      <div className="skeleton" aria-hidden="true">
        <i /> <i /> <i /> <i /> <i /> <i />
      </div>
    </div>
  );
}

export function TryAgain({ problem, onRetry }: { problem: Problem; onRetry: () => void }) {
  return (
    <Notice problem={problem}>
      <button type="button" className="button" onClick={onRetry}>
        Try again
      </button>
    </Notice>
  );
}
