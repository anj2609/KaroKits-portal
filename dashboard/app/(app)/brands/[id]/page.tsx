"use client";
import { AlertTriangle, BarChart3, ImageUp, Undo2, Upload, X } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { BOX_STATUS, PARTS, ROLE_NAMES, ROW_STATUS, SLOT_STATUS, kindRule, type Industry, type Kind } from "@/lib/brands";
import { useLoad } from "@/lib/hooks";
import { Badge, Button, Card, Chip, Empty, ErrorNote, Field, Input, Modal, PageHeader, Select, Spinner, cx, useToast } from "@/components/ui";

function Checks({ all, value, onChange, names }: { all: string[]; value: string[]; onChange: (v: string[]) => void; names: (x: string) => string }) {
  return (
    <div className="flex flex-wrap gap-2">
      {all.map((l) => {
        const on = value.includes(l);
        return <button key={l} type="button" onClick={() => onChange(on ? value.filter((x) => x !== l) : [...value, l])}
          className={cx("rounded-full border px-3 py-1 text-xs font-medium", on ? "border-brand bg-brand-soft text-brand" : "border-line text-muted hover:bg-subtle")}>{names(l)}</button>;
      })}
    </div>
  );
}

// The brand's picture inside the game's slot: same proportions as the slot, kept in proportion, over the game's own
// picture (faded) so you see how it sits. A part (a lantern half) is cut to the part's outline, as the game does.
function InGame({ slotUrl, size, picture, part, empty, className }: { slotUrl?: string | null; size?: string | null; picture?: string | null; part?: string | null; empty?: boolean; className?: string }) {
  const [w, h] = (size ?? "1x1").split("x").map(Number);
  const mask = part && slotUrl ? { WebkitMaskImage: `url(${slotUrl})`, maskImage: `url(${slotUrl})`, WebkitMaskSize: "100% 100%", maskSize: "100% 100%" } : {};
  return (
    <div className={cx("relative overflow-hidden rounded-lg border", empty ? "border-dashed border-line bg-subtle/40" : "checker border-line", className)}
      style={{ aspectRatio: `${w || 1} / ${h || 1}` }}>
      {!empty && slotUrl && !picture && <img src={slotUrl} alt="" className="absolute inset-0 h-full w-full object-fill" />}
      {picture && <img src={picture} alt="" className="absolute inset-0 h-full w-full object-contain" style={mask} />}
      {empty && <div className="absolute inset-0 flex items-center justify-center text-[10px] text-muted">yours</div>}
    </div>
  );
}

