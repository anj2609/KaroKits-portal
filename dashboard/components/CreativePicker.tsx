"use client";
import { Upload } from "lucide-react";
import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useLoad } from "@/lib/hooks";
import type { Creative, Page } from "@/lib/types";
import { ErrorNote, Input, Spinner, cx } from "./ui";

/** Pick one of your ads, or upload a new picture here (it joins your ads, and every earlier one stays to pick again).
 *  Given a widget spot (placementId), ads that don't fit its box can't be picked; pictures take any ad. */
export default function CreativePicker({ placementId, selected, onSelect }: { placementId?: string; selected: string | null; onSelect: (c: Creative) => void }) {
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [uploading, setUploading] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const file = useRef<HTMLInputElement>(null);
  const all = useLoad(() => api.get<Page<Creative>>("/creatives", { page_size: 100, latest_only: true }));
  const fits = useLoad(() => (placementId ? api.get<Page<Creative>>("/creatives", { compatible_with: placementId, page_size: 100, latest_only: true }) : Promise.resolve(null)), [placementId]);
  const fitIds = useMemo(() => new Set(fits.data?.items.map((c) => c.id) ?? []), [fits.data]);
  const ads = (all.data?.items ?? []).filter((c) => c.is_active && c.approval_status !== "rejected");
  const rows = ads.filter((c) => !q || `${c.name} ${c.advertiser}`.toLowerCase().includes(q.toLowerCase()));
  async function uploadNew(f?: File | null) {
    if (!f) return;
    setErr(null); setUploading(true);
    const name = f.name.replace(/\.[^.]+$/, "").slice(0, 160) || "New picture";
    const form = new FormData();
    form.append("file", f); form.append("name", name); form.append("advertiser", name); form.append("asset_type", "product_image");
    try {
      const c = await api.upload<Creative>("/creatives", form);
      const ready = can("admin") ? await api.post<Creative>(`/creatives/${c.id}/approve`) : c; // your own upload is ready to use
      await all.reload(); onSelect(ready ?? c);
    } catch (e) { setErr(e); } finally { setUploading(false); }
  }
  const uploader = can("editor") && <>
    <input ref={file} type="file" hidden accept="image/png,image/jpeg,image/webp" onChange={(e) => { uploadNew(e.target.files?.[0]); e.target.value = ""; }} />
    <button type="button" onClick={() => file.current?.click()} disabled={uploading}
      className="flex flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed border-line p-2 text-center text-sm text-muted hover:border-muted">
      <Upload size={20} />{uploading ? "Uploading…" : <><b className="text-ink">Upload a new picture</b><span className="text-xs">PNG, JPEG or WebP</span></>}
    </button></>;
  if (all.loading && !all.data || fits.loading) return <Spinner />;
  if (!ads.length) return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3"><div className="min-h-[9rem] contents">{uploader}</div></div>
      {err ? <ErrorNote error={err} /> : null}
      <p className="text-sm text-muted">No ads yet. Upload a picture here, or in <Link href="/creatives" className="text-brand underline">Ads</Link>.</p>
    </div>);
  return (
    <div>
      {err ? <div className="mb-3"><ErrorNote error={err} /></div> : null}
      {ads.length > 9 && <Input placeholder="Search your ads" value={q} onChange={(e) => setQ(e.target.value)} className="mb-3" aria-label="Search your ads" />}
      <div className="grid max-h-[50vh] grid-cols-2 gap-3 overflow-y-auto pr-1 sm:grid-cols-3">
        {uploader}
        {rows.map((c) => {
          const fit = !placementId || fitIds.has(c.id);
          return (
            <button key={c.id} onClick={() => onSelect(c)} disabled={!fit} aria-pressed={selected === c.id} title={fit ? c.name : "Doesn't fit this spot"}
              className={cx("rounded-xl border-2 p-2 text-left transition", selected === c.id ? "border-brand bg-brand-soft" : "border-line hover:border-muted", !fit && "cursor-not-allowed opacity-40")}>
              <div className="checker h-24 overflow-hidden rounded-lg"><img src={c.thumbnail_url} alt="" className="h-full w-full object-contain" /></div>
              <div className="mt-2 truncate text-sm font-medium">{c.name}</div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
