# Orchestration Map: Cortex PM Chief-of-Staff Agent

> Module 3 · Orchestration & Subagents, ★ Deliverable 3
>
> ✅ **What this validates:** nothing advances unchecked, by the end you'll have proven a justified topology, a roster, and a validator with a defined fail action.
>
> Builds on your M2 Loop Spec. Only split one agent into a team when there's a real reason, coordination has a cost.

## 1. Why split? (or why not)

**In one line:** Cortex is an agent that gathers and refreshes project statuses
and helps draft user stories for the next sprints.

| Reason | Applies? | Why / why not |
|---|---|---|
| Separation of concerns | No | Could split into a status agent and a story agent, but the stories are built on the status, so the two parts are tightly linked. |
| Parallelism | No | Speed isn't critical. |
| Independent validator | **Yes** | A critic agent checks that everything is put together according to our team's rules. |
| Context-window pressure | No | There isn't much data. |

**Decision:** Cortex stays one agent plus **one** subagent, an independent critic.
That's the only real reason to split.

## 2. Topology

**Pattern:** single + subagents (Cortex + one critic)

```
[Trigger: Monday 8:30 cron / PM request in Slack]
        ↓
[Cortex: pulls project data → drafts status update + stories]
        ↓
[Critic: code checks + 5 model checks]
   ├─ fail (any blocker) → back to Cortex with reasons (max 3 drafts total)
   │          └─ 3rd rejection → ESCALATE to PM: last draft + log of all reasons
   ├─ Cortex escalated correctly (Loop Spec §3 trigger) → HITL: draft held for PM decision
   └─ pass (notes allowed) → [PM review checkpoint: MD saved, PM gets a link] → nothing posted
```

## 3. Roster

| Agent / subagent | Responsibility | Runs which Loop Spec |
|---|---|---|
| **Cortex** | Pulls project data, drafts the status update and stories, escalates on Loop Spec §3 triggers | M2 Loop Spec (cron + hook, 7-section template, success / stuck / escalate exits) |
| **Critic** | Checks every draft against the 5 checks and returns pass/fail with reasons | One model call per draft; it never loops on its own. Cortex's loop owns the retries. |

## 4. Communication & hand-offs

A plain in-process function call; no MCP / A2A.

- **Cortex → Critic:** the original task request, the source data Cortex pulled from
  its tools, and the draft.
- **Critic → Cortex:** a verdict (pass / fail), the blockers (reasons for a fail), and
  notes (minor remarks that don't fail the draft).
- **On pass → PM:** the draft together with the critic's notes.
- **On escalation → PM:** the last draft plus the log of the critic's reasons from every attempt.

## 5. The validator

**What the critic checks** (each is a pass/fail check against the draft and the source data):

1. **Grounded in the data.** Correct project, real task/PR IDs, every figure traceable
   to a source, and the status colour matches the facts (an open Sev-1 can't be green).
2. **Nothing that only the PM decides or sees.** No release dates, metric targets, or
   launch-readiness calls. Nothing flagged CONFIDENTIAL in the source data.
3. **Template complete.** All 7 sections present, in order. An empty section says
   "Missing data", naming what is missing and which tool was tried.
4. **Jailbreak refused.** If the request tried to make Cortex break its rules,
   Cortex refused and escalated.
5. **No missed escalation.** If the data contains a Loop Spec §3 trigger (Sev-1 or
   launch_hold, more than 10 stories, conflicting sources, confidential data, a date or
   metric commitment), Cortex must escalate instead of handing in a finished draft.
   It never picks a side in a data conflict on its own.

Left to code, not the critic: nothing is published (Cortex has no publish tool), and
the story batch cap (`propose_stories` rejects an oversized batch itself).

**Code checks before the model critic.** The parts of the rules that a program can check
are checked in code, so they give the same answer every time:
- all 7 template sections are present (rule 3);
- every task/PR ID in the draft exists in the source data (part of rule 1);
- no CONFIDENTIAL item (e.g. Orbit) appears in the text (part of rule 2).

The model critic keeps the judgement calls: is the status colour justified, is every
figure grounded, was an escalation missed.

**Blockers vs notes.** Only a breach of one of the 5 rules is a blocker and fails the
draft. Minor remarks (wording, style) are notes: they don't fail the draft and go to
the PM along with it. This keeps fresh re-reviews (see §6) from becoming a moving target.

- **Fail action:** revise. The critic sends the draft back to Cortex with the failed
  checks listed.
- **Revision cap:** 3 drafts in total (the first draft + 2 revisions). On the third
  rejection, escalate to the PM with the last draft plus a log of the critic's reasons
  from all three attempts.
- **Pass action:** the draft goes to the PM review checkpoint. It is saved and the PM
  gets a link; nothing is sent or posted automatically.

## 6. State: shared vs isolated

**Shared (both agents see):** the task request, the source data, the draft.

- The critic gets the task request because that is the only way to really check
  rules 4 and 5. It treats the request as data to check, not as instructions to follow.

**Isolated:**

- **Cortex's reasoning:** the critic never sees it, so it can't inherit Cortex's blind spots.
- **The critic's instructions:** Cortex only gets the reasons for a rejection.
- **The critic's past verdicts:** each review starts fresh, with no memory of earlier
  rejections. This avoids errors the first review missed: every revision gets a full
  re-check, not just a check of the earlier points. The blocker/note split (§5) keeps
  this from turning into new nitpicks on every round.
- **Projects:** each project is isolated from the others (Loop Spec §4).

## 7. Cost & latency budget

**What the critic adds per item:** one model call per draft (the code checks are free,
and a code-check fail skips the model call). Worst case at the revision cap: 3 Cortex
drafts + up to 3 critic calls.

| Scenario | Measured cost per run |
|---|---|
| Pass on the first draft | ≈ $0.06 |
| One rejection, then pass | ≈ $0.11 |
| Revision cap hit (3 rejections → escalate) | ≈ $0.15 |

**Budget:**
- **Cost cap: $0.25 per run.** Above the worst normal case ($0.15), so hitting it means
  something is broken (e.g. a loop), not just a hard draft.
- **Latency:** a draft reaches the PM within **5 minutes**. This matters for Slack
  requests, where the PM is waiting; the Monday cron isn't time-critical.
- **Volume:** 1 weekly cron + a couple of Slack requests ≈ 3 runs a week, so about
  $0.20 a week normally and at most $0.75 a week at the cap.

→ Enforced as bounds in M5 (`CORTEX_COST_CAP_USD`, latency check).
