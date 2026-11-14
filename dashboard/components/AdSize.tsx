"use client";
import { AlertTriangle, Download, Ruler } from "lucide-react";
import type { Creative, Placement } from "@/lib/types";
import { replaces } from "@/components/AdEditor";

/** The exact size an ad should be made at for this slot: the app's / game's own picture, at its sharpest variant. */
export function slotSize(p: Placement): { w: number; h: number } | null {
  const top = [...(p.variants ?? [])].sort((a, b) => b.width - a.width)[0];
  if (top?.width && top?.height) return { w: top.width, h: top.height };
  if (p.fallback?.width && p.fallback?.height) return { w: p.fallback.width, h: p.fallback.height };
  return null;
}

function gcd(a: number, b: number): number { return b ? gcd(b, a % b) : a; }

/** "3:1", "16:9", or "2.38:1" when there's no small whole-number ratio. */
export function shape(w: number, h: number): string {
  const g = gcd(w, h), a = w / g, b = h / g;
  if (a <= 32 && b <= 32) return `${a}:${b}`;
  const r = w / h;
  for (let d = 1; d <= 9; d++) {  // close to a simple shape: say so (120 × 121 is "about 1:1")
    const n = Math.round(r * d);
    if (n >= 1 && n <= 32 && Math.abs(n / d - r) / r < 0.02) return `about ${n / gcd(n, d)}:${d / gcd(n, d)}`;
  }
  return r >= 1 ? `${r.toFixed(2)}:1` : `1:${(1 / r).toFixed(2)}`;
}

const kindLabel = (p: Placement) => (p.integration === "sprite" ? "sprite" : "picture");

/** What size to make an ad for this slot, a template to download, and, once an ad is picked, whether it fits. */
export default function AdSize({ p, ad, compact, replaceMode }: { p: Placement; ad?: Creative | null; compact?: boolean; replaceMode?: boolean }) {
  const s = slotSize(p);
  if (!s) {
    return p.integration === "remote"
      ? <div className="flex items-center gap-1.5 text-xs text-muted"><Ruler size={13} />Any size: the app crops this photo to fit its box.</div>
      : null;
  }
  const replace = p.integration === "sprite" || (replaceMode ?? replaces(p.render));
  const sprite = p.integration === "sprite";

  let fit: { tone: "ok" | "warn"; text: string } | null = null;
  if (ad && replace) {
    const want = s.w / s.h, got = ad.width / ad.height;
    const off = Math.abs(got - want) / want;
    if (off > 0.05) {
      fit = { tone: "warn", text: `This ad is ${ad.width} × ${ad.height} px (${shape(ad.width, ad.height)}), a different shape from the ${kindLabel(p)} (${shape(s.w, s.h)}). `
        + (sprite ? "It will be shrunk to fit, with empty space around it." : "It will be trimmed at the edges to fill.") };
    } else if (ad.width < s.w * 0.75) {
      fit = { tone: "warn", text: `Right shape, but smaller (${ad.width} × ${ad.height} px) than the ${kindLabel(p)}: it may look blurry. Make it ${s.w} × ${s.h} px.` };
    } else {
      fit = { tone: "ok", text: `Fits exactly: ${ad.width} × ${ad.height} px, same shape as the ${kindLabel(p)}.` };
    }
  }

  return (
    <div className="space-y-1.5 text-xs">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-muted">
        <Ruler size={13} className="shrink-0" />
        <span>{replace ? "Make the ad" : "The picture is"} <b className="text-ink">{s.w} × {s.h} px</b> <span className="whitespace-nowrap">(shape {shape(s.w, s.h)})</span>
          {!compact && (sprite ? ", PNG with a transparent background so it sits in the game like the original."
            : replace ? ", PNG, JPEG or WebP." : `; an ad on top covers ${Math.round((p.render?.ad_size ?? 0.3) * 100)}% of its width.`)}</span>
        {!compact && p.fallback_preview_url && (
          <a href={p.fallback_preview_url} download target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-brand hover:underline">
            <Download size={12} />Original as a template
          </a>)}
      </div>
      {fit && (
        <div className={fit.tone === "ok" ? "rounded-md bg-ok-soft px-2.5 py-1.5 text-ok" : "flex gap-1.5 rounded-md bg-warn-soft px-2.5 py-1.5 text-warn"}>
          {fit.tone === "warn" && <AlertTriangle size={13} className="mt-0.5 shrink-0" />}{fit.text}
        </div>)}
    </div>
  );
}
