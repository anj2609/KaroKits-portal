"use client";
import { Plus, Sparkles } from "lucide-react";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { PARTS, ROLE_NAMES, SHAPE_NAMES, kindRule, type Industry, type Kind } from "@/lib/brands";
import { useLoad } from "@/lib/hooks";
import { Badge, Button, Card, Chip, ErrorNote, Field, Input, Modal, PageHeader, Select, Spinner, Textarea, cx, useToast } from "@/components/ui";

const TABS = [["slots", "Game slots"], ["catalogue", "Catalogue"], ["industries", "Industries"]] as const;

function SlotRow({ slot, kinds, onSaved }: { slot: any; kinds: Kind[]; onSaved: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const [kind, setKind] = useState(slot.asset_kind ?? "");
  const [variant, setVariant] = useState(slot.variant ?? "");
  const [part, setPart] = useState(slot.part ?? "");
  const dirty = kind !== (slot.asset_kind ?? "") || variant !== (slot.variant ?? "") || part !== (slot.part ?? "");
  const clean = (s: string) => s.trim().toLowerCase().replace(/[^a-z0-9_]+/g, "_") || null;
  async function save() {
    try { await api.put(`/placements/${slot.placement_id}/asset-kind`, { asset_kind: kind || null, variant: clean(variant), part: clean(part) }); toast("Saved"); onSaved(); }
    catch (e) { toast((e as Error).message, "err"); }
  }
  const s = slot.suggested;
  return (
    <tr className={cx("border-b border-line last:border-0", !slot.is_active && "opacity-50")}>
      <td className="w-16 px-4 py-2">{slot.url && <img src={slot.url} alt="" className="checker h-10 w-10 rounded object-contain" />}</td>
      <td className="truncate px-2 py-2"><div className="truncate font-medium">{slot.name}</div><div className="text-xs text-muted">{slot.placement_key} · {slot.size}</div>
        {slot.background && <Badge status="inactive" label="Background: never an ad" />}
        {slot.redraw && <Badge status="pending" label="Needs a redraw to its type's proportions" />}</td>
      <td className="w-52 px-2 py-2"><Select value={kind} disabled={!can("editor")} onChange={(e) => setKind(e.target.value)} className="w-44">
        <option value="">— not an ad slot —</option>{kinds.map((k) => <option key={k.key} value={k.key}>{k.name}</option>)}</Select>
        {!slot.asset_kind && s?.asset_kind && <div className="mt-1 text-xs text-muted">suggested: {kinds.find((k) => k.key === s.asset_kind)?.name ?? s.asset_kind}</div>}</td>
      <td className="w-40 px-2 py-2"><Input value={variant} disabled={!can("editor")} onChange={(e) => setVariant(e.target.value)} placeholder="version, e.g. red" className="w-32" /></td>
      <td className="w-44 px-2 py-2"><Select value={part} disabled={!can("editor")} onChange={(e) => setPart(e.target.value)} className="w-36">
        <option value="">whole piece</option>{Object.entries(PARTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></td>
      <td className="w-24 px-4 py-2 text-right">{can("editor") && dirty && <Button size="sm" variant="primary" onClick={save}>Save</Button>}</td>
    </tr>
  );
}

function Slots({ kinds }: { kinds: Kind[] }) {
  const { can } = useAuth();
  const toast = useToast();
  const data = useLoad(() => api.get<any>("/asset-review"));
  async function accept() {
    try { const r = await api.post<any>("/asset-kinds/accept-suggestions"); toast(`${r.changed} slots given a type`); data.reload(); }
    catch (e) { toast((e as Error).message, "err"); }
  }
  if (data.loading && !data.data) return <Spinner />;
  if (data.error) return <ErrorNote error={data.error} />;
  const untyped = data.data.games.flatMap((g: any) => g.slots).filter((s: any) => s.is_active && !s.asset_kind && s.suggested?.asset_kind).length;
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">Every ad slot is one object from the catalogue. A brand's picture of that object goes into it exactly; a version (red, teal…) picks
        which of the brand's pictures; a part (a lantern half) reuses the whole piece's picture, cut to its outline.</p>
      {can("editor") && untyped > 0 && <Button onClick={accept}><Sparkles size={16} />Accept {untyped} suggestions</Button>}
      {data.data.games.map((g: any) => (
        <Card key={g.application_id} className="overflow-hidden">
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5"><div className="font-semibold">{g.name}</div>{g.themes.map((t: string) => <Chip key={t}>{t}</Chip>)}</div>
          <table className="w-full table-fixed text-sm"><tbody>{g.slots.map((s: any) => <SlotRow key={s.placement_id + (s.asset_kind ?? "") + (s.variant ?? "") + (s.part ?? "")} slot={s} kinds={kinds} onSaved={data.reload} />)}</tbody></table>
        </Card>))}
    </div>
  );
}

function KindForm({ kind, onClose, onDone }: { kind: Partial<Kind> | null; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [k, setK] = useState<any>({ key: "", name: "", width: 256, height: 256, shape: "outline", role: "prop", universal: false, category: "", max_variants: 1, hint: "", is_active: true, ...kind });
  const [err, setErr] = useState<unknown>(null);
  const set = (f: string) => (e: any) => setK({ ...k, [f]: e.target.type === "checkbox" ? e.target.checked : e.target.type === "number" ? Number(e.target.value) : e.target.value });
  async function save() {
    try { await api.put(`/asset-kinds/${k.key}`, { ...k, category: k.category || null, hint: k.hint || null }); toast("Saved: it shows in every suitable brand's checklist"); onDone(); }
    catch (e) { setErr(e); }
  }
  return (
    <Modal wide title={kind?.key ? `Edit ${kind.name}` : "Add an asset type"} onClose={onClose}
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!k.key || !k.name} onClick={save}>Save</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Key" hint="lower_case, never changes"><Input value={k.key} disabled={!!kind?.key} onChange={set("key")} placeholder="skateboard" /></Field>
        <Field label="Name"><Input value={k.name} onChange={set("name")} placeholder="Skateboard" /></Field>
        <Field label="Width"><Input type="number" value={k.width} onChange={set("width")} /></Field>
        <Field label="Height"><Input type="number" value={k.height} onChange={set("height")} /></Field>
        <Field label="Shape"><Select value={k.shape} onChange={set("shape")}>{Object.entries(SHAPE_NAMES).map(([v, n]) => <option key={v} value={v}>{n}</option>)}</Select></Field>
        <Field label="Role in games"><Select value={k.role} onChange={set("role")}>{Object.entries(ROLE_NAMES).map(([v, n]) => <option key={v} value={v}>{n}</option>)}</Select></Field>
        <Field label="Versions a brand can upload"><Input type="number" min={1} max={16} value={k.max_variants} onChange={set("max_variants")} /></Field>
        <Field label="Product category" hint="Google product taxonomy path, if it is a product"><Input value={k.category ?? ""} onChange={set("category")} placeholder="Sporting Goods > …" /></Field>
        <div className="sm:col-span-2"><Field label="What to draw (shown in every checklist)"><Textarea rows={2} value={k.hint ?? ""} onChange={set("hint")} /></Field></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={k.universal} onChange={set("universal")} />Every brand can supply it (a surface or brandable piece)</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={k.is_active} onChange={set("is_active")} />In use</label>
        {err ? <div className="sm:col-span-2"><ErrorNote error={err} /></div> : null}
      </div>
    </Modal>
  );
}

function Catalogue({ kinds, reload }: { kinds: Kind[]; reload: () => void }) {
  const { can } = useAuth();
  const [editing, setEditing] = useState<Partial<Kind> | null | undefined>(undefined);
  const groups = useMemo(() => [["Every brand", kinds.filter((k) => k.universal)], ["Products (by industry)", kinds.filter((k) => !k.universal)]] as const, [kinds]);
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">The objects games can have as ad slots, each with its exact size and shape. Adding one here puts it in every suitable brand's checklist as soon as a game uses it.</p>
      {can("admin") && <Button onClick={() => setEditing(null)}><Plus size={16} />Add an asset type</Button>}
      {groups.map(([title, list]) => (
        <Card key={title} className="overflow-hidden">
          <div className="border-b border-line px-4 py-2.5 font-semibold">{title}</div>
          <table className="w-full text-sm"><tbody>{list.map((k) => (
            <tr key={k.key} className={cx("border-b border-line last:border-0", !k.is_active && "opacity-50")}>
              <td className="px-4 py-2"><div className="font-medium">{k.name}</div><div className="text-xs text-muted">{k.key}</div></td>
              <td className="px-2 py-2">{kindRule(k)}</td>
              <td className="px-2 py-2"><Chip>{ROLE_NAMES[k.role] ?? k.role}</Chip>{k.max_variants > 1 && <span className="ml-1 text-xs text-muted">up to {k.max_variants} versions</span>}</td>
              <td className="px-2 py-2 text-xs text-muted">{k.category}</td>
              <td className="px-2 py-2 text-xs">{k.slots ? `${k.slots} slot${k.slots === 1 ? "" : "s"}` : <span className="text-muted">no game yet</span>}</td>
              <td className="px-4 py-2 text-right">{can("admin") && <Button size="sm" onClick={() => setEditing(k)}>Edit</Button>}</td>
            </tr>))}</tbody></table>
        </Card>))}
      {editing !== undefined && <KindForm kind={editing} onClose={() => setEditing(undefined)} onDone={() => { setEditing(undefined); reload(); }} />}
    </div>
  );
}

function IndustryForm({ ind, kinds, onClose, onDone }: { ind: Partial<Industry>; kinds: Kind[]; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [key, setKey] = useState(ind.industry ?? "");
  const [name, setName] = useState(ind.name ?? "");
  const [sel, setSel] = useState<string[]>(ind.asset_kinds ?? []);
  const [themes, setThemes] = useState((ind.themes ?? []).join(", "));
  const [sensitive, setSensitive] = useState(!!ind.sensitive);
  const [err, setErr] = useState<unknown>(null);
  async function save() {
    try {
      await api.put(`/industries/${key.trim().toLowerCase().replace(/[^a-z0-9_]+/g, "_")}`,
        { name, asset_kinds: sel, themes: themes.split(",").map((t) => t.trim()).filter(Boolean), sensitive });
      toast("Saved"); onDone();
    } catch (e) { setErr(e); }
  }
  return (
    <Modal wide title={ind.industry ? `Edit ${ind.name}` : "Add an industry"} onClose={onClose}
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!key || !name} onClick={save}>Save</Button></>}>
      <div className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Key"><Input value={key} disabled={!!ind.industry} onChange={(e) => setKey(e.target.value)} placeholder="luxury_fashion" /></Field>
          <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} /></Field>
        </div>
        <Field label="Products it can become" hint="Surfaces and brandable pieces come for every brand on top of these.">
          <div className="flex flex-wrap gap-2">{kinds.filter((k) => !k.universal).map((k) => {
            const on = sel.includes(k.key);
            return <button key={k.key} type="button" onClick={() => setSel(on ? sel.filter((x) => x !== k.key) : [...sel, k.key])}
              className={cx("rounded-full border px-3 py-1 text-xs font-medium", on ? "border-brand bg-brand-soft text-brand" : "border-line text-muted hover:bg-subtle")}>{k.name}</button>;
          })}</div>
        </Field>
        <Field label="Game themes it suits best" hint="comma separated, e.g. sports, street"><Input value={themes} onChange={(e) => setThemes(e.target.value)} /></Field>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={sensitive} onChange={(e) => setSensitive(e.target.checked)} />Restricted: place nothing for these brands</label>
        {err ? <ErrorNote error={err} /> : null}
      </div>
    </Modal>
  );
}

