"use client";
import { Plus, Upload, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Industry, Kind } from "@/lib/brands";
import { useLoad } from "@/lib/hooks";
import { Button, Card, Chip, Empty, ErrorNote, Field, Input, Modal, PageHeader, Spinner, cx, useToast } from "@/components/ui";

// Step 1 of a brand: its name and industry (which decides its checklist), and optionally its logo and colours,
// shown as a reference while its pictures are made.
function NewBrand({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const toast = useToast();
  const inds = useLoad(() => api.get<Industry[]>("/industries"));
  const cat = useLoad(() => api.get<Kind[]>("/asset-kinds"));
  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("");
  const [q, setQ] = useState("");
  const [colours, setColours] = useState<string[]>([]);
  const [logo, setLogo] = useState<File | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const kindName = useMemo(() => Object.fromEntries((cat.data ?? []).map((k) => [k.key, k.name])), [cat.data]);
  const list = (inds.data ?? []).filter((i) => !q || i.name.toLowerCase().includes(q.toLowerCase()) ||
    i.asset_kinds.some((k) => (kindName[k] ?? k).toLowerCase().includes(q.toLowerCase())));
  const chosen = (inds.data ?? []).find((i) => i.industry === industry);
  async function create() {
    setBusy(true); setErr(null);
    try {
      const b = await api.post<any>("/brands", { name, industry, colours });
      if (logo) { const f = new FormData(); f.append("file", logo); await api.upload(`/brands/${b.id}/logo`, f); }
      toast("Brand added: here is what it needs"); router.push(`/brands/${b.id}`);
    } catch (e) { setErr(e); setBusy(false); }
  }
  return (
    <Modal wide title="Create a brand" onClose={onClose}
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!name.trim() || !industry || busy} onClick={create}>{busy ? "Creating…" : "Create and show the checklist"}</Button></>}>
      <div className="space-y-4">
        <Field label="Brand name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="FizzCo" autoFocus /></Field>
        <Field label="Industry" hint="Decides which products it can become in games. Every brand can also fill banners, posters, signs and brandable pieces (balloons, lanterns, blocks, coins).">
          <div className="space-y-2">
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search: drinks, sneakers, handbags, phones…" />
            <div className="max-h-56 overflow-y-auto rounded-lg border border-line">
              {inds.loading && !inds.data ? <Spinner /> : list.map((i) => (
                <button key={i.industry} type="button" onClick={() => setIndustry(i.industry)}
                  className={cx("flex w-full items-start gap-3 border-b border-line px-3 py-2 text-left text-sm last:border-0 hover:bg-subtle",
                    industry === i.industry && "bg-brand-soft")}>
                  <span className="w-48 shrink-0 font-medium">{i.name}{i.sensitive && <span className="ml-1 text-xs text-warn">(restricted)</span>}</span>
                  <span className="text-xs text-muted">{i.asset_kinds.length ? i.asset_kinds.map((k) => kindName[k] ?? k).join(", ") : "banners, posters and brandable pieces only"}</span>
                </button>))}
            </div>
            {chosen?.sensitive && <p className="text-xs text-warn">A restricted industry: nothing is placed until an admin opens it up in Asset types → Industries.</p>}
          </div>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Logo (optional)" hint="A reference for whoever makes the pictures; never placed by itself.">
            <div onClick={() => input.current?.click()} role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && input.current?.click()}
              className="flex h-20 cursor-pointer items-center justify-center gap-3 rounded-xl border-2 border-dashed border-line text-sm">
              <input ref={input} type="file" hidden accept="image/png,image/jpeg,image/webp" onChange={(e) => setLogo(e.target.files?.[0] ?? null)} />
              {logo ? <><img src={URL.createObjectURL(logo)} alt="" className="checker h-14 w-14 rounded object-contain" /><span>{logo.name}</span></>
                : <><Upload size={18} className="text-muted" /><span className="text-muted">Choose the logo</span></>}
            </div>
          </Field>
          <Field label="Brand colours (optional)">
            <div className="flex flex-wrap items-center gap-2">
              {colours.map((c, i) => (
                <span key={i} className="flex items-center gap-1 rounded-full border border-line py-0.5 pl-0.5 pr-2 text-xs">
                  <input type="color" value={c} onChange={(e) => setColours(colours.map((x, j) => j === i ? e.target.value : x))} className="h-6 w-6 cursor-pointer rounded-full" />
                  {c}<button type="button" onClick={() => setColours(colours.filter((_, j) => j !== i))}><X size={12} /></button>
                </span>))}
              {colours.length < 4 && <Button size="sm" onClick={() => setColours([...colours, "#e11d48"])}><Plus size={14} />Add a colour</Button>}
            </div>
          </Field>
        </div>
        {err ? <ErrorNote error={err} /> : null}
      </div>
    </Modal>
  );
}

export default function Brands() {
  const { can } = useAuth();
  const list = useLoad(() => api.get<any[]>("/brands"));
  const runs = useLoad(() => api.get<any[]>("/brand-campaigns"));
  const [adding, setAdding] = useState(false);
  const live = (id: string) => (runs.data ?? []).filter((r) => r.brand_id === id && r.status === "active");
  return (
    <>
      <PageHeader title="Brands" subtitle="Create a brand and AdForge lists exactly which pictures it needs for the games: each object, its size and shape, and where it goes. Upload them, then run it across every game."
        actions={can("editor") && <Button variant="primary" onClick={() => setAdding(true)}><Plus size={16} />Create a brand</Button>} />
      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorNote error={list.error} /> : !list.data?.length
        ? <Empty title="No brands yet">Create a brand to see its checklist.</Empty> : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {list.data.map((b) => (
              <Link key={b.id} href={`/brands/${b.id}`}><Card className="h-full p-4 transition hover:-translate-y-0.5">
                <div className="flex items-center gap-2">
                  {b.logo_url && <img src={b.logo_url} alt="" className="checker h-8 w-8 rounded object-contain" />}
                  <div className="flex-1 truncate text-base font-semibold">{b.name}</div><Chip>{b.industry_name ?? b.industry}</Chip></div>
                {b.colours?.length > 0 && <div className="mt-2 flex gap-1">{b.colours.map((c: string) => <span key={c} className="h-3 w-6 rounded" style={{ background: c }} />)}</div>}
                <div className="mt-2 text-sm text-muted">{b.kit_count} picture{b.kit_count === 1 ? "" : "s"} uploaded</div>
                {live(b.id).length > 0 && <div className="mt-2 text-sm font-medium text-ok">{live(b.id).reduce((n, r) => n + r.results.length, 0)} slots showing it now</div>}
              </Card></Link>))}
          </div>)}
      {adding && <NewBrand onClose={() => setAdding(false)} />}
    </>
  );
}
