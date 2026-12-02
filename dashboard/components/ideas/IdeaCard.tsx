"use client";
// One game idea as a card (docs/ideas-spec.md §6–§8): what it is, why now, similar games, ad objects, checks, score.
import { Check as CheckIcon, ExternalLink, Hammer, ThumbsDown, ThumbsUp, Undo2, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { HoverCard } from "@/components/HoverCard";
import { Badge, Button, Card, Chip, cx, useToast } from "@/components/ui";
import { CHECKS, checkLabel, fields, fmtScore, partInfo, parts, sourceName, type Complaint, type Idea, type Part } from "@/lib/ideas";

const PART_COLORS = ["bg-brand", "bg-info", "bg-ok", "bg-warn", "bg-brand/60", "bg-info/60", "bg-ok/60", "bg-warn/60"];

export const STATUS_BADGE: Record<string, { status: string; label: string }> = {
  picked: { status: "approved", label: "Picked" }, rejected: { status: "rejected", label: "Rejected" },
  top: { status: "scheduled", label: "Top 5" }, candidate: { status: "draft", label: "Candidate" }, own: { status: "pending", label: "Your idea" },
};

export function ScoreBar({ idea }: { idea: Idea }) {
  const list = parts(idea.breakdown);
  if (!list.length) return null;
  const total = list.reduce((s, p) => s + (p.max || 0), 0) || 100;
  const got = list.reduce((s, p) => s + Math.max(0, p.points), 0);
  const lost = Math.max(0, total - got);
  const lostWidth = (lost / total) * 100;
  const label = (p: Part) => p.label ?? partInfo(p.key)?.label ?? p.key.replace(/_/g, " ");
  const losses = list.map((p) => ({ p, miss: Math.max(0, (p.max || 0) - Math.max(0, p.points)) })).filter((x) => x.miss > 0.05)
    .sort((x, y) => y.miss - x.miss);
  const lostText = <>The marks this idea did not get, out of {fmt(total)}.
    {losses.map(({ p, miss }) => <span key={p.key} className="mt-0.5 block">{label(p)}: lost {fmt(miss)} (got {fmt(Math.max(0, p.points))} of {fmt(p.max)})</span>)}</>;
  return (
    <div>
      <div className="flex h-4 overflow-hidden rounded-full bg-subtle">
        {list.map((p, i) => <div key={p.key} className={PART_COLORS[i % PART_COLORS.length]} style={{ width: `${(Math.max(0, p.points) / total) * 100}%` }} />)}
        {lost > 0.05 && <div className="bg-[repeating-linear-gradient(135deg,transparent_0_5px,rgb(var(--line))_5px_7px)]" style={{ width: `${lostWidth}%` }} />}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted">
        {list.map((p, i) => {
          const info = partInfo(p.key);
          return (
            <span key={p.key} className="inline-flex items-center gap-1.5">
              <span className={cx("h-2 w-2 rounded-full", PART_COLORS[i % PART_COLORS.length])} />
              <HoverCard title={label(p)} value={`${fmt(p.points)} / ${fmt(p.max)}`}
                text={<>{info?.text ?? "Part of the score."}{p.note && <span className="mt-1 block text-muted">{p.note}</span>}
                  </>}>
                {label(p)} <span className="tabular-nums">{fmt(p.points)}/{fmt(p.max)}</span>
              </HoverCard>
            </span>
          );
        })}
        {lost > 0.05 && <span className="inline-flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-full border border-line bg-subtle" />
          <HoverCard title="Marks lost" value={`${fmt(lost)} / ${fmt(total)}`} text={lostText}>
            Marks lost <span className="tabular-nums">{fmt(lost)}</span>
          </HoverCard></span>}
      </div>
    </div>
  );
}
const fmt = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

export function Checks({ idea }: { idea: Idea }) {
  const entries = Object.entries(idea.checks ?? {});
  if (!entries.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {entries.map(([k, c]) => (
        <HoverCard key={k} className="no-underline" title={checkLabel(k)} value={c.ok ? "passed" : "failed"}
          text={<>{c.reason || (c.ok ? "Passed." : "Failed.")}{CHECKS[k] && <span className="mt-1 block text-muted">Rule: {CHECKS[k].rule}</span>}</>}>
          <span className={cx("inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium", c.ok ? "bg-ok-soft text-ok" : "bg-bad-soft text-bad")}>
            {c.ok ? <CheckIcon size={12} /> : <X size={12} />}{checkLabel(k)}
          </span>
        </HoverCard>
      ))}
    </div>
  );
}

const quoteOf = (c: Complaint | string) => (typeof c === "string" ? { quote: c } : { quote: c.quote ?? c.text ?? "", url: c.url, title: c.title });
const Row = ({ label, children }: { label: string; children: React.ReactNode }) =>
  children ? <div><div className="text-xs font-medium text-muted">{label}</div><div className="mt-0.5 text-sm">{children}</div></div> : null;
const Link = ({ href, children }: { href?: string | null; children: React.ReactNode }) =>
  href ? <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-brand hover:underline">{children}<ExternalLink size={12} /></a> : <span className="font-medium">{children}</span>;

export function IdeaCard({ idea, onChanged, compact }: { idea: Idea; onChanged: () => void; compact?: boolean }) {
  const { can } = useAuth();
  const toast = useToast();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const f = fields(idea);
  const badge = STATUS_BADGE[idea.status];
  async function decide(status: "picked" | "rejected" | "candidate") {
    setBusy(true);
    try { await api.patch(`/ideas/${idea.id}`, { status }); toast(status === "picked" ? "Picked: it is in the Picked list" : status === "rejected" ? "Rejected" : "Moved back to candidates"); onChanged(); }
    catch (e) { toast((e as Error).message, "err"); }
    finally { setBusy(false); }
  }
  const decided = idea.status === "picked" || idea.status === "rejected";
  const buildable = !!idea.passed || idea.status === "own";
  async function build() {
    if (!confirm(`Build ${f.title} now? The studio's agents make the game and ship it to the hub (about an hour).`)) return;
    setBusy(true);
    try { const b = await api.post<{ id: string }>("/studio/builds", { idea_id: idea.id }); toast("Building: watch it on the Studio floor"); router.push(`/studio?build=${b.id}`); }
    catch (e) { toast((e as Error).message, "err"); }
    finally { setBusy(false); }
  }
  return (
    <Card className={cx("p-5", compact && "shadow-none")}>
      <div className="flex flex-wrap items-start gap-3">
        {idea.rank ? <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-brand text-sm font-semibold text-brand-ink">#{idea.rank}</span> : null}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2"><h3 className="text-lg font-semibold tracking-tight">{f.title}</h3>{badge && <Badge status={badge.status} label={badge.label} />}</div>
          {f.pitch && <p className="mt-1 text-sm text-muted">{f.pitch}</p>}
        </div>
        {idea.score != null && <div className="text-right"><div className="text-3xl font-semibold tabular-nums tracking-tight">{fmtScore(idea.score)}</div><div className="text-xs text-muted">out of 100</div></div>}
      </div>

      <div className="mt-4"><ScoreBar idea={idea} /></div>

      <div className="mt-4 grid gap-x-8 gap-y-5 lg:grid-cols-2"><div className="min-w-0">
      <div className="flex flex-wrap gap-1.5">
        {f.core_verb && <Chip>Mechanic: {f.core_verb}</Chip>}
        {f.twist && <Chip>Twist: {f.twist}</Chip>}
        {f.theme && <Chip>Theme: {f.theme}</Chip>}
        {f.build_effort && <Chip>Build effort: {f.build_effort}</Chip>}
      </div>

      {(f.fantasy || f.purpose || f.usp) && <div className="mt-4 grid gap-3 rounded-lg border border-brand/30 px-3 py-2.5">
        {f.fantasy && <Row label="You are">{f.fantasy}</Row>}
        {f.purpose && <Row label="Working towards">{f.purpose}</Row>}
        {f.usp && <Row label="What's new (USP)">{f.usp}</Row>}
      </div>}
      {(f.fun || f.replay || f.idle) && <div className="mt-4 grid gap-3 rounded-lg bg-brand-soft/60 px-3 py-2.5 sm:grid-cols-2">
        {f.fun && <Row label="The fun">{f.fun}</Row>}
        {f.replay && <Row label="Why play again">{f.replay}</Row>}
        {f.idle && <div className="sm:col-span-2"><Row label="If you do nothing">{f.idle}</Row></div>}
      </div>}
      <div className="mt-4 grid grid-cols-2 gap-3">
        <Row label="Player action">{f.player_action}</Row>
        <Row label="A run ends">{f.run_ends}</Row>
        <Row label="Session">{f.session_seconds ? `${f.session_seconds} s` : null}</Row>
        <Row label="Mode">{f.mode}</Row>
        {f.look && <Row label="Look">{f.look}</Row>}
        {f.themes?.length ? <Row label="Themes">{f.themes.join(", ")}</Row> : null}
      </div>

      {f.revised_from && <p className="mt-4 rounded-lg bg-brand-soft/60 px-3 py-2 text-sm"><span className="font-medium">Revised from {f.revised_from}:</span> {f.revision_note || "improved in the second round"}</p>}
      {f.known_game_note && <p className="mt-4 rounded-lg bg-subtle px-3 py-2 text-sm"><span className="font-medium">Note:</span> {f.known_game_note}</p>}

      {f.ad_objects?.length || f.new_objects?.length ? (
        <div className="mt-5">
          <div className="text-xs font-medium text-muted">Ad objects</div>
          <ul className="mt-1.5 grid gap-2 sm:grid-cols-2">
            {(f.ad_objects ?? []).map((o, i) => (
              <li key={o.asset_kind + i} className="rounded-lg bg-subtle px-3 py-2 text-sm">
                <div className="flex items-center gap-2"><span className="font-medium">{o.name ?? o.asset_kind}</span>
                  {o.universal && <span className="ml-auto text-xs text-muted">any brand</span>}</div>
                {o.role_in_play && <div className="text-xs text-muted">{o.role_in_play}</div>}
                {o.why_brandable && <div className="text-xs text-muted">Brandable: {o.why_brandable}</div>}
              </li>))}
            {(f.new_objects ?? []).map((o, i) => (
              <li key={`new-${o.key ?? i}`} className="rounded-lg border border-dashed border-line px-3 py-2 text-sm">
                <div className="flex items-center gap-2"><span className="font-medium">New object: {o.name ?? o.key}</span>
                  {o.universal && <span className="ml-auto text-xs text-muted">any brand</span>}</div>
                <div className="text-xs text-muted">Joins the catalogue when this game is built{o.size ? ` · ${o.size}` : ""}{o.shape ? ` · ${o.shape}` : ""}</div>
                {o.role_in_play && <div className="text-xs text-muted">{o.role_in_play}</div>}
                {o.why_brandable && <div className="text-xs text-muted">Brandable: {o.why_brandable}</div>}
              </li>))}
          </ul>
        </div>) : null}

      </div><div className="min-w-0">
      {f.why_now?.length ? (
        <div>
          <div className="text-xs font-medium text-muted">Why now</div>
          <ul className="mt-1.5 space-y-2">
            {f.why_now.map((e, i) => (
              <li key={i} className="border-l-2 border-brand/50 pl-3 text-sm">
                {e.quote && <div className="italic">“{e.quote}”</div>}
                <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-muted"><Link href={e.url}>{e.title || e.url || e.signal_id}</Link>{e.source && <span>{sourceName(e.source)}</span>}</div>
              </li>))}
          </ul>
        </div>) : null}

      {f.similar_games?.length ? (
        <div className="mt-5">
          <div className="text-xs font-medium text-muted">Similar games</div>
          <ul className="mt-1.5 space-y-2">
            {f.similar_games.map((g, i) => {
              const qs = (g.complaints ?? g.complaint_quotes ?? []).map(quoteOf).filter((q) => q.quote);
              return (
                <li key={i} className="text-sm">
                  <Link href={g.url}>{g.name || g.title || g.signal_id}</Link>
                  {g.why_similar && <span className="text-muted"> · {g.why_similar}</span>}
                  {g.what_players_complain_about && <span className="text-muted"> · players complain: {g.what_players_complain_about}</span>}
                  {qs.map((q, j) => <div key={j} className="mt-1 border-l-2 border-line pl-3 text-xs italic text-muted">
                    “{q.quote}”{q.url && <> <a href={q.url} target="_blank" rel="noreferrer" className="not-italic text-brand hover:underline">review</a></>}</div>)}
                </li>);
            })}
          </ul>
        </div>) : null}

      <div className="mt-5"><Checks idea={idea} /></div>
      {idea.note && <p className="mt-3 text-xs text-muted">Note: {idea.note}</p>}
      </div></div>

      {can("admin") && (
        <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          {idea.status !== "picked" && <Button size="sm" variant="primary" disabled={busy} onClick={() => decide("picked")}><ThumbsUp size={14} />Pick</Button>}
          {idea.status !== "rejected" && <Button size="sm" variant="danger" disabled={busy} onClick={() => decide("rejected")}><ThumbsDown size={14} />Reject</Button>}
          {decided && <Button size="sm" disabled={busy} onClick={() => decide("candidate")}><Undo2 size={14} />Undo</Button>}
          <span className="ml-auto inline-flex items-center gap-2">{!buildable && <span className="text-xs text-muted">Only an idea that passed every check can be built</span>}
            <Button size="sm" disabled={busy || !buildable} onClick={build}><Hammer size={14} />Build this</Button></span>
        </div>)}
    </Card>
  );
}
