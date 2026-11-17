"use client";
import { Gamepad2, Undo2, Upload } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ago, kb } from "@/lib/format";
import { useLoad } from "@/lib/hooks";
import type { Application } from "@/lib/types";
import { Button, Card, useToast } from "./ui";

type HubStatus = {
  packaged: { version: string; title: string } | null;
  published: { version: string; package_bytes: number; published_at: string; published_by: string } | null;
  update_ready: boolean;
};

/** Publish a game to the Game Hub: players get it the next time they open the hub, with no app store release.
 *  Only games the studio has packaged for the hub (its ship step) can be published; other apps show nothing. */
export default function HubPanel({ app }: { app: Application }) {
  const { can } = useAuth();
  const toast = useToast();
  const hub = useLoad(() => api.get<HubStatus>(`/applications/${app.id}/hub`), [app.id]);
  const [busy, setBusy] = useState(false);
  const s = hub.data;
  if (!s || (!s.packaged && !s.published)) return null;

  async function run(action: "publish" | "unpublish") {
    setBusy(true);
    try {
      await api.post(`/applications/${app.id}/hub/${action}`);
      toast(action === "publish" ? `${app.name} is in the Game Hub. Players get it the next time they open the hub.`
        : `${app.name} is out of the Game Hub's list.`);
      hub.reload();
    } catch (e) { toast((e as Error).message, "err"); }
    setBusy(false);
  }
  return (
    <Card className="mb-6 flex flex-wrap items-center gap-4 p-5">
      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand"><Gamepad2 size={20} /></span>
      <div className="min-w-0 flex-1 text-sm">
        <h2 className="font-semibold">Game Hub</h2>
        {s.published
          ? <p className="text-muted">In the hub for every player · published {ago(s.published.published_at)} by {s.published.published_by} · {kb(s.published.package_bytes)}
            {s.update_ready && <b className="text-ink"> · a newer build is ready</b>}</p>
          : <p className="text-muted">Not in the hub yet. Publishing adds it for every player the next time they open the hub, with no app store release.</p>}
      </div>
      {can("admin") && <div className="flex gap-2">
        {s.published && <Button size="sm" variant="ghost" disabled={busy} onClick={() => run("unpublish")}><Undo2 size={14} />Take out</Button>}
        {s.update_ready && <Button variant="primary" disabled={busy} onClick={() => run("publish")}>
          <Upload size={15} />{busy ? "Publishing…" : s.published ? "Publish update" : "Publish to Game Hub"}</Button>}
      </div>}
    </Card>
  );
}
