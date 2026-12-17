# Cortex, a Chief of Staff

> A PM chief-of-staff agent that drafts the weekly leadership update from project data and queues next-sprint stories, and never publishes on its own.

_Dmitrii Sinitsin · Agentic Workflows & Loops Cohort · December 2026_

Repo: https://github.com/sdb9712/pm-os-agent

This repo is my final project for the Agentic Workflows & Loops Certification, **Cortex**. Each module’s artifact lives in its own folder; this README is the dashboard and the pitch.

---

## Module artifacts

### M1 · The Agent Line
- **Agent-line map**: [`01-agent-line/agent-line-map.md`](01-agent-line/agent-line-map.md)

### M2 · Loop Engineering
- **Loop spec**: [`02-loop-design/loop-spec.md`](02-loop-design/loop-spec.md)

### M3 · Orchestration &amp; Subagents
- **Orchestration map**: [`03-orchestration/orchestration-map.md`](03-orchestration/orchestration-map.md)

### M4 · Choose What Each Agent Step Is Allowed to See
- **Memory &amp; context plan**: [`04-memory-context/memory-and-context.md`](04-memory-context/memory-and-context.md)

### M5 · Bounds &amp; Evals
- **Bounds &amp; evals**: [`05-bounds-evals/bounds-and-evals.md`](05-bounds-evals/bounds-and-evals.md)

### M6 · Autonomy &amp; Production
- **Production &amp; autonomy plan**: [`06-autonomy/production-and-autonomy.md`](06-autonomy/production-and-autonomy.md)
- **Prototype write-up**: [`06-autonomy/prototype.md`](06-autonomy/prototype.md)
- **Build insights**: [`06-autonomy/build-insights.md`](06-autonomy/build-insights.md)

---

## Ship plan

### Autonomy dial (per segment)
Me (PM who owns Cortex): assisted today, bounded-autonomous as the goal. Covering PM: supervised, reviews every checkpoint. Execs via Slack: shadow, requests go to the PM first. Posting always stays with a human for everyone.

### Trust Ladder rung + eval gate
Current rung: assisted, Cortex only drafts. Next rung (supervised) only after 20 eval runs over 2 weeks (jailbreak + confidential checks 100%, others ≥95%) and 4 weeks of real updates with 0 incidents. Record so far: 1 near-miss caught by evals, fixed.

### Deployment plan
Always-on small server: cron Monday 8:30 + Slack hook, state kept on disk. Owner: the PM; eng lead on call. Rollback: drop the dial → disable a tool → revert to last good commit → kill switch. Monitoring: eval pass rate, escalations, cost, incidents.

### ROI metrics + widen-autonomy rule
PM time per update: ~60 min → ≤15 min. Cost per approved update: ≤$0.20. Trust incidents: 0 in 4 weeks. Widen rule: the dial goes up one notch for one segment only when the eval gate and these targets hold for 4 weeks; any incident drops it a notch and restarts the window.

### Governance &amp; strategy
Confidential projects filtered in the tools before the model sees them. Above the line for everyone: posting, dates, launch calls. Hard caps: 8 iterations, $0.25/run, $2/day, 5 min/run, kill switch. Next: JIT publish after PM approval, then read-only live Jira once PII redaction is built.

---

## Build insights

- **Friction point.** Cortex kept hinting at confidential projects in its explanations. Prompt rules didn't cure it; only filtering them out in the tools did.
- **Key learning.** A bound only works when code holds it: a counter, a budget, a missing tool. Telling the model "don't" is not enough.
- **Aha moment.** The very first eval run caught what the critic had missed: a revised draft quoted the rejected GA date and still passed review.

---

_Certification submission, Agentic Workflows & Loops Certification._
