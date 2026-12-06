# Loop Spec: Cortex PM Chief-of-Staff Agent

> Module 2 · Loop Engineering, ★ Deliverable 2
>
> ✅ **What this validates:** the agent knows when to run and when to stop, by the end you'll have proven a one-page Loop Spec with a trigger, a definition of "done," and explicit stop conditions.
>
> Your one-page blueprint for how the work you handed to the agent (M1) actually *runs*.
> An agent is just a prompt that fires itself, this spec says when it fires, what "done" means, and what it needs to do the job. Living document; refine as the course progresses.

## 1. Trigger & loop type

**Chosen type:** cron (primary) + hook (secondary)

- **Cron, every Monday at 8:30.** Regular reporting: a weekly status update so the
  project's movement is always in front of me, without anyone having to ask.
- **Hook, a PM request in Slack.** For urgent, important requests from the PM that
  can't be predicted in advance.

**Ruled out:**
- **Heartbeat:** there's no need to watch statuses constantly. A single closed story
  rarely changes the project's status much; we need to look at the bigger picture,
  sprint by sprint.
- **Goal:** a goal loop describes how a run works until a validator confirms the
  result, not what starts it. Cortex already has a critic for that, but it is started
  by time (cron) or by an event (hook).

**Dedupe (idempotency):** before starting, Cortex checks its last two runs.
- **Same request within 1 hour:** treated as a duplicate. Cortex flags it to the PM
  and does not draft a second update.
- **Same request after more than 1 hour:** Cortex compares task statuses with the
  last run. If nothing has changed, it replies that this update was already
  assembled and asks the PM whether to assemble it again. If statuses have changed,
  it runs as normal.

## 2. Goal / definition of done

A run is done when Cortex has assembled a Markdown file, saved it to the output
folder, and sent the PM a link to it. The file contains: project status, metric
trends, risks and blockers, next steps, proposed stories for the next sprint, a list
of what Cortex reviewed, and the status of each task. If some data is missing, the
file says so. Nothing is posted anywhere; the update waits for PM review.

## 3. Stop conditions

| Condition | What it looks like | What happens |
|---|---|---|
| **Success** | The independent critic agent confirms the output fully matches the template and every section is filled in, or explicitly marked as missing data. | Save the MD file, send the PM a link, stop. Nothing is posted. |
| **Stuck / give up** | A key connector doesn't respond after 3 attempts; or the same step fails 3 times in a row (e.g. Cortex can't set the project flag/status, or can't write a user story); or the run hits its per-run credit limit. | Halt, log what failed, hand the PM the last draft marked as held. |
| **Escalate to human** | Reputational risk or a decision that belongs to the PM: confidential information shows up; data conflicts and Cortex can't tell which source is right (e.g. one source says a metric grew 80%, another 20%); the draft commits to a date or a metric target; a Sev-1 or launch_hold is open; more than 10 stories are proposed. | HITL checkpoint (from agent-line-map): stop before marking the update done, flag the reason at the top of the draft, and wait for the PM's decision. |

## 4. State

Cortex remembers, per project:
- **The last two runs in full:** the last two generated reports (also used for the
  dedupe check in §1).
- **Task statuses:** the status of every task that was in an active phase at the
  time of the last run.
- **A project diary:** one running file per project that is enriched with each new
  status as the project moves forward. Cortex appends to it only after the PM has
  approved the update, so a rejected draft never becomes part of the history.

**Scope:** each project has its own folder. Information from one project never
flows into another, so data doesn't get mixed and confidential items don't leak.
Each run starts a fresh conversation; only the state above carries over.

## 5. The five things a loop can lean on

| Component | For Cortex |
|---|---|
| **Work tree** (isolated workspace per run, a git worktree) | Not needed yet, because runs happen one at a time, the dedupe check in §1 already stops a cron and a hook run from colliding, and Cortex writes to shared files (the diary) only after PM approval. Revisit when Cortex runs several projects in parallel. |
| **Skills** (reusable capabilities) | Status-update template · writing user stories · setting the project zone (green / yellow / red) · duplicate check · updating the project diary after PM approval. |
| **Plugins / connectors** (tools & access) | Plan, none wired yet (Cortex currently reads mock data from `00-build/fixtures/`): Jira, Gmail, Confluence, Slack, Granola. |
| **Subagents** (independent check when the loop can't grade itself) | The critic agent independently validates every draft; enough for now. Details → M3 orchestration-map.md. |
| **State tracking** | Per-project folder: the last two reports, active task statuses, and the project diary (see §4). |

> Context plan (M4) and the hand-off to bounds & evals (M5) come in later modules, you'll add them to their own deliverables then, not here.

## Link to live loop

[`00-build/agent.py`](../00-build/agent.py) (loop, stop conditions) · [`00-build/prompts.py`](../00-build/prompts.py) (template, escalation triggers, critic checks)
