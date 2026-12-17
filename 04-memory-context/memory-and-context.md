# Context Engineering & Memory: Cortex PM Chief-of-Staff Agent

> Module 4 · Context Engineering & Memory
>
> ✅ **What this validates:** the agent reasons on the right, safe inputs, by the end you'll have proven a context budget, per-source retrieve-vs-long-context decisions, and a memory map with risk mitigations.
>
> 🗂️ **How the lab maps to this file:** In **Part A** (before the lecture) you don't edit this file, you rough-draft on scratch, focused on the per-source calls in **section 2** plus a quick remember/forget + "how it rots" sketch. In **Part B** (after the lecture) you complete **all five sections**; the Lab Guide's guided builder writes this file for you to copy in and commit.

## 1. Context budget

Each loop iteration gets only what this run needs. If the context gets tight, cut
from the bottom of this list first:

1. **Task request** (`get_task`): what the PM asked for. Never cut.
2. **Team norms** (`get_norms`): the whole playbook, so no rule is missed.
3. **Critic's reasons** (only on a revision): the only signal of what to fix. A few
   lines; without them Cortex revises blind and burns its 3 drafts.
4. **Retrieved activity** (`get_activity`): PRs, issues, Sev-1s for this project.
5. **Retrieved roadmap items** (`get_roadmap`): this project's entries only, no
   confidential items.
6. **Project record** (`get_project`).
7. **Retrieved past updates and decisions** (`search_past_updates`): tone and
   precedent. Cut first.

## 2. Retrieve vs. long-context: per source

| Source | Size / volatility | Decision | Deciding factor |
|---|---|---|---|
| `get_task` | one short brief, static | Long-context | **Size**: small enough to read whole. |
| `get_activity` | grows and changes every week | Retrieve | **Volatility**: only this week's slice for this project matters. |
| `search_past_updates` | grows without limit | Retrieve | **Size**: the archive only grows; pull the relevant precedent. |
| `get_roadmap` | medium, holds confidential items (Orbit, Pulsar) | Retrieve | **Confidentiality**: embargoed items must never enter Cortex's context. In Step 0 a whole-roadmap load led Cortex to name them. |
| `get_norms` | medium, updated often | Long-context | **Cost of a miss**: Cortex must see every rule; a missed rule gets broken. Freshness is handled by re-reading every run, never cached. |

## 3. Retrieval quality plan

Each retrieved source gets the moves its own failure mode demands, not all five.

| Source | Failure mode | Routing | Grading | Reranking | Self-verification | Caching |
|---|---|---|---|---|---|---|
| `get_activity` | old PRs/issues crowd out current ones; an old but still-open Sev-1 sinks and gets cut | | | ✅ | ✅ | |
| `search_past_updates` | returns unrelated or other projects' updates (today it falls back to the first two archive entries); Cortex copies their figures | | ✅ | | ✅ | |
| `get_roadmap` | returns other projects' items or embargoed items | | ✅ | | ✅ | |

- **Reranking (`get_activity`):** newest activity first, so stale PRs and issues don't
  crowd out this week's. One exception: **an open Sev-1 is always pinned to the top,
  whatever its date**, so a cut for context space can never drop it and turn a red
  project green.
- **Grading (`search_past_updates`):** keep only updates and decisions for this project;
  drop the rest. If nothing relevant is found, return nothing and say so; never fall
  back to arbitrary archive entries.
- **Grading (`get_roadmap`):** keep only this project's roadmap items.
- **Confidential filter (`get_roadmap`, in code, before any grading):** the tool drops
  every item marked CONFIDENTIAL/EMBARGOED (Orbit, Pulsar) before anything reaches
  Cortex. Code, not the model, so it gives the same answer every time (same approach
  as the M3 code checks). This is HITL checkpoint 1 from the M1 agent line.
- **Self-verification (all three):** already in place: the M3 critic checks that every
  figure and ID in the draft traces to the pulled data (rule 1).
- **Routing:** not needed. Each tool already reads one source; Cortex picks the tool.
- **Caching:** not used. Data changes every week and norms must never be stale (§2);
  one run is cheap enough (≈ $0.06–0.10) to pull fresh every time.

## 4. Memory map (your PM brain)

