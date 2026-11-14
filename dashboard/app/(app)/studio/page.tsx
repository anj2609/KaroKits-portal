"use client";
// The Studio (docs/studio-spec.md): the factory floor of one game build. Only the rooms and their agents; a build is
// started with "Build this" on an idea, and improving a game afterwards happens in a Claude chat, not here.
import { Square } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, ErrorNote, Spinner, useToast } from "@/components/ui";
import { Picker } from "@/components/Picker";
import { VIEW, floorSvg, type Room } from "@/components/studio/floor";

type Build = {
  id: string; game_id: string; title: string; status: "queued" | "building" | "done" | "failed" | "stopped"; running: boolean;
  started_at: string; finished_at?: string | null; error?: string | null; rooms?: Room[];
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
  const chosen = params.get("build") ?? list?.[0]?.id ?? null;

  useEffect(() => { api.get<Build[]>("/studio/builds").then(setList).catch(setError); }, []);
  useEffect(() => {
    if (!chosen) return;
    let alive = true, timer: ReturnType<typeof setTimeout> | undefined;
    const load = () => api.get<Build>(`/studio/builds/${chosen}`)
      .then((b) => { if (!alive) return; setBuild(b); setError(null); if (b.running) timer = setTimeout(load, 3000); })
      .catch((e) => { if (alive) setError(e); });
    load();
    return () => { alive = false; clearTimeout(timer); };
  }, [chosen]);

  const svg = useMemo(() => (build?.rooms ? floorSvg(build.rooms) : ""), [build]);

  async function stop() {
    if (!build || !confirm(`Stop building ${build.title}? The agents stop where they are.`)) return;
    setBusy(true);
    try { setBuild(await api.post<Build>(`/studio/builds/${build.id}/stop`)); toast("Stopped"); } catch (e) { toast((e as Error).message, "err"); }
    finally { setBusy(false); }
  }

  if (error && !build) return <div className="p-6"><ErrorNote error={error} /></div>;
  if (!list) return <div className="py-24 text-center text-sm text-[#a3a8b1]">Loading…</div>;
  if (!list.length) return <div className="grid min-h-screen place-items-center text-center text-sm text-[#a3a8b1]"><div><div className="text-base font-medium text-[#ece5d8]">No builds yet</div>
    Open <Link href="/ideas" className="text-[#d9c7a6] hover:underline">Ideas</Link> and press Build this on an idea.</div></div>;
  const badge = build ? BADGE[build.status] : null;
  return (
    <div className="flex min-h-screen flex-col">
      <div className="flex min-h-[68px] flex-wrap items-center gap-3 px-4 py-4 sm:px-7">
        <Picker label="Build" value={chosen ?? undefined} onChange={(v) => router.replace(`/studio?build=${v}`)}
          options={list.map((b) => ({ value: b.id, label: b.title, hint: BADGE[b.status].label.toLowerCase() }))} />
        {badge && <Badge status={badge.status} label={badge.label} />}
        {build?.status === "failed" && build.error && <span className="min-w-0 flex-1 truncate text-xs text-bad" title={build.error}>{build.error}</span>}
        {build?.running && can("admin") && <Button size="sm" variant="danger" className="ml-auto" disabled={busy} onClick={stop}><Square size={14} />Stop</Button>}
      </div>
      <div className="flex flex-1 items-center justify-center px-2 pb-4">
        {svg ? <svg role="img" aria-label={`Factory floor for ${build?.title}`} viewBox={`0 0 ${VIEW.w} ${VIEW.h}`} className="block h-auto max-h-[calc(100vh-72px)] w-full"
          style={{ fontFamily: "Inter, 'Segoe UI', Arial, sans-serif" }} dangerouslySetInnerHTML={{ __html: svg }} />
          : <div className="py-24 text-center text-sm text-[#a3a8b1]">Loading…</div>}
      </div>
    </div>
  );
}

export default function StudioPage() {
  return <Suspense fallback={<Spinner />}><Floor /></Suspense>;
}
