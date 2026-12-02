"use client";
// "Write your own idea": the same fields as a researched idea (docs/ideas-spec.md §6). The server runs every check
// except evidence and answers with the stored idea, whose checks are shown here.
import { useState } from "react";
import { api } from "@/lib/api";
import type { Kind } from "@/lib/brands";
import { useLoad } from "@/lib/hooks";
import { Button, ErrorNote, Field, Input, Modal, Select, Spinner, Textarea, cx } from "@/components/ui";
import { Checks, ScoreBar } from "@/components/ideas/IdeaCard";
import { MIN_SHOWN, fields, fmtScore, rows, type Idea } from "@/lib/ideas";

const EMPTY = { title: "", pitch: "", fun: "", replay: "", idle: "", core_verb: "", twist: "", theme: "", player_action: "", run_ends: "", session_seconds: 60, mode: "levels", look: "", themes: "", build_effort: "medium" };

export function OwnIdeaModal({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const cat = useLoad(() => api.get<any>("/asset-kinds"));
  const kinds = rows<Kind>(cat.data).filter((k) => k.is_active !== false);
  const [f, setF] = useState(EMPTY);
  const [objs, setObjs] = useState<Record<string, string>>({}); // asset kind -> its role in play
  const [err, setErr] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<Idea | null>(null);
  const set = (k: keyof typeof EMPTY) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: k === "session_seconds" ? Number(e.target.value) : e.target.value });
  const toggle = (key: string) => setObjs((o) => { const n = { ...o }; if (key in n) delete n[key]; else n[key] = ""; return n; });

  async function save() {
    setSaving(true); setErr(null);
    try {
      const body = {
        ...f, themes: f.themes.split(",").map((s) => s.trim()).filter(Boolean),
        fun: f.fun.trim() || undefined, replay: f.replay.trim() || undefined, idle: f.idle.trim() || undefined,
        ad_objects: Object.entries(objs).map(([asset_kind, role_in_play]) => ({ asset_kind, role_in_play: role_in_play.trim() || undefined })),
      };
      const r = await api.post<Idea>("/ideas", body);
      setResult(r); onSaved();
    } catch (e) { setErr(e); }
    finally { setSaving(false); }
  }

  if (result) {
    const r = fields(result);
    const failed = Object.values(result.checks ?? {}).filter((c) => !c.ok).length;
    return (
      <Modal title="Your idea is saved" onClose={onClose} footer={<Button variant="primary" onClick={onClose}>Done</Button>}>
        <div className="space-y-4">
          <div><div className="font-semibold">{r.title}</div>{r.pitch && <div className="text-sm text-muted">{r.pitch}</div>}</div>
          {result.score != null && <div className="text-sm">Score <span className="font-semibold tabular-nums">{fmtScore(result.score)}</span> / 100{result.score < MIN_SHOWN ? ` (under ${MIN_SHOWN}: it will not be shown in Ideas)` : ""}</div>}
          <ScoreBar idea={result} />
          <div><div className="mb-1.5 text-sm font-medium">{failed ? `${failed} check${failed === 1 ? "" : "s"} failed (hover for why)` : "Every check passed"}</div><Checks idea={result} /></div>
          <p className="text-xs text-muted">The evidence check is skipped for your own ideas. It is listed under "Your ideas".</p>
        </div>
      </Modal>
    );
  }

  return (
    <Modal wide title="Write your own idea" onClose={onClose}
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" disabled={saving || !f.title.trim() || !f.pitch.trim()} onClick={save}>{saving ? "Checking…" : "Save and check"}</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Title"><Input value={f.title} onChange={set("title")} placeholder="Fizz Stack" /></Field>
        <Field label="Core verb" hint="the mechanic, one verb"><Input value={f.core_verb} onChange={set("core_verb")} placeholder="stack" /></Field>
        <div className="sm:col-span-2"><Field label="Pitch" hint="one sentence"><Textarea rows={2} value={f.pitch} onChange={set("pitch")} /></Field></div>
        <Field label="The fun" hint="optional: the moment that feels good"><Input value={f.fun} onChange={set("fun")} placeholder="the stack wobbles and you catch it just in time" /></Field>
        <Field label="Why play again" hint="optional: why a 10th run"><Input value={f.replay} onChange={set("replay")} placeholder="every level adds a new can shape to balance" /></Field>
        <div className="sm:col-span-2"><Field label="If you do nothing" hint="optional: what happens if the player stops touching the screen (they should lose, or score nothing)"><Input value={f.idle} onChange={set("idle")} placeholder="the cans pile up and the stack topples within ten seconds" /></Field></div>
        <Field label="Twist" hint="the one fresh thing"><Input value={f.twist} onChange={set("twist")} /></Field>
        <Field label="Theme"><Input value={f.theme} onChange={set("theme")} placeholder="summer beach" /></Field>
        <Field label="Player action" hint="one thumb: tap, swipe or drag"><Input value={f.player_action} onChange={set("player_action")} placeholder="one thumb: tap to drop" /></Field>
        <Field label="A run ends"><Input value={f.run_ends} onChange={set("run_ends")} placeholder="when the stack topples" /></Field>
        <Field label="Session length (seconds)" hint="30 to 120"><Input type="number" min={30} max={120} value={f.session_seconds} onChange={set("session_seconds")} /></Field>
        <Field label="Mode"><Select value={f.mode} onChange={set("mode")}><option value="levels">Levels</option><option value="endless">Endless</option></Select></Field>
        <Field label="Look" hint="a few words"><Input value={f.look} onChange={set("look")} /></Field>
        <Field label="Themes" hint="comma separated"><Input value={f.themes} onChange={set("themes")} placeholder="summer, party" /></Field>
        <Field label="Build effort"><Select value={f.build_effort} onChange={set("build_effort")}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></Select></Field>
        <div className="sm:col-span-2">
          <div className="text-sm font-medium">Ad objects <span className="font-normal text-muted">({Object.keys(objs).length} picked; at least 4, one you play with, one any brand can supply)</span></div>
          {cat.loading && !cat.data ? <Spinner /> : cat.error ? <ErrorNote error={cat.error} /> : (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {kinds.map((k) => (
                <button key={k.key} type="button" onClick={() => toggle(k.key)}
                  className={cx("rounded-md border px-2 py-1 text-xs font-medium", k.key in objs ? "border-brand bg-brand-soft text-brand" : "border-line text-muted hover:bg-subtle")}>
                  {k.name}{k.universal && <span className="ml-1 opacity-70">· any brand</span>}
                </button>))}
            </div>)}
          {Object.keys(objs).length > 0 && (
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              {Object.entries(objs).map(([key, role]) => (
                <Field key={key} label={`${kinds.find((k) => k.key === key)?.name ?? key}: role in play`}>
                  <Input value={role} onChange={(e) => setObjs({ ...objs, [key]: e.target.value })} placeholder="the piece you stack" />
                </Field>))}
            </div>)}
        </div>
        {err ? <div className="sm:col-span-2"><ErrorNote error={err} /></div> : null}
      </div>
    </Modal>
  );
}
