"use client";
// A small popup card that explains a label on hover (or keyboard focus): a title, an optional value, one line of
// meaning. Rendered into <body> at a fixed position, so tables and cards that scroll or clip never cut it off.
import { useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { cx } from "@/components/ui";

type Pos = { x: number; y: number; below: boolean; lab: boolean; measured: boolean };

export function HoverCard({ title, text, value, children, className }: {
  title: React.ReactNode; text: React.ReactNode; value?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const card = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<Pos | null>(null);
  const show = () => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    const x = Math.min(Math.max(r.left + r.width / 2, 150), window.innerWidth - 150);
    setPos({ x, y: r.top - 10, below: false, lab: !!ref.current?.closest(".lab"), measured: false });
  };
  // once drawn, open underneath when the card does not fit above (and there is more room below)
  useLayoutEffect(() => {
    if (!pos || pos.measured || !card.current || !ref.current) return;
    const h = card.current.offsetHeight, r = ref.current.getBoundingClientRect();
    const below = r.top - 10 - h < 8 && window.innerHeight - r.bottom > r.top;
    setPos({ ...pos, below, y: below ? r.bottom + 10 : r.top - 10, measured: true });
  }, [pos]);
  const hide = () => setPos(null);
  return (
    <span ref={ref} tabIndex={0} onMouseEnter={show} onMouseLeave={hide} onFocus={show} onBlur={hide}
      className={cx("cursor-help underline decoration-dotted decoration-1 underline-offset-4 outline-none", className)}>
      {children}
      {pos && typeof document !== "undefined" && createPortal(
        <div ref={card} role="tooltip" className={cx("pointer-events-none fixed z-[100] w-64 print:hidden", pos.lab && "lab !bg-transparent")}
          style={{ left: pos.x, top: pos.y, transform: `translate(-50%, ${pos.below ? "0" : "-100%"})`, visibility: pos.measured ? "visible" : "hidden" }}>
          <div className="relative rounded-xl border border-line bg-surface px-3.5 py-3 text-left shadow-2xl">
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-sm font-semibold text-brand">{title}</span>
              {value != null && <span className="text-xs font-medium tabular-nums text-muted">{value}</span>}
            </div>
            <div className="mt-1.5 text-xs font-normal normal-case leading-relaxed text-ink">{text}</div>
            <span className={cx("absolute left-1/2 h-2.5 w-2.5 -translate-x-1/2 rotate-45 border-line bg-surface",
              pos.below ? "-top-[6px] border-l border-t" : "-bottom-[6px] border-b border-r")} />
          </div>
        </div>, document.body)}
    </span>
  );
}
