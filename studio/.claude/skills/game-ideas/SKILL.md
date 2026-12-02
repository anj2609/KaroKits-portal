---
name: game-ideas
description: "Researches the mobile casual games market from real signals (App Store and Google Play charts and reviews, web games, news, Reddit) and proposes the top 5 checked, scored game ideas for the studio. Use when asked for game ideas or market research, or with `run=<id>` from AdForge."
argument-hint: "[run=<id>] [focus words, e.g. puzzle games where drinks are the power-up]"
user-invocable: true
allowed-tools: Read, Bash, Agent
---
# Find game ideas

You are the research lead. **Code collects, checks and scores; the `market-researcher` agent writes and judges; you
coordinate.** The contract is `<ADFORGE_ROOT>/docs/ideas-spec.md`; do not re-read it beyond what a step needs.
Our games are casual portrait one-thumb games played on phones: the market is mobile.

**Headless:** AdForge may run this with nobody watching. Never ask a question; decide and say so in your reply.
Never invent signals, numbers or games. A source that failed stays failed.

`PY` and `R` are the `py=` and `r=` arguments: AdForge's Python and its `research.py`, exactly as allowed for this
run, so always type them exactly as given. `<ADFORGE_ROOT>` is `R` without `/backend/scripts/research.py`. By hand,
without them: `node .claude/scripts/paths.mjs` prints `ADFORGE_PYTHON` (= `PY`) and `ADFORGE_ROOT`
(`R` = `<ADFORGE_ROOT>/backend/scripts/research.py`).

**Arguments:** `run=<id>` (AdForge already created the run), `py=<path>` and `r=<path>` (AdForge passes both), and/or
focus words (everything else).

1. **Collect:** `PY R start [--run <id>] [--focus "<focus>"]`. It prints the run id and its folder
   (`<ADFORGE_ROOT>/studio/research/<run_id>`). If it fails, stop and reply with its error. Google Play is slow (a few
   minutes, ≥ 1 s per call): wait for it. Read only the summary it prints, not `signals.json` or `brief.md`.
2. **Mechanics:** `PY R status <run_id> mechanics`. Start ONE `market-researcher` agent with the folder path, the
   focus (if any), and "do Job 1 only". When it returns, check `mechanics.json` exists (`ls`). If not:
   `PY R status <run_id> failed --error "<why>"` and stop.
3. **Screenshots:** `PY R shots <run_id>`. It saves a few store screenshots of each mechanic's best games and writes
   `shots/index.md`. If it fails or saves none, go on (say so in your reply).
4. **Ideas:** `PY R status <run_id> ideas`. Give the SAME agent "do Job 2" (continue it; only if you can't, start a
   fresh `market-researcher` with the folder path, the focus and "do Job 2"). Check `ideas.json` exists (`ls`; don't
   read it). If not: `PY R status <run_id> failed --error "<why>"` and stop.
5. **Pairs:** `PY R pairs <run_id>`. It prints how many ideas pass the checks so far and writes `pairs.json`.
   If fewer than 3 ideas pass, run the agent ONCE more with: "Job 2 again: the checks rejected most ideas; here is the
   summary: <paste>. Write a fresh ideas.json that passes them." Then `pairs` again.
6. **Judging:** if `pairs` wrote at least one pair, give the agent "do Job 3" with the folder path (continue the same
   agent if you can; otherwise start a `market-researcher` for Job 3 only). Check `judgements.json` exists (`ls`).
   If it does not, go on: finish falls back to the self-scores and says so.
7. **Check and score:** `PY R status <run_id> scoring`, then `PY R finish <run_id>`. It prints the top 5 with scores,
   how many ideas failed which checks, what it changed in the mechanics, and where hook/feel/depth came from.
8. **Improve (once):** `PY R status <run_id> improving`, then `PY R improve <run_id>`. If it prints "nothing to
   improve", go to 9. Otherwise give the agent "do Job 4" with the folder path (continue the same agent if you can).
   Check `revisions.json` exists (`ls`); if not, go to 9 and say so. Then `PY R revise <run_id>`, `PY R pairs <run_id>`.
   If `pairs` lists revised ideas failing checks, give the agent ONCE: "Job 4 fix: these revisions failed checks:
   <paste the lines>; write revisions.json again with only them, fixed", then `PY R revise` and `PY R pairs` again.
   Then give the agent "do Job 3 again: new pairs.json, judge every pair", then `PY R status <run_id> scoring` and
   `PY R finish <run_id>` (the better of each idea and its revision is kept). Never a second improve round.
9. **Reply** in at most 8 lines: the run id, which sources worked, how many screenshots the agent saw, the top 5 (title, score,
   one-line pitch, "revised" if it is a revision), and "Cards and evidence: AdForge → Ideas".

Keep it cheap: one agent (reused for Jobs 2, 3 and 4 when possible), at most two idea rounds and one improve round, no browsing (the signals
and the store screenshots are the evidence).
