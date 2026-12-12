import React from "react";

/** Fixed, non-interactive aurora + dot-grid background used behind every page. */
export function Backdrop({ intense = false }: { intense?: boolean }) {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-surface">
      <div className="blob" style={{ width: 520, height: 520, top: "-12%", left: "-8%", background: "#6a56f5", opacity: intense ? 0.45 : 0.3 }} />
      <div className="blob" style={{ width: 460, height: 460, bottom: "-15%", right: "-6%", background: "#1fb5c9", animationDelay: "-6s", opacity: intense ? 0.38 : 0.22 }} />
      <div className="blob" style={{ width: 300, height: 300, top: "40%", left: "55%", background: "#ff8a5c", animationDelay: "-11s", opacity: 0.12 }} />
      <div className="dot-grid absolute inset-0" />
    </div>
  );
}