function UploadBox({ brand, row, box, onDone }: { brand: any; row: any; box: any; onDone: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<string[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  async function send(f?: File | null) {
    if (!f) return;
    setBusy(true); setProblems([]); setWarnings([]);
    try {
      const form = new FormData(); form.append("file", f); form.append("variant", box.variant);
      const r = await api.upload<any>(`/brands/${brand.id}/checklist/${row.kind.key}`, form);
      setWarnings(r.warnings ?? []);
      toast(r.replaced ? `${row.kind.name}: replaced, and updated wherever it runs` : `${row.kind.name}: uploaded`);
      onDone();
    } catch (e) {
      const d = (e as any).details?.[0];
      setProblems(d?.errors ?? [(e as Error).message]); setWarnings(d?.warnings ?? []);
    }
    setBusy(false);
    if (input.current) input.current.value = "";
  }
  const st = BOX_STATUS[box.status] ?? BOX_STATUS.missing;
  const [w, h] = (box.example?.size ?? row.kind.size ?? "1x1").split("x").map(Number);
  const wide = w / h > 1.8;  // strips: the game's and yours one above the other
  return (
    <div className="space-y-2 rounded-lg border border-line p-2">
      <div className="flex items-center justify-between gap-1 text-xs"><span className="truncate font-medium">{box.label}</span><Badge status={st.tone} label={st.label} /></div>
      <div className={cx("grid gap-1.5", wide ? "grid-cols-1" : "grid-cols-2")}>
        <div><InGame slotUrl={box.example?.url} size={box.example?.size} /><div className="mt-0.5 text-[10px] text-muted">the game's own</div></div>
        <div><InGame slotUrl={box.example?.url} size={box.example?.size} picture={box.picture?.url} empty={!box.picture} />
          <div className="mt-0.5 text-[10px] text-muted">{box.picture ? `yours (${box.picture.width}×${box.picture.height})` : `yours: ${row.kind.width}×${row.kind.height}`}</div></div>
      </div>
      {can("editor") && (
        <>
          <input ref={input} type="file" hidden accept="image/png,image/webp,image/jpeg" onChange={(e) => send(e.target.files?.[0])} />
          <Button size="sm" className="w-full justify-center" disabled={busy} onClick={() => input.current?.click()}>
            {busy ? "Checking…" : box.picture ? <><ImageUp size={14} />Replace</> : <><Upload size={14} />Upload</>}</Button>
        </>)}
      {problems.map((p) => <div key={p} className="rounded bg-bad-soft px-2 py-1 text-[11px] text-bad">{p}</div>)}
      {warnings.map((p) => <div key={p} className="flex gap-1 rounded bg-warn-soft px-2 py-1 text-[11px] text-warn"><AlertTriangle size={12} className="mt-0.5 shrink-0" />{p}</div>)}
    </div>
  );
}

function Row({ brand, row, onDone }: { brand: any; row: any; onDone: () => void }) {
  const k: Kind = row.kind;
  const st = ROW_STATUS[row.status] ?? ROW_STATUS.missing;
  return (
    <Card className="p-4">
      <div className="space-y-4">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <div className="text-base font-semibold">{k.name}</div><Badge status={st.tone} label={`${st.label} · ${row.done} of ${row.variants.length}`} />
            <Chip>{ROLE_NAMES[k.role] ?? k.role}</Chip>
            {row.also_covered && <Chip>Also covers</Chip>}
            {row.new_for.length > 0 && <Badge status="pending" label={`New: needed by ${row.new_for.join(", ")}`} />}
          </div>
          <div className="text-sm font-medium">{kindRule(k)}{k.max_variants > 1 && row.variants.length > 1 ? ` · ${row.variants.length} versions` : ""}</div>
          {k.hint && <p className="text-sm text-muted">{k.hint}</p>}
          <div className="text-sm">Used in {row.games.map((g: any) => `${g.name} (${g.slots} slot${g.slots === 1 ? "" : "s"})`).join(", ")}</div>
          {k.category && <div className="text-xs text-muted">Product category: {k.category}</div>}
          {row.redraw.length > 0 && <div className="text-xs text-muted">Some games' own pictures aren't {k.width}×{k.height} yet ({row.redraw.join(", ")}): your picture is fitted inside them, kept in proportion.</div>}
        </div>
        <div className={cx("grid gap-3", row.kind.width / row.kind.height > 1.8 ? "grid-cols-2 md:grid-cols-3 xl:grid-cols-4" : "grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-6")}>
          {row.variants.map((b: any) => <UploadBox key={b.variant} brand={brand} row={row} box={b} onDone={onDone} />)}</div>
      </div>
    </Card>
  );
}

/** Asset types outside the brand's industry that it also supplies (FizzCo, a drinks brand, also makes popcorn). Each one
 * becomes a checklist row like any other. Universal types, the industry's own, excluded ones and types only sensitive
 * industries supply can't be picked (the server checks the same). */
function AlsoCovers({ brand, kinds, industries, editable, onDone }: { brand: any; kinds: Kind[]; industries: Industry[]; editable: boolean; onDone: () => void }) {
  const toast = useToast();
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const value: string[] = brand.also_covers ?? [];
  const ind = industries.find((i) => i.industry === brand.industry);
  const name = (k: string) => kinds.find((x) => x.key === k)?.name ?? k;
  const safe = new Set(industries.filter((i) => !i.sensitive).flatMap((i) => i.asset_kinds));
  const risky = new Set(industries.filter((i) => i.sensitive).flatMap((i) => i.asset_kinds).filter((k) => !safe.has(k)));
  const options = kinds.filter((k) => k.is_active !== false && !k.universal && !ind?.asset_kinds.includes(k.key) && !value.includes(k.key)
    && !(brand.excluded_kinds ?? []).includes(k.key) && !risky.has(k.key));
  const term = q.trim().toLowerCase();
  const matches = term ? options.filter((k) => k.name.toLowerCase().includes(term) || k.key.includes(term)).slice(0, 8) : [];
  async function save(next: string[]) {
    setBusy(true);
    try { await api.patch(`/brands/${brand.id}`, { also_covers: next }); setQ(""); toast("Saved"); onDone(); }
    catch (e) { toast((e as Error).message, "err"); }
    finally { setBusy(false); }
  }
  if (ind?.sensitive) return null;
  if (!editable && !value.length) return null;
  return (
    <div className="mb-4 flex flex-wrap items-center gap-2 text-sm">
      <span className="text-muted">Also covers:</span>
      {!value.length && <span className="text-muted">nothing outside its industry</span>}
      {value.map((k) => (
        <span key={k} className="inline-flex items-center gap-1 rounded-md bg-subtle px-2 py-0.5 text-xs text-muted">{name(k)}
          {editable && <button aria-label={`Remove ${name(k)}`} disabled={busy} className="hover:text-bad" onClick={() => save(value.filter((x) => x !== k))}><X size={12} /></button>}
        </span>))}
      {editable && (
        <div className="relative">
          <Input value={q} disabled={busy} onChange={(e) => setQ(e.target.value)} placeholder="Add an asset type…" className="h-8 w-52 py-1 text-sm"
            onKeyDown={(e) => { if (e.key === "Enter" && matches[0]) save([...value, matches[0].key]); }} />
          {matches.length > 0 && (
            <div className="absolute left-0 top-full z-10 mt-1 w-64 overflow-hidden rounded-lg border border-line bg-surface shadow-card">
              {matches.map((k) => (
                <button key={k.key} className="block w-full px-3 py-1.5 text-left text-sm hover:bg-subtle" onClick={() => save([...value, k.key])}>
                  {k.name} <span className="text-xs text-muted">{k.size}</span></button>))}
            </div>)}
          {term && !matches.length && <div className="absolute left-0 top-full z-10 mt-1 w-64 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs text-muted shadow-card">No asset type to add matches "{q.trim()}"</div>}
        </div>)}
    </div>
  );
}

function Settings({ brand, games, kinds, industries, onClose, onDone }: { brand: any; games: any[]; kinds: Kind[]; industries: Industry[]; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [industry, setIndustry] = useState(brand.industry);
  const [apps, setApps] = useState<string[]>(brand.excluded_app_ids);
  const [ex, setEx] = useState<string[]>(brand.excluded_kinds ?? []);
  const [err, setErr] = useState<unknown>(null);
  const names = Object.fromEntries(games.map((g) => [g.application_id, g.name]));
  const kindName = Object.fromEntries(kinds.map((k) => [k.key, k.name]));
  const ind = industries.find((i) => i.industry === industry);
  const possible = kinds.filter((k) => k.universal || ind?.asset_kinds.includes(k.key)).map((k) => k.key);
  async function save() {
    try { await api.patch(`/brands/${brand.id}`, { industry, excluded_app_ids: apps, excluded_kinds: ex }); toast("Saved"); onDone(); }
    catch (e) { setErr(e); }
  }
  return (
    <Modal wide title={`${brand.name}: settings`} onClose={onClose} footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" onClick={save}>Save</Button></>}>
      <div className="space-y-4">
        <Field label="Industry"><Select value={industry} onChange={(e) => setIndustry(e.target.value)}>
          {industries.map((f) => <option key={f.industry} value={f.industry}>{f.name}</option>)}</Select></Field>
        <Field label="Never show this brand in these games"><Checks all={games.map((g) => g.application_id)} value={apps} onChange={setApps} names={(id) => names[id] ?? id} /></Field>
        <Field label="Never as these objects" hint="Left out of its checklist and its campaigns.">
          <Checks all={possible} value={ex} onChange={setEx} names={(k) => kindName[k] ?? k} /></Field>
        {err ? <ErrorNote error={err} /> : null}
      </div>
    </Modal>
  );
}

function Preview({ data }: { data: any }) {
  const s = data.summary;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 text-sm">
        <Badge status="active" label={`${s.will_fill} new`} /><Badge status="scheduled" label={`${s.will_replace} replace another ad`} />
        <Badge status="inactive" label={`${s.no_picture} stay as they are`} />{s.excluded > 0 && <Badge status="inactive" label={`${s.excluded} excluded`} />}
      </div>
      {s.missing.length > 0 && <p className="text-sm text-muted">Still missing in the checklist: {s.missing.join(", ")}. Those slots keep the game's own picture.</p>}
      {data.games.map((g: any) => (
        <Card key={g.application_id} className="overflow-hidden">
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
            <div className="font-semibold">{g.name}</div>
            {g.theme_fit.length > 0 && <Badge status="active" label={`good fit: ${g.theme_fit.join(", ")}`} />}
            {g.themes.map((t: string) => <Chip key={t}>{t}</Chip>)}
          </div>
          <table className="w-full text-sm"><tbody>
            {g.slots.map((x: any) => (
              <tr key={x.placement_id} className="border-b border-line last:border-0">
                <td className="w-24 px-4 py-2"><InGame slotUrl={x.shape_url} size={x.size} picture={x.creative_url} part={x.part} className="w-16" /></td>
                <td className="px-2 py-2"><div className="font-medium">{x.name}</div>
                  <div className="text-xs text-muted">{x.kind_name}{x.variant ? ` (${x.variant})` : ""}{x.part ? ` · ${PARTS[x.part] ?? x.part}: cut from the whole` : ""} · {x.size}</div></td>
                <td className="px-4 py-2 text-muted">{x.current.length ? `now: ${x.current.map((c: any) => c.advertiser).join(", ")}` : "now: the game's own picture"}</td>
                <td className="px-4 py-2 text-right">
                  <Badge status={SLOT_STATUS[x.status]?.tone ?? "inactive"} label={x.status === "no_picture" ? `Stays as is: needs ${x.needs}` : SLOT_STATUS[x.status]?.label} /></td>
              </tr>))}
          </tbody></table>
        </Card>))}
    </div>
  );
}

function RunCampaign({ brand, games, ready, onClose, onDone }: { brand: any; games: any[]; ready: Kind[]; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [name, setName] = useState("");
  const [allKinds, setAllKinds] = useState(true);
  const [kinds, setKinds] = useState<string[]>(ready.map((k) => k.key));
  const [allGames, setAllGames] = useState(true);
  const [apps, setApps] = useState<string[]>([]);
  const [priority, setPriority] = useState(50);
  const [start, setStart] = useState(""); const [end, setEnd] = useState("");
  const [cpm, setCpm] = useState(""); const [currency, setCurrency] = useState("USD"); const [budget, setBudget] = useState("");
  const [preview, setPreview] = useState<any>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const names = Object.fromEntries(games.map((g) => [g.application_id, g.name]));
  const kindName = Object.fromEntries(ready.map((k) => [k.key, k.name]));
  const body = () => ({ name: name || `${brand.name} campaign`, asset_kinds: allKinds ? null : kinds, app_ids: allGames ? null : apps, priority,
    start_time: start ? new Date(start).toISOString() : null, end_time: end ? new Date(end).toISOString() : null,
    price_cpm: cpm === "" ? undefined : Number(cpm), currency: cpm === "" && budget === "" ? undefined : currency.trim().toUpperCase() || undefined,
    budget: budget === "" ? undefined : Number(budget) });
  async function look() {
    setErr(null); setBusy(true);
    try { setPreview(await api.post(`/brands/${brand.id}/campaigns/preview`, body())); } catch (e) { setErr(e); }
    setBusy(false);
  }
  async function apply() {
    setErr(null); setBusy(true);
    try {
      const r = await api.post<any>(`/brands/${brand.id}/campaigns`, body());
      toast(`${brand.name} is now in ${r.results.length} slots`); onDone();
    } catch (e) { setErr(e); setBusy(false); }
  }
  const count = preview ? preview.summary.will_fill + preview.summary.will_replace : 0;
  const reset = () => setPreview(null);
  return (
    <Modal wide title={`Run ${brand.name} across games`} onClose={onClose}
      footer={<><Button onClick={onClose}>Cancel</Button>
        <Button onClick={look} disabled={(!allKinds && !kinds.length) || busy}>{preview ? "Refresh preview" : "Preview"}</Button>
        <Button variant="primary" onClick={apply} disabled={!preview || !count || busy}>{count ? `Apply to ${count} slots in ${preview.summary.games} games` : "Apply"}</Button></>}>
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} placeholder={`${brand.name} summer`} /></Field>
          <Field label="Priority" hint="Higher wins if two campaigns want the same slot (1 to 100)"><Input type="number" min={1} max={100} value={priority} onChange={(e) => setPriority(Number(e.target.value))} /></Field>
        </div>
        <Field label="Objects">
          <div className="space-y-2">
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={allKinds} onChange={(e) => { setAllKinds(e.target.checked); reset(); }} />
              Everything it has pictures for (pictures uploaded later join too)</label>
            {!allKinds && <Checks all={ready.map((k) => k.key)} value={kinds} onChange={(v) => { setKinds(v); reset(); }} names={(k) => kindName[k] ?? k} />}
          </div>
        </Field>
        <Field label="Games">
          <div className="space-y-2">
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={allGames} onChange={(e) => { setAllGames(e.target.checked); reset(); }} />
              Every game (games added later join automatically while it runs)</label>
            {!allGames && <Checks all={games.map((g) => g.application_id)} value={apps} onChange={(v) => { setApps(v); reset(); }} names={(id) => names[id] ?? id} />}
          </div>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Starts" hint="Empty: now"><Input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
          <Field label="Ends" hint="Empty: until you undo it"><Input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Price per 1,000 impressions" hint="Optional: the report then shows cost per viewable and per engagement.">
            <div className="flex gap-2"><Input type="number" min={0} step="0.01" value={cpm} onChange={(e) => setCpm(e.target.value)} placeholder="e.g. 4.00" />
              <Input className="w-20" value={currency} maxLength={3} onChange={(e) => setCurrency(e.target.value.toUpperCase())} aria-label="Currency" /></div></Field>
          <Field label="Budget" hint="Optional, in the same currency."><Input type="number" min={0} step="0.01" value={budget} onChange={(e) => setBudget(e.target.value)} /></Field>
        </div>
        <p className="text-sm text-muted">Every slot gets the picture made for it. It replaces any other ad in those slots; Undo puts everything back as it was.</p>
        {err ? <ErrorNote error={err} /> : null}
        {busy && !preview ? <Spinner /> : preview && <Preview data={preview} />}
      </div>
    </Modal>
  );
}

export default function BrandPage() {
  const { id } = useParams<{ id: string }>();
  const { can } = useAuth();
  const toast = useToast();
  const brand = useLoad(() => api.get<any>(`/brands/${id}`), [id]);
  const [only, setOnly] = useState<string[]>([]);
  const list = useLoad(() => api.get<any>(`/brands/${id}/checklist`, only.length ? { app_ids: only.join(",") } : undefined), [id, only.join(",")]);
  const kit = useLoad(() => api.get<any>(`/brands/${id}/kit`), [id]);
  const cat = useLoad(() => api.get<Kind[]>("/asset-kinds"));
  const inds = useLoad(() => api.get<Industry[]>("/industries"));
  const allGames = useLoad(() => api.get<any>(`/brands/${id}/checklist`), [id]);
  const runs = useLoad(() => api.get<any[]>("/brand-campaigns", { brand_id: id }), [id]);
  const [missingOnly, setMissingOnly] = useState(false);
  const [running, setRunning] = useState(false); const [settings, setSettings] = useState(false);
  const games: any[] = allGames.data?.games ?? [];
  const appNames = Object.fromEntries(games.map((g: any) => [g.application_id, g.name]));
  const rows: any[] = (list.data?.rows ?? []).filter((r: any) => !missingOnly || r.status !== "done");
  const ready = useMemo(() => (allGames.data?.rows ?? []).filter((r: any) => r.done > 0).map((r: any) => r.kind as Kind), [allGames.data]);
  const old = (kit.data?.items ?? []).filter((c: any) => !c.asset_kind && c.is_active);
  const reload = () => { list.reload(); allGames.reload(); kit.reload(); brand.reload(); };
  async function undo(r: any) {
    try { await api.post(`/brand-campaigns/${r.id}/undo`); toast("Undone: every slot is back as it was"); runs.reload(); }
    catch (e) { toast((e as Error).message, "err"); }
  }
  if (brand.loading && !brand.data) return <Spinner />;
  if (brand.error) return <ErrorNote error={brand.error} />;
  const b = brand.data;
  const p = list.data?.progress ?? { done: 0, total: 0 };
  return (
    <>
      <div className="mb-2 text-sm text-muted"><Link href="/brands" className="hover:underline">Brands</Link> /</div>
      <PageHeader title={b.name}
        subtitle={<span className="flex flex-wrap items-center gap-2">{b.logo_url && <img src={b.logo_url} alt="" className="checker h-6 w-6 rounded object-contain" />}
          {b.industry_name ?? b.industry}{(b.colours ?? []).map((c: string) => <span key={c} title={c} className="h-3 w-6 rounded" style={{ background: c }} />)}</span>}
        actions={<><Link href={`/brands/${b.id}/report`} className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-3.5 py-2 text-sm font-medium hover:bg-subtle"><BarChart3 size={15} />Brand report</Link>
          {can("editor") && <Button onClick={() => setSettings(true)}>Settings</Button>}
          {can("editor") && <Button variant="primary" disabled={!ready.length} onClick={() => setRunning(true)}>Run across games</Button>}</>} />

      <AlsoCovers brand={b} kinds={cat.data ?? []} industries={inds.data ?? []} editable={can("editor")} onDone={reload} />

      <Card className="mb-4 space-y-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div><div className="text-base font-semibold">What {b.name} needs</div>
            <div className="text-sm text-muted">Each row is one object the games use. Upload one picture per box, made to the size and shape shown.</div></div>
          <div className="text-right"><div className="text-lg font-semibold">{p.done} of {p.total} done</div></div>
        </div>
        <div className="h-2 overflow-hidden rounded-full bg-subtle"><div className="h-full bg-ok transition-all" style={{ width: `${p.total ? (100 * p.done) / p.total : 0}%` }} /></div>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <label className="flex items-center gap-2"><input type="checkbox" checked={missingOnly} onChange={(e) => setMissingOnly(e.target.checked)} />Show only what's missing</label>
          <span className="text-muted">Games:</span>
          <Checks all={games.map((g) => g.application_id)} value={only} onChange={setOnly} names={(x) => appNames[x] ?? x} />
          {only.length > 0 && <button className="text-xs text-muted hover:underline" onClick={() => setOnly([])}>all games</button>}
        </div>
      </Card>

      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorNote error={list.error} /> : !rows.length
        ? <Empty title={missingOnly ? "Nothing missing" : "Nothing to make"}>{missingOnly ? "Every box is done." : "No game uses an object this brand can be yet."}</Empty> : (
          <div className="space-y-3">{rows.map((r) => <Row key={r.kind.key} brand={b} row={r} onDone={reload} />)}</div>)}

      {(list.data?.not_for_this_brand ?? []).length > 0 && (
        <p className="mt-3 text-sm text-muted">Not for a {(b.industry_name ?? b.industry).toLowerCase()} brand: {list.data.not_for_this_brand.map((x: any) => `${x.kind.name} (${x.slots})`).join(", ")}.</p>)}

      {old.length > 0 && (
        <>
          <h2 className="mb-2 mt-8 text-base font-semibold">Older pictures</h2>
          <p className="mb-3 text-sm text-muted">Added before the checklist; they aren't matched to slots any more. Upload them into the right boxes above, then remove them here.</p>
          <div className="flex flex-wrap gap-3">{old.map((c: any) => (
            <Card key={c.id} className="w-36 overflow-hidden">
              <div className="checker h-20 border-b border-line"><img src={c.thumbnail_url} alt="" className="h-full w-full object-contain p-1" /></div>
              <div className="p-2 text-xs"><div>{c.width}×{c.height}</div>
                {can("editor") && <button className="text-bad hover:underline" onClick={async () => { await api.del(`/brands/${b.id}/kit/${c.id}`); kit.reload(); }}>Remove</button>}</div>
            </Card>))}</div>
        </>)}

      <h2 className="mb-3 mt-8 text-base font-semibold">Campaigns</h2>
      {!runs.data?.length ? <p className="text-sm text-muted">Not run yet.</p> : (
        <Card className="overflow-hidden"><table className="w-full text-sm"><tbody>
          {runs.data.map((r) => {
            const reached = Array.from(new Set(r.results.map((x: any) => x.application_id))) as string[];
            return (
              <tr key={r.id} className="border-b border-line last:border-0">
                <td className="px-4 py-3"><div className="font-medium">{r.name}</div>
                  <div className="text-xs text-muted">{new Date(r.created_at).toLocaleString()} by {r.created_by} · {r.asset_kinds ? r.asset_kinds.join(", ") : r.labels?.length ? `older: ${r.labels.join(", ")}` : "every object"}{r.app_ids === null ? " · every game" : ""}</div></td>
                <td className="px-4 py-3 text-muted">{r.results.length} slots in {reached.length} games: {reached.map((a) => appNames[a] ?? "a game").join(", ")}</td>
                <td className="whitespace-nowrap px-2 py-3 text-right">
                  <Link href={`/brands/${b.id}/report/${r.id}`} className="mr-3 text-sm font-medium text-brand hover:underline">Report</Link></td>
                <td className="px-4 py-3 text-right">{r.status === "active"
                  ? (can("editor") ? <Button size="sm" onClick={() => undo(r)}><Undo2 size={14} />Undo everywhere</Button> : <Badge status="active" label="Running" />)
                  : <Badge status="inactive" label={`Undone by ${r.undone_by}`} />}</td>
              </tr>);
          })}
        </tbody></table></Card>)}

      {running && <RunCampaign brand={b} games={games} ready={ready} onClose={() => setRunning(false)} onDone={() => { setRunning(false); runs.reload(); }} />}
      {settings && <Settings brand={b} games={games} kinds={cat.data ?? []} industries={inds.data ?? []}
        onClose={() => setSettings(false)} onDone={() => { setSettings(false); reload(); }} />}
    </>
  );
}
