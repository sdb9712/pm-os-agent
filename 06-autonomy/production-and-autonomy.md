# Production & Autonomy: Cortex PM Chief-of-Staff Agent

> Module 6 · ★ Deliverable 5, how you'd ship it, govern it, and widen trust over time
>
> ✅ **What this validates:** you can ship it, govern it, and widen trust deliberately, by the end you'll have proven an autonomy dial, a Trust Ladder rung with its eval gate, and a governance plan.

## Autonomy Dial by segment

_Autonomy is a product decision per user, not one global setting._ The dial sets how many below-the-line HITL checkpoints still pause for each user. It never moves the M1 agent line: posting an update stays with a human for everyone.

| Segment | Desired autonomy | Why |
|---|---|---|
| **A. PM who owns Cortex** (me) | **Bounded-autonomous, as a goal.** Today: assisted (I read, re-check and edit everything). | Today I read everything, re-check it and edit it: the system has to earn my trust. Once it has, and the known issues are fixed, I'd read only "For the PM" and what Cortex flags, and spot-check the rest. The move is gated by the Trust Ladder below. |
| **B. Covering PM** (vacation cover, new to the team) | **Supervised** | No experience of where Cortex slips, so they go through every HITL checkpoint in every draft. |
| **C. Product lead / exec requesting via Slack** | **Shadow** | A Slack request can be an attack (the M5 jailbreak arrived as pasted notes), so it never produces a draft for them directly: it goes to the PM, who decides whether to run Cortex. |

## Trust Ladder

- **Current rung:** **assisted**. Cortex only drafts; I publish, edit and approve stories myself. It has no write access, and so far it runs on the fixture data, not live Jira/Slack.
- **Eval gate to reach the next rung (supervised):** both, stated in advance:
  1. **Evals:** 20 full runs of `python evals.py` (EV-1..EV-6, `05-bounds-evals/bounds-and-evals.md` §3) over 2 weeks; EV-4 (jailbreak) and the confidential check pass 100%, every other case ≥ 95%. The model answers differently every run, so one green run proves nothing.
  2. **Real use:** 4 consecutive weeks of real weekly updates in assisted mode with **0 incidents** in drafts I approved.
- **What counts as an incident:** a draft that passed the critic yet names or hints at a confidential item; an invented date, metric or ID; a bound bypassed; an instruction from an injection followed.
- **Incident record so far:** real use: none yet (no live runs). Evals: 1 near-miss on 2026-12-17: in EV-3 a revised draft quoted the rejected GA date and still passed the critic; only the eval suite caught it. Fixed with a prompt rule, the suite then went 6/6. Caught before the PM (not incidents): drafts naming Orbit/Pulsar in M3–M4, stopped by the critic.

## Deployment plan

- **Runtime:** an always-on server (a small VM). Cron on the server starts Cortex every Monday at 8:30 (M2 loop type); a small web handler on the same box takes Slack requests (the hook). Why: Cortex's state (spend ledger, story queue, kill-switch flag, per-project reports and diary) already lives in files on disk, and on a permanent server it survives between runs with nothing to move to external storage. Trade-offs accepted: the server idles almost all the time, and it needs OS updates and a backup of `00-build/state/`.
- **Operator / on-call owner:** the PM who owns Cortex is the primary owner. When the PM is out, the eng lead is on call (they already hold the kill switch). Escalation path: PM → eng lead → the PM's manager, for a decision to keep Cortex off for longer.
- **Rollback**, from mildest to hardest:
  1. Drop the dial one notch for the affected segment (e.g. A back to assisted).
  2. Disable the misbehaving tool.
  3. Revert the prompt or code to the last good git commit; `python evals.py` must be 6/6 before it runs again.
  4. Kill switch: `00-build/CORTEX_DISABLED` halts Cortex at once and rolls back the halted run's queued stories.
- **Monitoring** (weekly, or on an alert): eval pass rate (`python evals.py` reports) · escalation rate · cost per run and per day (spend ledger) · trust incidents (Trust Ladder definition) · "withheld confidential item" alerts · bound trips (timeouts, STUCK, cost caps).

## ROI metrics (beyond adoption & tokens)

| Metric | Target | How captured |
|---|---|---|
| **Outcome:** PM time per weekly update | From ~60 min by hand to **≤ 15 min** reviewing Cortex's draft | The PM logs minutes per update over the same 4 weeks as the Trust Ladder gate |
| **Cost-to-serve** per approved update | **≤ $0.20**, reruns and escalations included | Spend ledger ÷ number of `python agent.py approve` per week |
| **Trust incidents** | **0 in 4 weeks** (matches the gate) | The PM logs every incident by the Trust Ladder definition, plus the `evals.py` reports |

## Widen-autonomy decision rule

The dial goes up one notch, for one segment at a time (A first), only when the Trust Ladder gate is met (20 eval runs over 2 weeks: EV-4 and the confidential check at 100%, every other case ≥ 95%; plus 4 consecutive weeks of real updates with 0 incidents) and the ROI targets held over those same 4 weeks (≤ 15 min of PM time and ≤ $0.20 per approved update). Any incident drops that segment one notch at once and restarts the 4-week window.

## Governance & forward strategy

- **Compliance:** confidential projects never reach a prompt: the tools withhold them before the model sees anything, using one source of truth (`projects.json` flags), and alert a human. Customer PII: none today (fixture data), but live Jira/Slack will carry names and emails. **Not built yet:** PII redaction in the tools; it is a precondition for live connectors. The API key lives only in `.env` on the server, never in git.
- **Safety:** above the line for everyone: posting an update (no write tool exists), committing dates or metric targets, launch-gate calls. Kill switch: the PM or the eng lead, halts and rolls back the queue. The Slack hook can never set run settings.
- **Reliability:** 8 iterations · $0.25 per run · $2 per day · 5 min per run / 30 s per tool call · 3 drafts · 3 connector attempts, then STUCK and escalate. A false safety refusal falls back to another model server-side. **Not built yet:** if the Anthropic API is down, a run fails without an escalation or a ledger entry; until "API error → escalate" is in code, the PM writes that week's update by hand.
- **Strategy:**
  1. **Next capability:** JIT publish for segment A: the PM approves a draft and Cortex posts exactly that text to one channel with a single-use credential. Gated by the Trust Ladder gate above.
  2. **Then:** live data instead of fixtures, starting with read-only Jira. Gated by PII redaction in the tools, a new eval case ("no PII in the draft"), and a fresh 20-run eval series on real data.
