"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { fewer, full, mean, minGroupOf, num, pct, secs, sum } from "@/lib/analytics";
import { useLoad } from "@/lib/hooks";
import { ErrorNote, PageHeader, Spinner } from "@/components/ui";
import { SERIES, TimeChart } from "@/components/charts";
import { AnalyticsTabs, DataTable, Kpi, KpiGrid, NoData, Panel, RangePicker, Section, useRange } from "@/components/analytics";

export default function AnalyticsPage() {
  const [range, setRange] = useRange(30);
  const q = useLoad(() => api.get<any>("/analytics/games", range), [range.from, range.to]);
  const d = q.data;
  const hub = d?.hub ?? {};
  const hid = fewer(minGroupOf(d));
  const dau: any[] = hub.dau ?? [];
  const played = dau.some((x) => (x.n ?? 0) > 0) || (d?.games ?? []).some((g: any) => (g.sessions ?? 0) > 0);
  return (
    <>
      <PageHeader title="Analytics" subtitle="Players in the Game Hub and in each game. First-party, measured in the apps themselves."
        actions={<RangePicker value={range} onChange={setRange} />} />
      <AnalyticsTabs />
      {q.loading && !d ? <Spinner /> : q.error ? <ErrorNote error={q.error} /> : !played ? <NoData /> : (
        <>
          <h2 className="mb-3 text-base font-semibold">Game Hub</h2>
          <KpiGrid cols="sm:grid-cols-3 lg:grid-cols-6">
            <Kpi label="Monthly players" value={num(hub.mau)} hint="played in the last 30 days" />
            <Kpi label="Daily players" value={num(mean(dau), 1)} hint="average per day since measuring began" />
            <Kpi label="New players" value={num(sum(hub.new_players))} hint="in this period" />
            <Kpi label="Minutes per player per day" value={num(hub.minutes_per_player_day, 1)} />
            <Kpi label="Sessions" value={num(hub.sessions)} />
            <Kpi label="Retention d1 / d7 / d30" value={<span className="text-xl">{pct(hub.retention?.d1, 0)} · {pct(hub.retention?.d7, 0)} · {pct(hub.retention?.d30, 0)}</span>} hint="came back after 1, 7, 30 days" />
          </KpiGrid>
          <div className="mt-3 grid gap-3 lg:grid-cols-2">
            <Panel title="Daily players"><TimeChart days={dau.map((x) => x.day)} series={[{ name: "Daily players", values: dau.map((x) => x.n) }]} /></Panel>
            <Panel title="New players per day"><TimeChart days={(hub.new_players ?? []).map((x: any) => x.day)} series={[{ name: "New players", values: (hub.new_players ?? []).map((x: any) => x.n), color: SERIES[2] }]} /></Panel>
          </div>

          <Section title="Game opens from the hub">
            <DataTable hiddenText={hid} rows={hub.game_opens ?? []} rowKey={(r) => r.app_key} cols={[
              { key: "name", label: "Game", render: (r) => r.name ?? r.app_key },
              { key: "opens", label: "Opens", right: true, render: (r) => full(r.opens), bar: (r) => r.opens },
              { key: "players", label: "Players", right: true, render: (r) => full(r.players) },
              { key: "avg_minutes", label: "Avg minutes", right: true, render: (r) => num(r.avg_minutes, 1) },
            ]} />
          </Section>

          <Section title="Games" subtitle="Open a game for its audience, retention, levels and health.">
            <DataTable hiddenText={hid} rows={d.games ?? []} rowKey={(r) => r.app_key} cols={[
              { key: "name", label: "Game", render: (r) => <Link href={`/analytics/${encodeURIComponent(r.app_key)}`} className="font-medium text-brand hover:underline">{r.name ?? r.app_key}</Link> },
              { key: "dau_avg", label: "Daily players", right: true, render: (r) => num(r.dau_avg, 0) },
              { key: "players", label: "Players", right: true, render: (r) => full(r.players), bar: (r) => r.players },
              { key: "sessions", label: "Sessions", right: true, render: (r) => full(r.sessions) },
              { key: "avg_session_s", label: "Avg session", right: true, render: (r) => secs(r.avg_session_s) },
              { key: "d1", label: "D1", right: true, render: (r) => pct(r.d1, 0) },
              { key: "d7", label: "D7", right: true, render: (r) => pct(r.d7, 0) },
              { key: "levels_won_rate", label: "Levels won", right: true, render: (r) => pct(r.levels_won_rate, 0) },
              { key: "errors_per_session", label: "Errors / session", right: true, render: (r) => num(r.errors_per_session, 2) },
              { key: "fps", label: "FPS", right: true, render: (r) => num(r.fps, 0) },
            ]} />
          </Section>
        </>
      )}
    </>
  );
}
