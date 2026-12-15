"use client";
import { useState } from "react";
import { RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { COUNTRY, dateLabel, full, num } from "@/lib/analytics";
import { useLoad } from "@/lib/hooks";
import { Button, Card, ErrorNote, PageHeader, Spinner, cx, useToast } from "@/components/ui";
import { SERIES, TimeChart } from "@/components/charts";
import { AnalyticsTabs, DataTable, Kpi, KpiGrid, Panel, RangePicker, Section, useRange } from "@/components/analytics";

type Day = { day: string; downloads: number | null; redownloads: number | null; updates: number | null; uninstalls: number | null; active_devices: number | null };
type Store = {
  key: "play" | "app_store"; name: string; configured: boolean; missing: string[];
  last_import: { at: string; ok: boolean; message: string; last_ok_at: string | null } | null;
  totals: { downloads: number | null; redownloads: number | null; updates: number | null; uninstalls: number | null };
  active_devices: number | null; latest_day: string | null; daily: Day[]; countries: { country: string; downloads: number }[];
};
type Report = { from: string; to: string; stores: Store[]; app: { play_package: string; app_store_id: string } };

const ago = (iso?: string | null) => {
  if (!iso) return "never";
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 48 * 60 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
};

/** Whether a store is set up and what its last import said. */
function StoreStatus({ s }: { s: Store }) {
  const li = s.last_import;
  const state = !s.configured ? "off" : !li ? "wait" : li.ok ? "ok" : "bad";
  const dot = { ok: "bg-ok", bad: "bg-bad", wait: "bg-warn", off: "bg-muted" }[state];
  return (
    <Card className="p-4 text-sm">
      <div className="flex items-center gap-2 font-semibold"><span className={cx("h-2.5 w-2.5 rounded-full", dot)} />{s.name}</div>
      <div className="mt-1.5 text-muted">
        {state === "off" ? <>Not set up yet. Add {s.missing.join(", ")} to AdForge&apos;s .env (see docs/store-analytics-setup.md).</>
          : state === "wait" ? "Set up. The first import runs within a few minutes."
          : <>Last import {ago(li!.at)}: <span className={li!.ok ? "text-ink" : "text-bad"}>{li!.message}</span>
            {!li!.ok && li!.last_ok_at && <> · last good import {ago(li!.last_ok_at)}</>}</>}
      </div>
      {s.latest_day && <div className="mt-1 text-xs text-muted">Newest day in the store&apos;s report: {dateLabel(s.latest_day)}</div>}
    </Card>
  );
}

export default function StoreDownloadsPage() {
  const [range, setRange] = useRange(30);
  const { can } = useAuth();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const q = useLoad(() => api.get<Report>("/analytics/stores", range), [range.from, range.to]);
  const d = q.data;
  const play = d?.stores.find((s) => s.key === "play");
  const apple = d?.stores.find((s) => s.key === "app_store");

  const importNow = async () => {
    setBusy(true);
    try {
      const res = await api.post<{ store: string; ok: boolean; message: string }[]>("/analytics/stores/import");
      const bad = res.filter((r) => !r.ok);
      toast(bad.length ? bad.map((r) => `${r.store === "play" ? "Google Play" : "App Store"}: ${r.message}`).join(" · ") : "Both stores imported", bad.length ? "err" : "ok");
      await q.reload();
    } catch (e) {
      toast((e as Error).message, "err");
    } finally {
      setBusy(false);
    }
  };

  // from the first day either store reported, so the weeks before the app was out are not drawn as zeros
  const allDays = play?.daily.map((x) => x.day) ?? [];
  const has = (i: number) => (d?.stores ?? []).some((s) => s.daily[i]?.downloads != null || s.daily[i]?.active_devices != null);
  const start = Math.max(0, allDays.findIndex((_, i) => has(i)));
  const days = allDays.slice(start);
  const cut = (xs?: Day[]) => (xs ?? []).slice(start);
  const add = (a?: number | null, b?: number | null) => (a == null && b == null ? null : (a ?? 0) + (b ?? 0));
  const both = add(play?.totals.downloads, apple?.totals.downloads);
  const any = (d?.stores ?? []).some((s) => s.daily.some((x) => x.downloads != null));

  return (
    <>
      <PageHeader title="Store downloads" subtitle="Game Hub's official numbers from Google Play and the App Store. Both stores report 1–2 days late."
        actions={<div className="flex items-center gap-2">
          {can("editor") && <Button onClick={importNow} disabled={busy}><RefreshCw size={15} className={busy ? "animate-spin" : ""} />{busy ? "Importing…" : "Import now"}</Button>}
          <RangePicker value={range} onChange={setRange} />
        </div>} />
      <AnalyticsTabs />
      {q.loading && !d ? <Spinner /> : q.error ? <ErrorNote error={q.error} /> : d && (
        <>
          <div className="mb-4 grid gap-3 md:grid-cols-2">{d.stores.map((s) => <StoreStatus key={s.key} s={s} />)}</div>

          {!any ? (
            <Card className="p-6 text-center text-sm text-muted">No store numbers in this period yet. They appear after the first successful import.</Card>
          ) : (
            <>
              <KpiGrid cols="sm:grid-cols-3 lg:grid-cols-6">
                <Kpi label="Downloads, both stores" value={full(both)} hint="first-time installs in this period" />
                <Kpi label="Google Play downloads" value={full(play?.totals.downloads)} hint="new devices, as Play Console counts them" />
                <Kpi label="App Store downloads" value={full(apple?.totals.downloads)} hint="first-time downloads" />
                <Kpi label="Play uninstalls" value={full(play?.totals.uninstalls)} />
                <Kpi label="Play active devices" value={full(play?.active_devices)} hint="devices that have it installed now" />
                <Kpi label="App Store redownloads" value={full(apple?.totals.redownloads)} hint="people who had it before" />
              </KpiGrid>

              <div className="mt-3 grid gap-3">
                <Panel title="Downloads per day">
                  <TimeChart days={days} series={[
                    { name: "Google Play", values: cut(play?.daily).map((x) => x.downloads) },
                    { name: "App Store", values: cut(apple?.daily).map((x) => x.downloads), color: SERIES[1] },
                  ]} />
                </Panel>
                {play?.daily.some((x) => x.active_devices != null) && (
                  <Panel title="Google Play: devices with the app installed">
                    <TimeChart days={days} series={[{ name: "Active devices", values: cut(play.daily).map((x) => x.active_devices), color: SERIES[2] }]} />
                  </Panel>
                )}
              </div>

              <div className="mt-1 grid gap-x-3 lg:grid-cols-2">
                {[play, apple].filter(Boolean).map((s) => (
                  <Section key={s!.key} title={`${s!.name}: downloads by country`}>
                    <DataTable hiddenText="" rows={s!.countries} rowKey={(r) => r.country} empty="No downloads by country in this period." cols={[
                      { key: "country", label: "Country", render: (r) => COUNTRY(r.country) },
                      { key: "downloads", label: "Downloads", right: true, render: (r) => full(r.downloads), bar: (r) => r.downloads },
                    ]} />
                  </Section>
                ))}
              </div>

              <Section title="Day by day">
                <DataTable hiddenText="" rows={allDays.map((day, j) => {
                  const p = play?.daily[j], a = apple?.daily[j];
                  return { day, play: p?.downloads, uninstalls: p?.uninstalls, active: p?.active_devices, apple: a?.downloads, re: a?.redownloads, updates: add(p?.updates, a?.updates) };
                }).filter((r) => r.play != null || r.apple != null || r.active != null).reverse()} rowKey={(r) => r.day} cols={[
                  { key: "day", label: "Day", render: (r) => <span className="whitespace-nowrap">{dateLabel(r.day)}</span> },
                  { key: "play", label: "Play downloads", right: true, render: (r) => full(r.play) },
                  { key: "uninstalls", label: "Play uninstalls", right: true, render: (r) => full(r.uninstalls) },
                  { key: "active", label: "Play active devices", right: true, render: (r) => full(r.active) },
                  { key: "apple", label: "App Store downloads", right: true, render: (r) => full(r.apple) },
                  { key: "re", label: "App Store redownloads", right: true, render: (r) => full(r.re) },
                  { key: "updates", label: "Updates", right: true, render: (r) => num(r.updates) },
                ]} />
              </Section>
            </>
          )}
          <p className="mt-4 text-xs text-muted">Google Play {d.app.play_package} · App Store app {d.app.app_store_id}. Imported every 6 hours; read-only access, nothing here can change the apps or their listings.</p>
        </>
      )}
    </>
  );
}
