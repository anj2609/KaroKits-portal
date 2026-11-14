"use client";
import { ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { dateLabel, fewer, isHidden, looseRow, minGroupOf, num, pct } from "@/lib/analytics";
import { useLoad } from "@/lib/hooks";
import { Card, Chip, ErrorNote, PageHeader, Spinner } from "@/components/ui";
import { SERIES } from "@/components/charts";
import { AnalyticsTabs, Kpi, KpiGrid, Loose, NoData, Panel, PrintButton } from "@/components/analytics";

export default function AudiencePage() {
  const q = useLoad(() => api.get<any>("/analytics/audience"));
  const d = q.data;
  const hid = fewer(minGroupOf(d));
  const r = d?.retention ?? {};
  const themes: string[] = (d?.game_themes ?? []).filter((t: any) => !isHidden(t)).map((t: any) => looseRow(t).label);
  return (
    <>
      <PageHeader title="Game Hub audience" subtitle={d?.since ? `Measured since ${dateLabel(d.since)} · last 30 days` : "Last 30 days"}
        actions={<PrintButton />} />
      <AnalyticsTabs />
      {q.loading && !d ? <Spinner /> : q.error ? <ErrorNote error={q.error} /> : !(d?.players_30d > 0) ? <NoData /> : (
        <>
          <KpiGrid cols="sm:grid-cols-3">
            <Kpi big label="Players, last 30 days" value={num(d.players_30d)} />
            <Kpi big label="Daily players" value={num(d.dau_avg, 1)} hint="average per day since measuring began" />
            <Kpi big label="Minutes per player per day" value={num(d.minutes_per_player_day, 1)} hint="active play: idle and paused time not counted" />
            <Kpi big label="Sessions per player per day" value={num(d.sessions_per_player_day, 1)} />
            <Kpi big label="Come back the next day" value={pct(r.d1, 0)} hint={`${pct(r.d7, 0)} after a week · ${pct(r.d30, 0)} after a month`} />
            <Kpi big label="Games" value={num(Array.isArray(d.games) ? d.games.length : d.games)} hint={d.mau ? `${num(d.mau)} monthly players` : undefined} />
          </KpiGrid>

          {themes.length > 0 && <Panel title="Game themes" className="mt-4"><div className="flex flex-wrap gap-1.5">{themes.map((t) => <Chip key={t}>{t}</Chip>)}</div></Panel>}

          <div className="mt-4 grid gap-3">
            <Panel title="Devices"><Loose list={d.devices ?? []} hid={hid} color={SERIES[2]} /></Panel>
          </div>

          <Card className="mt-4 flex items-start gap-3 p-4 text-sm print-keep">
            <ShieldCheck size={18} className="mt-0.5 shrink-0 text-ok" />
            <div>First-party measurement only: the games and the hub report to AdForge and nowhere else. No personal data, no advertising IDs, IP addresses never stored; groups smaller than the privacy floor are not shown.</div>
          </Card>
        </>
      )}
    </>
  );
}
