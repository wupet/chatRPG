import type { ReactNode } from "react";

import type { Problem } from "../api";

export function Notice({ problem, children }: { problem: Problem; children?: ReactNode }) {
  return (
    <div className="notice" role="alert">
      <p className="notice-title">{problem.title}</p>
      <p>{problem.help}</p>
      {children && <div className="notice-actions">{children}</div>}
    </div>
  );
}