function Industries({ kinds }: { kinds: Kind[] }) {
  const { can } = useAuth();
  const data = useLoad(() => api.get<Industry[]>("/industries"));
  const [editing, setEditing] = useState<Partial<Industry> | null>(null);
  const name = Object.fromEntries(kinds.map((k) => [k.key, k.name]));
  if (data.loading && !data.data) return <Spinner />;
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">Industries follow the ad industry's standard list (IAB Ad Product Taxonomy). Each lists the products its brands can become in games.</p>
      {can("admin") && <Button onClick={() => setEditing({})}><Plus size={16} />Add an industry</Button>}
      <Card className="overflow-hidden"><table className="w-full text-sm"><tbody>{(data.data ?? []).map((i) => (
        <tr key={i.industry} className="border-b border-line last:border-0">
          <td className="px-4 py-2"><div className="font-medium">{i.name}</div><div className="text-xs text-muted">{i.industry}</div></td>
          <td className="px-2 py-2">{i.sensitive ? <Badge status="pending" label="Restricted: nothing placed" /> : i.asset_kinds.length ? i.asset_kinds.map((k) => name[k] ?? k).join(", ") : <span className="text-muted">surfaces and brandable pieces only</span>}</td>
          <td className="px-2 py-2 text-xs text-muted">{i.themes.join(", ")}</td>
          <td className="px-4 py-2 text-right">{can("admin") && <Button size="sm" onClick={() => setEditing(i)}>Edit</Button>}</td>
        </tr>))}</tbody></table></Card>
      {editing && <IndustryForm ind={editing} kinds={kinds} onClose={() => setEditing(null)} onDone={() => { setEditing(null); data.reload(); }} />}
    </div>
  );
}

export default function AssetTypes() {
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("slots");
  const cat = useLoad(() => api.get<Kind[]>("/asset-kinds"));
  const active = (cat.data ?? []).filter((k) => k.is_active);
  return (
    <>
      <PageHeader title="Asset types" subtitle="What each ad slot in every game is, the catalogue of objects, and which industries supply which products." />
      <div className="mb-4 flex gap-1 border-b border-line">{TABS.map(([k, label]) => (
        <button key={k} onClick={() => setTab(k)} className={cx("-mb-px border-b-2 px-4 py-2 text-sm font-medium", tab === k ? "border-brand text-brand" : "border-transparent text-muted hover:text-ink")}>{label}</button>))}</div>
      {cat.loading && !cat.data ? <Spinner /> : cat.error ? <ErrorNote error={cat.error} /> :
        tab === "slots" ? <Slots kinds={active} /> : tab === "catalogue" ? <Catalogue kinds={cat.data ?? []} reload={cat.reload} /> : <Industries kinds={active} />}
    </>
  );
}
