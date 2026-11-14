"use client";
// One research run: where it is (step indicator), who started it, its sources and the live feed.
import { Check, Square, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/format";
import { Badge, Button, Card, cx, useToast } from "@/components/ui";
import { STEPS, duration, feedText, isRunning, personName, sourceName, type Run } from "@/lib/ideas";

export const runBadge = (r: Run) =>
  r.status === "done" ? <Badge status="success" label="Done" /> : r.status === "failed" ? <Badge status="failed" label="Failed" />
    : r.status === "queued" ? <Badge status="pending" label="Queued" /> : <Badge status="scheduled" label={`Running: ${r.step ?? r.status}`} />;

function StepIndicator({ run }: { run: Run }) {
  const failed = run.status === "failed";
  const at = run.status === "done" ? STEPS.length - 1 : STEPS.findIndex(([k]) => k === (failed ? run.step : run.step ?? run.status));
  return (
    <ol className="flex flex-wrap items-center gap-2">
      {STEPS.map(([k, label], i) => {
        const state = run.status === "done" || i < at ? "done" : i === at ? (failed ? "failed" : "now") : "later";
        return (
          <li key={k} className="flex items-center gap-2">
            {i > 0 && <span className={cx("h-px w-6", state === "later" ? "bg-line" : "bg-brand/60")} />}
            <span className={cx("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium",
              state === "done" && "bg-ok-soft text-ok", state === "now" && "bg-brand-soft text-brand", state === "failed" && "bg-bad-soft text-bad", state === "later" && "bg-subtle text-muted")}>
              {state === "done" ? <Check size={12} /> : state === "failed" ? <X size={12} /> : state === "now" ? <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-current" /> : null}
              {label}
            </span>
          </li>);
      })}
    </ol>
  );
}

export function RunPanel({ run, onChanged }: { run: Run; onChanged: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const [stopping, setStopping] = useState(false);
  const running = isRunning(run);
  const feedRef = useRef<HTMLDivElement>(null);
  const [, tick] = useState(0);
  useEffect(() => { if (!running) return; const t = setInterval(() => tick((n) => n + 1), 1000); return () => clearInterval(t); }, [running]);
  useEffect(() => { const el = feedRef.current; if (el) el.scrollTop = el.scrollHeight; }, [run.feed?.length]);
  async function stop() {
    setStopping(true);
    try { await api.post(`/research/runs/${run.id}/stop`); toast("Stopping the run"); onChanged(); }
    catch (e) { toast((e as Error).message, "err"); }
    finally { setStopping(false); }
  }
  const who = personName(run.started_by);
  const counts = Object.entries(run.counts ?? {});
  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-center gap-3">
        {runBadge(run)}
        <div className="text-sm text-muted">Started {fmtDate(run.started_at)}{who && <> by <span className="text-ink">{who}</span></>} · {running ? "running for" : "took"} {duration(run.started_at, running ? null : run.finished_at)}</div>
        {running && can("admin") && <Button size="sm" variant="danger" className="ml-auto" disabled={stopping} onClick={stop}><Square size={13} />Stop</Button>}
      </div>
      {run.focus && <div className="mt-2 text-sm">Focus: <span className="text-muted">{run.focus}</span></div>}
      <div className="mt-4"><StepIndicator run={run} /></div>
      {run.status === "failed" && <div className="mt-4 rounded-lg bg-bad-soft px-4 py-3 text-sm text-bad">{run.error || "The run failed without an error message."}</div>}
      {counts.length > 0 && <div className="mt-4 flex flex-wrap gap-x-5 gap-y-1 text-sm">{counts.map(([k, v]) =>
        <span key={k}><span className="font-semibold tabular-nums">{v}</span> <span className="text-muted">{k.replace(/_/g, " ")}</span></span>)}</div>}

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <div>
          <div className="mb-2 text-sm font-medium">Sources</div>
          {run.sources?.length ? (
            <div className="overflow-hidden rounded-lg border border-line">
              <table className="w-full text-sm"><tbody>{run.sources.map((s) => (
                <tr key={s.key} className="border-b border-line last:border-0">
                  <td className="px-3 py-2"><div className="font-medium">{sourceName(s.key)}</div><div className="text-xs text-muted">{s.key}</div></td>
                  <td className="px-3 py-2">{s.ok ? <Badge status="success" label="ok" /> : s.skipped ? <Badge status="draft" label="skipped" /> : <Badge status="failed" label="failed" />}</td>
                  <td className="px-3 py-2 text-right text-xs">{s.ok ? <span className="tabular-nums">{s.items ?? 0} items</span> : <span className={s.skipped ? "text-muted" : "text-bad"}>{s.error || "no error given"}</span>}</td>
                </tr>))}</tbody></table>
            </div>) : <div className="rounded-lg border border-dashed border-line px-4 py-6 text-center text-sm text-muted">{running ? "Sources appear once collecting is finished." : "No sources were recorded for this run."}</div>}
        </div>
        <div>
          <div className="mb-2 flex items-center gap-2 text-sm font-medium">Live feed{running && <span className="text-xs font-normal text-muted">refreshes every 3 s</span>}</div>
          <div ref={feedRef} className="max-h-72 overflow-y-auto rounded-lg bg-subtle px-3 py-2 font-mono text-xs leading-relaxed">
            {run.feed?.length ? run.feed.map((l, i) => {
              const text = feedText(l);
              return <div key={i} className={cx("whitespace-pre-wrap break-words", /error|fail/i.test(text) && "text-bad")}>{text}</div>;
            }) : <div className="py-4 text-center font-sans text-muted">{running ? "Waiting for the first log lines…" : "No log lines."}</div>}
          </div>
        </div>
      </div>
    </Card>
  );
}
