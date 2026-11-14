"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { fewer, full, isHidden, mean, minGroupOf, ms, num, pct, secs, sum } from "@/lib/analytics";
import { useLoad } from "@/lib/hooks";
import { ErrorNote, PageHeader, Spinner } from "@/components/ui";
import { Bars, CohortTable, Funnel, SERIES, StackedBars, TimeChart } from "@/components/charts";
import { DataTable, Kpi, Loose, KpiGrid, NoData, Panel, PrintButton, RangePicker, Section, useRange } from "@/components/analytics";

export default function GameAnalyticsPage() {
  const { app } = useParams<{ app: string }>();
  const [range, setRange] = useRange(30);
  const q = useLoad(() => api.get<any>(`/analytics/games/${encodeURIComponent(app)}`, range), [app, range.from, range.to]);
  const d = q.data;
  const hid = fewer(minGroupOf(d));
  const a = d?.audience ?? {}, e = d?.engagement ?? {}, r = d?.retention ?? {}, p = d?.progress ?? {}, h = d?.health ?? {};
  const dau: any[] = a.dau ?? [];
  const played = (e.sessions ?? 0) > 0 || dau.some((x) => (x.n ?? 0) > 0);
  const levels: any[] = p.levels ?? [];
  const shownLevels = levels.filter((l) => !isHidden(l));
  return (
    <>
      <div className="mb-2 text-sm text-muted print:hidden"><Link href="/analytics" className="hover:underline">Analytics</Link> /</div>
      <PageHeader title={d?.name ?? app} subtitle="Game analytics" actions={<><RangePicker value={range} onChange={setRange} /><PrintButton /></>} />
      {q.loading && !d ? <Spinner /> : q.error ? <ErrorNote error={q.error} /> : !played ? <NoData /> : (
        <>
          <Section title="Audience" className="mt-0">
            <KpiGrid cols="sm:grid-cols-3">
              <Kpi label="Monthly players" value={num(a.mau)} />
              <Kpi label="Daily players" value={num(mean(dau), 1)} hint="average per day since measuring began" />
              <Kpi label="New players" value={num(sum(a.new_players))} hint="in this period" />
            </KpiGrid>
            <div className="mt-3 grid gap-3 lg:grid-cols-2">
              <Panel title="Daily players"><TimeChart days={dau.map((x) => x.day)} series={[{ name: "Daily players", values: dau.map((x) => x.n) }]} /></Panel>
              <Panel title="New players per day"><TimeChart days={(a.new_players ?? []).map((x: any) => x.day)} series={[{ name: "New players", values: (a.new_players ?? []).map((x: any) => x.n), color: SERIES[2] }]} /></Panel>
              <Panel title="Devices"><Loose list={a.devices} hid={hid} color={SERIES[2]} /></Panel>
            </div>
          </Section>

          <Section title="Engagement" page>
            <KpiGrid cols="sm:grid-cols-4">
              <Kpi label="Sessions" value={num(e.sessions)} />
              <Kpi label="Sessions per player" value={num(e.sessions_per_player, 1)} />
              <Kpi label="Avg session" value={secs(e.avg_session_s)} hint="active time: idle and paused time not counted" />
              <Kpi label="Minutes per player per day" value={num(e.minutes_per_player_day, 1)} />
            </KpiGrid>
            <Panel title="Screens viewed" className="mt-3">
              <Bars hiddenText={hid} rows={(e.screens ?? []).map((s: any, i: number) => isHidden(s) ? { key: `h${i}`, label: "", value: null, hidden: true } : { key: s.name, label: s.name, value: s.views })} />
            </Panel>
          </Section>

          <Section title="Retention" subtitle="Share of new players who came back on day 1, 7, 14, 30 after their first day.">
            <KpiGrid cols="grid-cols-3">
              <Kpi label="Day 1" value={pct(r.d1, 0)} /><Kpi label="Day 7" value={pct(r.d7, 0)} /><Kpi label="Day 30" value={pct(r.d30, 0)} />
            </KpiGrid>
            <Panel title="By install week" className="mt-3">
              <CohortTable hiddenText={hid} rows={r.cohorts ?? []} cols={[{ key: "d1", label: "Day 1" }, { key: "d7", label: "Day 7" }, { key: "d14", label: "Day 14" }, { key: "d30", label: "Day 30" }]} />
            </Panel>
          </Section>

          <Section title="Progress" page>
            {!levels.length && !(p.runs > 0) ? <NoData title="No levels or runs reported">This game hasn't sent level or run events in this period.</NoData> : (
              <>
                {(p.runs ?? 0) > 0 && <KpiGrid cols="sm:grid-cols-4">
                  <Kpi label="Runs" value={num(p.runs)} /><Kpi label="Avg score" value={num(p.avg_score, 0)} />
                  <Kpi label="Best score" value={num(p.best_score)} /><Kpi label="Avg run" value={secs(p.avg_run_s)} />
                </KpiGrid>}
                {levels.length > 0 && <div className="mt-3 grid gap-3 lg:grid-cols-2">
                  <Panel title="Level funnel: plays started per level">
                    <Funnel steps={shownLevels.map((l) => ({ key: String(l.level), label: `Level ${l.level}`, value: l.started ?? 0 }))} />
                  </Panel>
                  <Panel title="How level plays ended">
                    <StackedBars series={["Won", "Lost", "Quit"]} rows={shownLevels.map((l) => ({ key: String(l.level), label: `Level ${l.level}`, parts: [l.won ?? 0, l.lost ?? 0, l.quit ?? 0] }))} />
                  </Panel>
                </div>}
                {levels.length > 0 && <div className="mt-3"><DataTable hiddenText={hid} rows={levels} rowKey={(l) => String(l.level)} cols={[
                  { key: "level", label: "Level" },
                  { key: "started", label: "Started", right: true, render: (l) => full(l.started) },
                  { key: "won", label: "Won", right: true, render: (l) => full(l.won) },
                  { key: "lost", label: "Lost", right: true, render: (l) => full(l.lost) },
                  { key: "quit", label: "Quit", right: true, render: (l) => full(l.quit) },
                  { key: "win_rate", label: "Win rate", right: true, render: (l) => pct(l.win_rate, 0) },
                  { key: "avg_s", label: "Avg time", right: true, render: (l) => secs(l.avg_s) },
                ]} /></div>}
              </>)}
          </Section>

          <Section title="Health">
            <KpiGrid cols="sm:grid-cols-3 lg:grid-cols-5">
              <Kpi label="Load time (median)" value={ms(h.load_ms_p50)} /><Kpi label="Load time (slowest 10%)" value={ms(h.load_ms_p90)} />
              <Kpi label="FPS (average)" value={num(h.fps_avg, 0)} /><Kpi label="FPS (worst 10%)" value={num(h.fps_p10, 0)} />
              <Kpi label="Errors per session" value={num(h.errors_per_session, 2)} />
            </KpiGrid>
            <div className="mt-3"><DataTable hiddenText={hid} rows={h.top_errors ?? []} empty="No errors reported in this period." rowKey={(x, i) => `${i}`} cols={[
              { key: "msg", label: "Top errors", render: (x) => <code className="text-xs">{x.msg}</code> },
              { key: "n", label: "Count", right: true, render: (x) => full(x.n), bar: (x) => x.n },
            ]} /></div>
          </Section>
        </>
      )}
    </>
  );
}
