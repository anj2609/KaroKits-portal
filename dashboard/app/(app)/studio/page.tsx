"use client";
// The Studio (docs/studio-spec.md): the factory floor of one game build. Only the rooms and their agents; a build is
// started with "Build this" on an idea, and improving a game afterwards happens in a Claude chat, not here.
import { Play, Square } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, ErrorNote, Spinner, useToast } from "@/components/ui";
import { Picker } from "@/components/Picker";
import { VIEW, floorSvg, type Lead, type Room } from "@/components/studio/floor";

type Build = {
  id: string; game_id: string; title: string; status: "queued" | "building" | "done" | "failed" | "stopped"; running: boolean;
  started_at: string; finished_at?: string | null; error?: string | null; rooms?: Room[]; lead?: Lead;
};
const BADGE: Record<Build["status"], { status: string; label: string }> = {
  queued: { status: "pending", label: "Starting" }, building: { status: "scheduled", label: "Building" },
  done: { status: "approved", label: "Shipped" }, failed: { status: "failed", label: "Failed" }, stopped: { status: "paused", label: "Stopped" },
};

function Floor() {
  const params = useSearchParams();
  const router = useRouter();
  const { can } = useAuth();
  const toast = useToast();
  const [list, setList] = useState<Build[] | null>(null);
  const [build, setBuild] = useState<Build | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [poll, setPoll] = useState(0); // bumped to reload at once after Resume or Stop
  const chosen = params.get("build") ?? list?.[0]?.id ?? null;

  useEffect(() => { api.get<Build[]>("/studio/builds").then(setList).catch(setError); }, []);
  useEffect(() => {
    if (!chosen) return;
    let alive = true, timer: ReturnType<typeof setTimeout> | undefined;
    // Every 3 s while it runs, and every 15 s otherwise: a build resumed or stopped elsewhere (another tab, another
    // person, Claude) shows here without a reload.
    const load = () => api.get<Build>(`/studio/builds/${chosen}`)
      .then((b) => {
        if (!alive) return;
        setBuild(b); setError(null);
        setList((l) => l?.map((x) => (x.id === b.id ? { ...x, status: b.status } : x)) ?? l);
        timer = setTimeout(load, b.running ? 3000 : 15000);
      })
      .catch((e) => { if (alive) { setError(e); timer = setTimeout(load, 15000); } });
    load();
    return () => { alive = false; clearTimeout(timer); };
  }, [chosen, poll]);

  const svg = useMemo(() => (build?.rooms ? floorSvg(build.rooms, "THE GAME STUDIO", "studio", build.lead) : ""), [build]);

  async function stop() {
    if (!build || !confirm(`Stop building ${build.title}? The agents stop where they are.`)) return;
    setBusy(true);
    try { setBuild(await api.post<Build>(`/studio/builds/${build.id}/stop`)); toast("Stopped"); } catch (e) { toast((e as Error).message, "err"); }
    finally { setBusy(false); setPoll((n) => n + 1); }
  }

  async function resume() {
    if (!build) return;
    setBusy(true);
    try { setBuild(await api.post<Build>(`/studio/builds/${build.id}/resume`)); toast("Resumed: the agents carry on"); }
    catch (e) { toast((e as Error).message, "err"); }
    finally { setBusy(false); setPoll((n) => n + 1); } // after an error too: it may already be running again
  }

  if (error && !build) return <div className="p-6"><ErrorNote error={error} /></div>;
  if (!list) return <div className="py-24 text-center text-sm text-[#a3a8b1]">Loading…</div>;
  if (!list.length) return <div className="grid min-h-screen place-items-center text-center text-sm text-[#a3a8b1]"><div><div className="text-base font-medium text-[#ece5d8]">No builds yet</div>
    Open <Link href="/ideas" className="text-[#d9c7a6] hover:underline">Ideas</Link> and press Build this on an idea.</div></div>;
  const badge = build ? BADGE[build.status] : null;
  return (
    <div className="flex h-screen w-full min-w-0 flex-col overflow-hidden">
      <div className="flex min-h-[68px] flex-wrap items-center gap-3 px-4 py-4 sm:px-7">
        <Picker label="Build" value={chosen ?? undefined} onChange={(v) => router.replace(`/studio?build=${v}`)}
          options={list.map((b) => ({ value: b.id, label: b.title, hint: BADGE[b.status].label.toLowerCase() }))} />
        {badge && <Badge status={badge.status} label={badge.label} />}
        {build?.running && can("admin") && <Button size="sm" variant="danger" className="ml-auto" disabled={busy} onClick={stop}><Square size={14} />Stop</Button>}
        {build && !build.running && (build.status === "failed" || build.status === "stopped") && can("admin") &&
          <Button size="sm" variant="primary" className="ml-auto" disabled={busy} onClick={resume}
            title="Carry on from where it stopped; finished rooms are not redone"><Play size={14} />Resume</Button>}
      </div>
      {build?.status === "failed" && build.error && (
        <div className="mx-4 rounded-lg bg-bad-soft px-4 py-2.5 text-sm text-bad sm:mx-7" title={build.error}>
          <span className="line-clamp-2 break-words">{build.error}</span></div>)}
      <div className="min-h-0 flex-1 px-2 pb-3">
        {svg ? <svg role="img" aria-label={`Factory floor for ${build?.title}`} viewBox={`${VIEW.x} 0 ${VIEW.w} ${VIEW.h}`} className="block h-full w-full"
          style={{ fontFamily: "Inter, 'Segoe UI', Arial, sans-serif" }} dangerouslySetInnerHTML={{ __html: svg }} />
          : <div className="py-24 text-center text-sm text-[#a3a8b1]">Loading…</div>}
      </div>
    </div>
  );
}

export default function StudioPage() {
  return <Suspense fallback={<Spinner />}><Floor /></Suspense>;
}
