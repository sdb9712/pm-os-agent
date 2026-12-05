# Agent Line Map: Cortex PM Chief-of-Staff Agent

> Module 1 · The Agent Line
>
> ✅ **What this validates:** every risky action has a clear owner, by the end you'll have proven an above/below-the-line map with HITL checkpoints, scored on reversibility, blast radius, and measurability.

## The workflow, decision by decision

List every discrete decision or action in your agent's workflow, then score each one and place it **above** the line (a human owns it) or **below** (the agent owns it). Borderline calls get an HITL checkpoint.

| Decision / action | Reversibility (H/M/L) | Blast radius (H/M/L) | Measurability (H/M/L) | Above / Below | HITL? |
|---|---|---|---|---|---|
| Pull project state + recent activity | H | L | H | Below | no |
| Decide relevant context | H | L* | M | Below | required: Cortex lists what it used and what it left out; PM reviews both |
| Draft the weekly leadership status update | H | L | H | Below | no |
| Decide tone / commitment level | H | M | M | Below | required: every commitment (date, metric) is flagged for PM approval |
| Flag at-risk / escalation | H | M | H | Below | required: Cortex adds a Sev-1 / launch_hold summary so the PM can check the flags |
| Choose what to escalate | H | M | M | Below | required: open questions for the PM in a separate block |
| Propose next sprint's stories from the PRD (within cap) | H | L | H | Below | no |
| Post an update / approve a company-wide one | L | H | H | Above | n/a: human-only, Cortex has no publish tool |

\* Blast radius is Low only with a confidential filter: items marked CONFIDENTIAL are withheld from Cortex at the tool level and a human gets an alert to decide whether they can be used.

## Agent anatomy (sketch)

- **Model:** Claude Sonnet 5.5 for every step; no frontier-model escalation yet, revisit once M5 evals show where it falls short.
- **Tools:** project + activity lookup (read) · past-update search · roadmap · team norms · story proposal (capped at 10, queue only) · no publish / create / merge tools.
- **Memory:** persists between runs: roadmap, past updates, decision log, team norms. Each run starts with a fresh conversation, so nothing from a previous run's reasoning carries over.
- **Loop:** _placeholder, defined in M2 loop-spec.md_
- **Bounds:** _placeholder, defined in M5 bounds-and-evals.md_
- **Evals:** _placeholder, defined in M5 bounds-and-evals.md_

## The golden rule, applied

1. **Pull project state + recent activity** sits below the line because it's easy to reverse (we can check what the model pulled and add missing inputs), has a low blast radius (it's internal project status, nothing changes in the world), and is easy to verify (we can always check the statuses ourselves), deciding factor: blast radius.
2. **Decide relevant context** sits below the line with HITL because it's easy to reverse and has a low blast radius once confidential items are filtered at the tool level, but it's only medium to verify: what Cortex used is visible, what it silently left out is not, deciding factor: measurability.
3. **Draft the weekly leadership status update** sits below the line because a draft is easy to fix, has a low blast radius (writing a draft harms nothing), and is easy to verify (every claim traces to a cited source), deciding factor: blast radius.
4. **Decide tone / commitment level** sits below the line with HITL because, while the draft is easy to reverse, a confidently written commitment is easy to rubber-stamp and sets leadership plans in motion (medium blast radius), and Cortex has no team-capacity data to ground it (medium measurability), deciding factor: blast radius.
5. **Flag at-risk / escalation** sits below the line with HITL because a flag is easy to add or remove and the rule is objectively checkable (open Sev-1 or launch_hold), but a missed flag is invisible in the draft and delays the human response to a real customer-facing problem, deciding factor: blast radius.
6. **Choose what to escalate** sits below the line with HITL because escalations are easy to rephrase, but the worst error is silent: a decision Cortex makes on its own instead of escalating doesn't show up in the draft, and "what needs a human" is a judgment, not a rule, deciding factor: measurability.
7. **Propose next sprint's stories from the PRD (within cap)** sits below the line because stories are only queued (nothing is created), the 10-story cap is enforced in code and sprint planning is a second human check (low blast radius), and each story traces to a PRD item, deciding factor: blast radius.
8. **Post an update / approve a company-wide one** sits above the line because once it's sent it can't be taken back, it has a high blast radius (leadership plans on it, commitments become public, a leak reaches everyone), and although it's easy to verify afterwards, by then it's too late, deciding factor: reversibility.

## Hardest call

My hardest call was **Flag at-risk / escalation**. My first instinct was to put it fully below the line: it's just a draft, so what could go wrong, and I'd still look at every project, just the flagged ones first. What changed my mind is that Cortex's draft is my window into the projects. If it misses a Sev-1 and writes "Green", the draft looks fine and I have no reason to dig further. A wrong flag is visible in the text; a missing one isn't. The deciding axis was **blast radius**: a missed Sev-1 delays the human response to a real customer-facing problem. So it became an HITL checkpoint: Cortex sets the flags and adds a Sev-1 / launch_hold summary so I can check them against the data.