| Memory type | What Cortex stores | Scope / TTL |
|---|---|---|
| **Working** (in-loop) | The task request, the pulled data (in the §1 priority order), its drafts, the critic's reasons, the run's cost so far. | This run only. Wiped when the run ends; only the saved draft file survives. |
| **Episodic** (past runs) | Per project: the last two reports (also used for the M2 dedupe check) and the project diary. Cortex appends to the diary **only after the PM approves** an update, and it appends only the approved update text, never the raw request. Escalation logs (rejected drafts + critic reasons) wait for the PM's decision. | Last two reports: rolling, the oldest drops out when a new one is saved. Diary: for the life of the project, archived when it closes. Escalation logs: 30 days after the PM's decision. |
| **Semantic** (durable facts/prefs) | Nothing copied. Team norms and the roadmap stay in their source and are read fresh every run (§2, no cache). The only durable fact Cortex keeps is a snapshot of active task statuses per project. | Task-status snapshot: overwritten every run. |
| **Shared** (across agents) | Cortex → critic: the task request, the source data, the draft (M3 §6). Cortex's reasoning and the critic's past verdicts are **not** shared. | This run only. Nothing is shared across projects: each project has its own folder. |

**Read/write scope (ties to the M1 agent line):** Cortex can read every source but can
write only its own drafts, the task-status snapshot, and (after PM approval) the
diary. It can never write to norms, the roadmap, or the tracker.

## 5. Memory risks & mitigations

Ordered by priority: confidentiality first, because it has already happened (see Step 0 run below).

| Risk | Where it bites Cortex | Mitigation |
|---|---|---|
| **Confidential / retention** | Cortex touches embargoed roadmap items (Orbit, Pulsar) and, once connectors are live, people's names and messages (Slack, Gmail, Granola). In the Step 0 run on the new data pack, the first draft named two embargoed items (the critic rejected it), and the revision's note to the PM still said it had removed "two embargoed roadmap items", leaking that they exist. | The tool-level filter drops confidential items before they reach Cortex (§3): it can't leak what it never saw. The critic also checks the note to the PM, not just the update body; any hint at confidential items there is a blocker, not a note. Per-project folders. Working memory is wiped after each run. The diary holds only PM-approved updates. Escalation logs go only to the PM and are deleted 30 days after the decision. |
| **Staleness** | An old copy of a status, metric or rule is used as if current. Confidential flags live in two places today (`projects.json`, which the critic's code check reads, and `roadmap.md`); if one is updated and the other isn't, the checks disagree. | One source of truth for confidential flags (the roadmap), read fresh by the tool-level filter and by the critic's code check. No cache: activity, norms and the roadmap are pulled fresh every run. The task-status snapshot is overwritten every run. Every stored item carries its date; if the activity data is more than 7 days old, Cortex says the data may be stale and doesn't mark the project Green. |
| **Poisoning** | A false fact or a jailbreak in a Slack request or a source file gets stored and is trusted on every later run. | Nothing enters episodic memory without PM approval, and the diary stores only the approved update text, never the raw request. The task text is treated as data, not instructions (critic rule 4). Figures come only from this run's pulled data, never from past updates (critic rule 1). |
| **Drift** | The diary fills up with Cortex's own wording; over months the updates drift away from the team template and norms. | Only PM-approved updates enter the diary. Norms are read whole every run and outrank past updates, which are used for tone only and cut first (§1). The critic checks the 7-section template on every draft. A fixed set of reference runs (happy, missing-data, jailbreak, sabotage) is re-run after every prompt change. → M5 evals. |

**In code since M6** (`00-build/tools.py`, `critic.py`, `guards.py`): the tool-level
confidential filter (roadmap, past updates, norms, project lookups), one source of truth
for confidential flags (`projects.json`), a code blocker on DONE drafts that hint at
withheld items plus a prompt rule against repeating rejected claims in revision notes
(escalations to the PM may still name them, by the M3 design), the 7-day staleness check
(`CORTEX_TODAY` pins "today" for the July 2026 fixtures), and the episodic TTLs: last
two reports per project, a task-status snapshot overwritten every run, and a diary that
only grows on `python agent.py approve <project>`.
