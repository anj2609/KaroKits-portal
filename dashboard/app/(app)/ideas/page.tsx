"use client";
// The Idea Lab (docs/ideas-spec.md): a research run walks through five rooms (collect, mechanics, ideas, checks, top 5);
// its top 5 ideas come out as cards below the floor. Everything else (other ideas, failed ones with reasons, picked,
// your own, the run's sources and log) is one click away, folded.
import { ChevronDown, ChevronRight, PenLine, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/format";
import { useLoad } from "@/lib/hooks";
import { Badge, Button, Card, Chip, ErrorNote, Input, Modal, cx, useToast } from "@/components/ui";
import { IdeaCard, STATUS_BADGE } from "@/components/ideas/IdeaCard";
import { OwnIdeaModal } from "@/components/ideas/OwnIdeaModal";
import { RunPanel, runBadge } from "@/components/ideas/RunPanel";
import { Picker } from "@/components/Picker";
import { LAYOUTS, floorSvg, type Room } from "@/components/studio/floor";
import { MIN_SHOWN, checkLabel, failedChecks, fields, fmtScore, isRunning, isShown, rows, type Idea, type Run } from "@/lib/ideas";

const STEP_OF = ["collecting", "mechanics", "ideas", "scoring"];
/** The room a status belongs to: improving the top ideas happens in the Checks room, between two scorings. */
const roomOf = (s?: string | null) => (s === "improving" ? 3 : STEP_OF.indexOf(s ?? ""));
const n = (v: unknown) => (typeof v === "number" ? v.toLocaleString("en-US") : null);

/** The five rooms of a run, from its status, step and counts (no run: all waiting). */
function labRooms(run: Run | null): Room[] {
  const c = run?.counts ?? {};
  const ideas = run?.ideas ?? [];
  const nIdeas = (c.ideas as number) ?? (ideas.length || null);
  const nPassed = (c.ideas_passed as number) ?? (ideas.length ? ideas.filter((i) => i.passed).length : null);
  const nTop = (c.top as number) ?? ideas.filter((i) => i.rank != null).length;
  const okSources = (run?.sources ?? []).filter((s) => s.ok).length;
  const st = run?.status;
  const at = !run || st === "queued" ? -1 : st === "done" ? 5 : st === "failed" ? Math.max(0, roomOf(run.step)) : roomOf(st);
  const state = (i: number): Room["state"] => (i < at ? "done" : i === at ? (st === "failed" ? "failed" : "working") : "waiting");
  const def: [string, string, string, string][] = [
    ["collect", "Collect", "collecting signals", n(c.signals) ? `${n(c.signals)} signals · ${okSources} sources` : "signals collected"],
    ["mechanics", "Mechanics", "reading the signals", n(c.mechanics) ? `${n(c.mechanics)} mechanics found` : "mechanics found"],
    ["ideas", "Ideas", "writing ideas", nIdeas ? `${n(nIdeas)} ideas written` : "ideas written"],
    ["checks", "Checks", st === "improving" ? "improving the top ideas" : "checking and scoring", nIdeas != null && nPassed != null ? `${n(nPassed)} of ${n(nIdeas)} passed` : "checked"],
  ];
  const rooms: Room[] = def.map(([key, name, working, done], i) => {
    const s = state(i);
    return { key, name, step: i + 1, agent: null, state: s, runs: 0,
      line: s === "done" ? done : s === "working" ? working : s === "failed" ? "stopped: see run details" : "waiting" };
  });
  rooms.push({ key: "top5", name: "Top 5", step: 5, agent: null, state: st === "done" ? "done" : "waiting", runs: 0,
    line: st === "done" ? (nTop ? `top ${nTop} picked` : "no idea passed") : "waiting" });
  return rooms;
}

function IdeaRow({ idea, onOpen, showFails }: { idea: Idea; onOpen: (i: Idea) => void; showFails?: boolean }) {
  const f = fields(idea);
  const badge = STATUS_BADGE[idea.status];
  const fails = failedChecks(idea);
  return (
    <li className="border-b border-line last:border-0">
      <button type="button" onClick={() => onOpen(idea)} className="flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-subtle">
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2"><span className="font-medium">{f.title}</span>
            {f.core_verb && <Chip>{f.core_verb}</Chip>}{badge && idea.status !== "candidate" && <Badge status={badge.status} label={badge.label} />}</span>
          {f.pitch && <span className="mt-0.5 block truncate text-sm text-muted">{f.pitch}</span>}
          {showFails && fails.length > 0 && (
            <span className="mt-1.5 block space-y-0.5">
              {fails.map(([k, c]) => <span key={k} className="block text-xs"><span className="font-medium text-bad">{checkLabel(k)}:</span> <span className="text-muted">{c.reason || "failed"}</span></span>)}
            </span>)}
        </span>
        {idea.score != null && <span className="text-right"><span className="block font-semibold tabular-nums">{fmtScore(idea.score)}</span><span className="text-xs text-muted">/ 100</span></span>}
      </button>
    </li>
  );
}

/** One folded line ("▸ 9 more that passed") that opens its list in place. */
function Fold({ label, children, open, onToggle }: { label: string; children: React.ReactNode; open: boolean; onToggle: () => void }) {
  return (
    <div>
      <button type="button" onClick={onToggle} className="inline-flex items-center gap-1 py-1 text-sm text-muted hover:text-ink">
        {open ? <ChevronDown size={15} /> : <ChevronRight size={15} />}{label}</button>
      {open && <div className="mb-3 mt-1">{children}</div>}
    </div>
  );
}

const List = ({ ideas, onOpen, showFails, empty }: { ideas: Idea[]; onOpen: (i: Idea) => void; showFails?: boolean; empty: string }) =>
  ideas.length ? <Card className="overflow-hidden"><ul>{ideas.map((i) => <IdeaRow key={i.id} idea={i} onOpen={onOpen} showFails={showFails} />)}</ul></Card>
    : <div className="rounded-xl border border-dashed border-line px-6 py-5 text-center text-sm text-muted">{empty}</div>;

function TopCard({ idea, onOpen }: { idea: Idea; onOpen: (i: Idea) => void }) {
  const f = fields(idea);
  const first = idea.rank === 1;
  return (
    <button type="button" onClick={() => onOpen(idea)}
      className={cx("flex flex-col rounded-xl border bg-surface p-4 text-left transition hover:border-brand/70", first ? "border-brand" : "border-line")}>
      <span className="flex items-center justify-between">
        <span className={cx("grid h-6 w-6 place-items-center rounded-full text-[13px] font-extrabold", first ? "bg-[#e2b84e] text-[#14161b]" : "bg-[#3a3e46]")}>{idea.rank}</span>
        {idea.score != null && <span className="text-[22px] font-extrabold tabular-nums">{fmtScore(idea.score)}<span className="text-[11px] font-medium text-muted"> / 100</span></span>}
      </span>
      <span className="mt-2.5 text-base font-bold">{f.title}</span>
      {f.pitch && <span className="mt-1 line-clamp-3 text-[12.5px] leading-snug text-muted">{f.pitch}</span>}
      <span className="mt-auto flex flex-wrap gap-1.5 pt-3">
        {f.core_verb && <span className="rounded-md bg-brand-soft px-1.5 py-0.5 text-[11px] text-brand">{f.core_verb}</span>}
        {(f.ad_objects ?? []).slice(0, 4).map((o, i) => <span key={i} className="rounded-md bg-subtle px-1.5 py-0.5 text-[11px] text-muted">{o.asset_kind}</span>)}
        {idea.status === "picked" && <span className="rounded-md bg-ok-soft px-1.5 py-0.5 text-[11px] text-ok">picked</span>}
      </span>
    </button>
  );
}

export default function IdeasPage() {
  const { can } = useAuth();
  const toast = useToast();
  const admin = can("admin");
  const runs = useLoad(() => api.get<any>("/research/runs"));
  const runList = rows<Run>(runs.data);
  const [picked, setPicked] = useState<string | undefined>();
  const selectedId = picked ?? runList[0]?.id;
  const run = useLoad(() => (selectedId ? api.get<Run>(`/research/runs/${selectedId}`) : Promise.resolve(null)), [selectedId]);
  const pickedIdeas = useLoad(() => api.get<any>("/ideas", { status: "picked" }));
  const ownIdeas = useLoad(() => api.get<any>("/ideas", { status: "own" }));
  const [focus, setFocus] = useState("");
  const [starting, setStarting] = useState(false);
  const [writing, setWriting] = useState(false);
  const [open, setOpen] = useState<Idea | null>(null);
  const [fold, setFold] = useState<string | null>(null);
  const toggle = (k: string) => setFold(fold === k ? null : k);

  const current = run.data && run.data.id === selectedId ? run.data : null;
  const anyRunning = runList.some(isRunning) || isRunning(current);

  // While a run is going, refresh it (and the list, for its status) every 3 s.
  useEffect(() => {
    if (!anyRunning) return;
    const t = setInterval(() => { run.reload(); runs.reload(); }, 3000);
    return () => clearInterval(t);
  }, [anyRunning, run.reload, runs.reload]); // eslint-disable-line react-hooks/exhaustive-deps

  const [wasRunning, setWasRunning] = useState(false);
  useEffect(() => {
    const now = isRunning(current);
    if (wasRunning && !now) { pickedIdeas.reload(); runs.reload(); }
    setWasRunning(now);
  }, [current?.status]); // eslint-disable-line react-hooks/exhaustive-deps

  // the open card follows reloads (after Pick, Reject or Build this)
  const changed = async () => {
    await Promise.all([run.reload(), pickedIdeas.reload(), ownIdeas.reload()]);
  };
  useEffect(() => {
    if (!open) return;
    const all = [...(current?.ideas ?? []), ...rows<Idea>(pickedIdeas.data), ...rows<Idea>(ownIdeas.data)];
    const fresh = all.find((i) => i.id === open.id);
    if (fresh && fresh !== open) setOpen(fresh);
  }, [current, pickedIdeas.data, ownIdeas.data]); // eslint-disable-line react-hooks/exhaustive-deps

  async function start() {
    setStarting(true);
    try {
      const r = await api.post<Run>("/research/runs", focus.trim() ? { focus: focus.trim() } : {});
      toast("Research started: it takes a few minutes");
      setFocus(""); setPicked(r?.id); runs.reload();
    } catch (e) { toast((e as Error).message, "err"); runs.reload(); }
    finally { setStarting(false); }
  }

  const ideas = current?.ideas ?? [];
  const groups = useMemo(() => {
    const top = ideas.filter((i) => i.rank != null && isShown(i)).sort((a, b) => (a.rank ?? 0) - (b.rank ?? 0));
    const passing = ideas.filter((i) => i.rank == null && i.passed !== false && isShown(i)).sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
    const failing = ideas.filter((i) => i.rank == null && i.passed === false && isShown(i));
    return { top, passing, failing, hidden: ideas.filter((i) => !isShown(i)).length };
  }, [ideas]);
  const pickedList = rows<Idea>(pickedIdeas.data).filter(isShown);
  const ownList = rows<Idea>(ownIdeas.data).filter(isShown);
  const svg = useMemo(() => floorSvg(labRooms(current), "THE IDEA LAB", "lab"), [current]);
  const L = LAYOUTS.lab;

  return (
    <div className="pb-8">
      <div className="flex min-h-[68px] flex-wrap items-center gap-3 px-4 py-4 sm:px-7">
        {runList.length > 0 && (
          <Picker label="Research run" value={selectedId} onChange={setPicked}
            options={runList.map((r) => ({ value: r.id, label: `Run of ${fmtDate(r.started_at)}${r.focus ? ` · ${r.focus}` : ""}`,
              hint: r.status === "done" ? "done" : r.status === "failed" ? "failed" : "running" }))} />)}
        {current && runBadge(current)}
        {admin && <div className="ml-auto flex items-center gap-2">
          <Input value={focus} onChange={(e) => setFocus(e.target.value)} disabled={anyRunning || starting} className="h-9 !w-60 py-0"
            placeholder="Focus (optional)" onKeyDown={(e) => e.key === "Enter" && !anyRunning && !starting && start()} />
          <Button className="h-9 shrink-0 py-0" onClick={() => setWriting(true)}><PenLine size={15} />Your own idea</Button>
          <Button variant="primary" className="h-9 shrink-0 py-0" disabled={anyRunning || starting} onClick={start} title={anyRunning ? "A run is going; one at a time" : undefined}>
            <Search size={15} />{anyRunning ? "Research running…" : starting ? "Starting…" : "Find ideas"}</Button>
        </div>}
      </div>

      {runs.error ? <div className="px-4 pt-4 sm:px-7"><ErrorNote error={runs.error} /></div> : null}
      {run.error ? <div className="px-4 pt-4 sm:px-7"><ErrorNote error={run.error} /></div> : null}

      <svg role="img" aria-label="The Idea Lab: a research run's five steps" viewBox={`${L.x} 0 ${L.w} ${L.h}`}
        className="mx-auto block h-auto max-h-[56vh] w-full max-w-[1500px] px-2" style={{ fontFamily: "Inter, 'Segoe UI', Arial, sans-serif" }}
        dangerouslySetInnerHTML={{ __html: svg }} />

      <div className="px-4 sm:px-7">
        {current?.status === "failed" && <div className="mb-3 rounded-lg bg-bad-soft px-4 py-2.5 text-sm text-bad">{current.error || "The run failed without an error message."}</div>}
        {groups.top.length > 0 ? (
          <div className="grid gap-3.5 sm:grid-cols-2 lg:grid-cols-5">{groups.top.map((i) => <TopCard key={i.id} idea={i} onOpen={setOpen} />)}</div>
        ) : (
          <div className="rounded-xl border border-dashed border-line px-6 py-6 text-center text-sm text-muted">
            {!runList.length ? (admin ? "No research yet. Press Find ideas to read today's market and get the 5 best ideas for the studio." : "No research yet.")
              : isRunning(current) ? "The top 5 come out here once the run is scored."
                : current?.status === "failed" ? "This run stopped before it had ideas."
                  : ideas.length ? `No idea in this run reached ${MIN_SHOWN}. ${groups.hidden} under ${MIN_SHOWN} are hidden.` : "This run has no ideas."}
          </div>)}

        <div className="mt-3 flex flex-col">
          {current && groups.hidden > 0 && groups.top.length > 0 && <p className="mb-2 text-xs text-muted">
            Only ideas scoring {MIN_SHOWN} or more are shown; {groups.hidden} under {MIN_SHOWN} are hidden.</p>}
          {current && <>
            <Fold label={`${groups.passing.length} more that passed`} open={fold === "passing"} onToggle={() => toggle("passing")}>
              <List ideas={groups.passing} onOpen={setOpen} empty="No other idea passed." /></Fold>
            <Fold label={`${groups.failing.length} that failed, with reasons${groups.failing.length ? ` (${summary(groups.failing)})` : ""}`} open={fold === "failing"} onToggle={() => toggle("failing")}>
              <List ideas={groups.failing} onOpen={setOpen} showFails empty="Every idea passed." /></Fold>
          </>}
          <Fold label={`Picked (${pickedList.length})`} open={fold === "picked"} onToggle={() => toggle("picked")}>
            <List ideas={pickedList} onOpen={setOpen} empty="Nothing picked yet." /></Fold>
          <Fold label={`Your own ideas (${ownList.length})`} open={fold === "own"} onToggle={() => toggle("own")}>
            <List ideas={ownList} onOpen={setOpen} showFails empty="None yet." /></Fold>
          {current && <Fold label="Run details: sources and log" open={fold === "run"} onToggle={() => toggle("run")}>
            <RunPanel run={current} onChanged={() => { run.reload(); runs.reload(); }} /></Fold>}
        </div>
      </div>

      {open && <Modal title={fields(open).title} onClose={() => setOpen(null)} full>
        <IdeaCard idea={open} onChanged={changed} compact /></Modal>}
      {writing && <OwnIdeaModal onClose={() => setWriting(false)} onSaved={() => { ownIdeas.reload(); pickedIdeas.reload(); }} />}
    </div>
  );
}

/** "evidence 12, original 3": how many ideas failed each check. */
function summary(list: Idea[]) {
  const c: Record<string, number> = {};
  list.forEach((i) => failedChecks(i).forEach(([k]) => { c[k] = (c[k] ?? 0) + 1; }));
  return Object.entries(c).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, v]) => `${checkLabel(k).toLowerCase()} ${v}`).join(", ") || "no reasons given";
}
