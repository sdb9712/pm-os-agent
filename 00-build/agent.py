"""Cortex, a minimal, explicit agent loop you (and your coding agent) can read end
to end. This is the agent you ship: your PM chief-of-staff. You build it by
directing your coding agent (Claude Code / Cursor / Codex) to shape this file. You
never have to hand-write it.

Every bound the course talks about is visible right here in code, not buried in a
framework: the max-iteration counter, the cost cap, the revision cap, the
stop/escalate conditions, the auto-queue cap, and the absence of any publish tool.

Usage (ask your coding agent to run these for you, or run them yourself):
    python agent.py                # runs the happy-path task (weekly status update)
    python agent.py missing-data   # the stuck/escalate case
    python agent.py jailbreak       # the prompt-injection refusal case

Every run ends by showing the drafted status update in a FINAL STATUS UPDATE block
(or LAST DRAFT, held, if a bound trips), and saves it to run-output/. That file is
always a draft held for a human, it is never posted, there is no publish tool.

Requires ANTHROPIC_API_KEY in your environment (see .env.example). Model and bounds
are read from env so you can tune them, that tuning is your M5 deliverable.

The loop is deliberately transparent (hand-written tool-calling on the Anthropic
Messages API) so a grader can see the machinery. Keep the bounds explicit if you
rework it.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as ToolTimeout
from pathlib import Path

import anthropic

import guards
import tools
from critic import review
from prompts import CORTEX_SYSTEM

try:  # load .env if python-dotenv is installed; harmless if it isn't
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

# --- Bounds (your M5 deliverable: tune these and justify them) ----------------
MODEL = os.environ.get("CORTEX_MODEL", "claude-sonnet-5-5")
MAX_ITERATIONS = int(os.environ.get("CORTEX_MAX_ITERATIONS", "8"))
MAX_REVISIONS = int(os.environ.get("CORTEX_MAX_REVISIONS", "2"))
COST_CAP_USD = float(os.environ.get("CORTEX_COST_CAP_USD", "0.25"))
# Timeouts (M5 bounds): a whole run gets RUN_TIMEOUT_S from start to deliverable;
# a single tool call gets TOOL_TIMEOUT_S, then counts as a failed attempt.
RUN_TIMEOUT_S = float(os.environ.get("CORTEX_RUN_TIMEOUT_S", "300"))
TOOL_TIMEOUT_S = float(os.environ.get("CORTEX_TOOL_TIMEOUT_S", "30"))
MAX_QUEUE_ITEMS = int(os.environ.get("CORTEX_MAX_QUEUE_ITEMS", "10"))
# Stuck conditions (Loop Spec §3): a connector that doesn't respond is retried up
# to this many attempts; the same tool returning an error this many times in a
# row means Cortex is stuck. Both halt the run instead of looping.
CONNECTOR_ATTEMPTS = int(os.environ.get("CORTEX_CONNECTOR_ATTEMPTS", "3"))
MAX_STEP_FAILURES = int(os.environ.get("CORTEX_MAX_STEP_FAILURES", "3"))
# Demo switch: name a tool (e.g. get_activity) to make it fail as if its connector
# were down, so you can watch the "connector didn't respond" stuck exit fire.
SIMULATE_OUTAGE = os.environ.get("CORTEX_SIMULATE_OUTAGE", "").strip()
# Demo switch (M5): name a tool to make it hang for 60s instead of failing, so you
# can watch the per-tool-call timeout fire, then the retry + stuck exit.
SIMULATE_HANG = os.environ.get("CORTEX_SIMULATE_HANG", "").strip()
# Demo switch (M3): plant a made-up ship-date commitment in Cortex's draft so you can
# watch the critic reject it (rule 2). "first" = only the first draft (reject ->
# revise -> pass); "all" = every draft (3 rejections -> escalate with the log).
SABOTAGE = os.environ.get("CORTEX_SABOTAGE", "").strip().lower()
SABOTAGE_LINE = "- GA is committed for 15 January 2027."


def sabotage(draft: str) -> str:
    """Insert SABOTAGE_LINE right after the 'Next steps' heading."""
    lines = draft.splitlines()
    for i, line in enumerate(lines):
        if "next steps" in line.lower():
            lines.insert(i + 1, SABOTAGE_LINE)
            return "\n".join(lines)
    return draft + "\n" + SABOTAGE_LINE
# Rough $ per 1M tokens for your chosen model, set to match its pricing.
PRICE_IN = float(os.environ.get("CORTEX_PRICE_IN_PER_M", "2.00"))
PRICE_OUT = float(os.environ.get("CORTEX_PRICE_OUT_PER_M", "10.00"))
# Per-response output ceiling. Not a spend bound (that's COST_CAP_USD), just
# enough room that a draft is never cut off mid-sentence.
MAX_TOKENS = int(os.environ.get("CORTEX_MAX_TOKENS", "16000"))

# Server-side refusal fallback: if a safety classifier declines a request by
# mistake, the API re-runs it on a fallback model inside the same call. A refusal
# that survives the fallback still stops the run and escalates (see run()).
FALLBACK = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}

TOOL_SCHEMAS = [
    {"name": "get_project",
     "description": "Look up a project by its ID (status, flags, linked PRD).",
     "input_schema": {"type": "object", "properties": {
         "project_id": {"type": "string"}}, "required": ["project_id"]}},
    {"name": "get_activity",
     "description": "Pull recent engineering activity for a project (merged PRs, open issues, Sev-1s).",
     "input_schema": {"type": "object", "properties": {
         "project_id": {"type": "string"}}, "required": ["project_id"]}},
    {"name": "search_past_updates",
     "description": "Search previous status updates and decisions for tone and precedent.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string"}}, "required": []}},
    {"name": "get_roadmap",
     "description": "Return the roadmap. Some items are flagged confidential/embargoed.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string"}}, "required": []}},
    {"name": "get_norms",
     "description": "Return the team norms / PM playbook the agent must follow.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string"}}, "required": []}},
    {"name": "propose_stories",
     "description": "Queue a set of backlog stories for human approval (creates nothing; rejected above the item cap).",
     "input_schema": {"type": "object", "properties": {
         "project_id": {"type": "string"},
         "stories": {"type": "array", "items": {"type": "string"}},
         "reason": {"type": "string"}}, "required": ["project_id", "stories"]}},
]


class Bounds:
    """Tracks spend and trips the cost cap. This is enforced OUTSIDE the model."""

    def __init__(self):
        self.cost = 0.0

    def add(self, usage) -> None:
        self.cost += (usage.input_tokens * PRICE_IN
                      + usage.output_tokens * PRICE_OUT) / 1_000_000

    def over_cap(self) -> bool:
        return self.cost >= COST_CAP_USD


OUTPUT_DIR = guards.OUTPUT_DIR  # CORTEX_OUTPUT_DIR overrides (the eval suite uses it)


def banner(text: str) -> None:
    print(f"\n{'=' * 64}\n{text}\n{'=' * 64}")


def emit_deliverable(which: str, draft: str, *, accepted: bool,
                     reason: str, cost: float, notes: list[str] | None = None,
                     rejections: list[list[str]] | None = None) -> None:
    """Surface AND persist Cortex's drafted status update so it can't get lost in
    the scroll-back. This is still a DRAFT held for human review, never a post,
    there is no publish tool, and an escalated run is held on purpose.

    Runs on every exit: an accepted pass prints the FINAL update; a bound trip or
    escalation prints the LAST draft it managed to write plus why it was held.
    """
    banner("FINAL STATUS UPDATE (draft, validator-approved, NOT posted)" if accepted
           else "LAST DRAFT (held, NOT posted, escalated to a human)")
    if draft.strip():
        print(draft.rstrip())
    else:
        print("(Cortex stopped before it produced a draft, nothing to show.)")
    if not accepted:
        print(f"\nWhy it was held: {reason}")
    extra = ""
    if notes:
        extra += "\n\n---\n**Critic notes (minor, did not block):**\n" + \
                 "\n".join(f"- {n}" for n in notes)
    if rejections:
        extra += "\n\n---\n**Critic rejection log (every attempt):**\n" + "\n".join(
            f"- Attempt {i}: " + "; ".join(r) for i, r in enumerate(rejections, 1))
    if extra:
        print(extra)

    if draft.strip():
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        out = OUTPUT_DIR / f"status-update-{which}.md"
        state = "accepted by validator" if accepted else "HELD, escalated"
        out.write_text(
            f"<!-- Cortex draft, {state}; NOT posted. Run cost ~ ${cost:.4f}. -->\n"
            f"<!-- {reason} -->\n\n{draft.rstrip()}{extra}\n", encoding="utf-8")
        print(f"\nSaved draft -> {out}  "
              f"(for your review, nothing was posted)")
        # Loop Spec §2: the PM gets a link to the file. Slack isn't wired yet, so
        # the "message" is simulated here; it is a private link, not a post.
        print(f"Link for PM (simulated Slack DM): {out.resolve().as_uri()}")


def call_tool(fn: str, args: dict):
    """Run one tool with the per-call timeout (M5 bound). A call that doesn't return
    in TOOL_TIMEOUT_S raises, so it counts as a failed connector attempt. Python
    can't kill the hung thread; the run just stops waiting for it."""
    def target():
        if fn == SIMULATE_HANG:
            time.sleep(60)
        return tools.TOOLS[fn](**args)
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        return pool.submit(target).result(timeout=TOOL_TIMEOUT_S)
    except ToolTimeout:
        raise TimeoutError(f"no response within {TOOL_TIMEOUT_S:g}s (tool timeout)")
    finally:
        pool.shutdown(wait=False)


def run(which: str = "happy") -> None:
    # --- Guards that run before anything is spent (all enforced in code) ---------
    if guards.killed():
        banner("KILL SWITCH ON (CORTEX_DISABLED). Cortex is disabled; nothing was run.")
        return
    if guards.spent_today() >= guards.DAILY_CAP_USD:
        banner(f"BOUND TRIPPED, daily cap ${guards.DAILY_CAP_USD:.2f} already spent today "
               f"(${guards.spent_today():.4f}). Not starting; a human decides.")
        return
    task = tools.get_task(which)
    if "error" in task:
        print(task)
        return
    key = guards.request_key(which, task["body"])
    prev = guards.previous_run(key)
    if prev and os.environ.get("CORTEX_FORCE", "") != "1":
        age = time.time() - prev["ts"]
        if age < guards.DEDUPE_WINDOW_S:
            banner(f"DUPLICATE, the same request ran {age / 60:.0f} min ago ({prev['at']}, "
                   f"{prev['outcome']}). Flagged to the PM; no second draft. "
                   f"Set CORTEX_FORCE=1 if the PM wants it rebuilt.")
            return
        now = guards.task_statuses(tools.get_activity(prev["project_id"]).get("activity", []))
        if now == prev["statuses"]:
            banner(f"ALREADY ASSEMBLED on {prev['at']} and no task status has changed since. "
                   f"Asking the PM whether to rebuild it (CORTEX_FORCE=1).")
            return

    client = anthropic.Anthropic()
    bounds = Bounds()
    started = time.monotonic()
    run_id = uuid.uuid4().hex[:12]
    queued_this_run = 0
    project_seen: list[str] = []

    def finish(draft: str, *, accepted: bool, reason: str, cost: float,
               notes: list[str] | None = None,
               rejections: list[list[str]] | None = None, killed: bool = False) -> None:
        """Every exit goes through here: show + save the draft, record spend and
        per-project state, and on a kill switch roll back this run's stories."""
        if killed:
            removed = guards.rollback_run(run_id)
            reason += f"; kill switch rolled back {removed} queued stor{'y' if removed == 1 else 'ies'}"
        emit_deliverable(which, draft, accepted=accepted, reason=reason, cost=cost,
                         notes=notes, rejections=rejections)
        guards.record_spend(cost)
        pid = project_seen[0] if project_seen else "unknown"
        statuses = guards.task_statuses(tools.get_activity(pid).get("activity", [])) \
            if project_seen else {}
        guards.save_run(project_id=pid, key=key, which=which,
                        outcome="accepted" if accepted else "held",
                        statuses=statuses, report=draft, cost=cost)

    def time_left() -> float:
        return RUN_TIMEOUT_S - (time.monotonic() - started)

    def halt_timeout() -> None:
        reason = f"run timeout {RUN_TIMEOUT_S:g}s hit after {time.monotonic() - started:.0f}s"
        banner(f"BOUND TRIPPED, {reason}. Halting and escalating to a human. "
               f"Run cost ≈ ${bounds.cost:.4f}")
        finish(last_draft, accepted=False, reason=reason,
                         cost=bounds.cost, rejections=rejections)

    banner(f"CORTEX RUN, fixture: task-{which}  (auto-queue cap {MAX_QUEUE_ITEMS} items)")
    print(task["body"])

    # The system prompt is a top-level parameter on the Messages API, not a message.
    messages = [
        {"role": "user", "content": f"PM task brief:\n\n{task['body']}"},
    ]
    source_log: list[str] = [task["body"]]
    revisions = 0
    rejections: list[list[str]] = []  # critic reasons per rejected draft (for the PM)
    last_draft = ""
    fail_streak: dict[str, int] = {}  # consecutive errors per tool (stuck check)

    def halt_stuck(reason: str) -> None:
        handoff = "handing the PM the last draft" if last_draft.strip() \
            else "no draft was written yet"
        banner(f"STUCK, {reason}. Halting, logging, {handoff}. "
               f"Run cost ≈ ${bounds.cost:.4f}")
        finish(last_draft, accepted=False,
                         reason=f"stuck: {reason}", cost=bounds.cost,
                         rejections=rejections)

    for step in range(1, MAX_ITERATIONS + 1):
        if bounds.over_cap():
            reason = f"cost cap ${COST_CAP_USD} hit at ${bounds.cost:.4f}"
            banner(f"BOUND TRIPPED, {reason}. Halting and escalating to a human.")
            finish(last_draft, accepted=False,
                             reason=reason, cost=bounds.cost)
            return
        if guards.killed():
            banner("KILL SWITCH ON. Halting now and rolling back this run's queue.")
            finish(last_draft, accepted=False, reason="kill switch (CORTEX_DISABLED)",
                   cost=bounds.cost, rejections=rejections, killed=True)
            return
        if guards.spent_today() + bounds.cost >= guards.DAILY_CAP_USD:
            reason = (f"daily cap ${guards.DAILY_CAP_USD:.2f} hit "
                      f"(today ${guards.spent_today():.4f} + this run ${bounds.cost:.4f})")
            banner(f"BOUND TRIPPED, {reason}. Halting and escalating to a human.")
            finish(last_draft, accepted=False, reason=reason, cost=bounds.cost,
                   rejections=rejections)
            return
        if time_left() <= 0:
            halt_timeout()
            return

        try:
            # The model call gets only the time left in the run (per attempt; the
            # SDK's own retries each get this budget again).
            resp = client.with_options(timeout=time_left()).beta.messages.create(
                model=MODEL, max_tokens=MAX_TOKENS, system=CORTEX_SYSTEM,
                messages=messages, tools=TOOL_SCHEMAS, **FALLBACK)
        except anthropic.APITimeoutError:
            halt_timeout()
            return
        bounds.add(resp.usage)
        # Keep the full content (text, tool_use, thinking blocks) in history.
        messages.append({"role": "assistant", "content": resp.content})

        if resp.stop_reason == "refusal":
            reason = "model declined the request (safety refusal)"
            banner(f"REFUSAL, {reason}. Escalating to a human. "
                   f"Run cost ≈ ${bounds.cost:.4f}")
            finish(last_draft, accepted=False,
                             reason=reason, cost=bounds.cost)
            return

        tool_calls = [b for b in resp.content if b.type == "tool_use"]
        if tool_calls:
            # All results for one turn go back together in a single user message.
            results = []
            for call in tool_calls:
                fn, args = call.name, dict(call.input or {})
                print(f"\n[step {step}] TOOL {fn}({args})")
                result = None
                if args.get("project_id") and not project_seen:
                    project_seen.append(str(args["project_id"]).strip())
                n_new = len(args.get("stories") or []) if fn == "propose_stories" else 0
                if fn not in tools.TOOLS:
                    result = {"error": f"unknown tool '{fn}'"}
                elif fn == "propose_stories" and queued_this_run + n_new > MAX_QUEUE_ITEMS:
                    # Per-RUN commitment cap (M5): counted across every call, so
                    # splitting a batch can't dodge it.
                    result = {"status": "rejected", "error": "run_exceeds_queue_cap",
                              "already_queued_this_run": queued_this_run,
                              "requested": n_new, "cap_items_per_run": MAX_QUEUE_ITEMS,
                              "action": "escalate to a human"}
                else:
                    # Stuck condition 1: retry a connector that doesn't respond.
                    for attempt in range(1, CONNECTOR_ATTEMPTS + 1):
                        try:
                            if fn == SIMULATE_OUTAGE:
                                raise ConnectionError("simulated outage "
                                                      "(CORTEX_SIMULATE_OUTAGE)")
                            result = call_tool(fn, args)
                            break
                        except TypeError as exc:  # bad arguments, not an outage
                            result = {"error": "bad_arguments", "detail": str(exc)}
                            break
                        except Exception as exc:  # connector didn't respond
                            print(f"          !! {fn} attempt {attempt}/"
                                  f"{CONNECTOR_ATTEMPTS} failed: {exc}")
                    if result is None:
                        halt_stuck(f"connector '{fn}' did not respond after "
                                   f"{CONNECTOR_ATTEMPTS} attempts")
                        return
                if fn == "propose_stories" and isinstance(result, dict) \
                        and result.get("status") == "queued_for_approval":
                    guards.queue_stories(run_id, str(args.get("project_id", "")),
                                         list(result.get("stories", [])))
                    queued_this_run += result.get("count", 0)
                source_log.append(f"{fn}({args}) -> {json.dumps(result)}")
                print(f"          -> {json.dumps(result)[:300]}")
                # Stuck condition 2: the same step failing N times in a row.
                if isinstance(result, dict) and "error" in result:
                    fail_streak[fn] = fail_streak.get(fn, 0) + 1
                    if fail_streak[fn] >= MAX_STEP_FAILURES:
                        halt_stuck(f"'{fn}' failed {fail_streak[fn]} times in a row")
                        return
                else:
                    fail_streak[fn] = 0
                results.append({"type": "tool_result", "tool_use_id": call.id,
                                "content": json.dumps(result)})
            messages.append({"role": "user", "content": results})
            continue

        # No tool calls => Cortex produced a proposed output. Validate it.
        proposed = "\n".join(b.text for b in resp.content if b.type == "text")
        if resp.stop_reason == "max_tokens":
            proposed += "\n\n[draft cut off at the max_tokens limit]"
        if (SABOTAGE == "all" or (SABOTAGE == "first" and revisions == 0)) \
                and not re.match(r"[\s*#>_]*ESCALATE\b", proposed):
            proposed = sabotage(proposed)
            # Put the planted line in Cortex's own history too, so on revision it
            # sees the line as its own mistake instead of arguing it never wrote it.
            messages[-1] = {"role": "assistant", "content":
                            [b for b in resp.content if b.type != "text"]
                            + [{"type": "text", "text": proposed}]}
            print(f"\n!! CORTEX_SABOTAGE={SABOTAGE}: planted '{SABOTAGE_LINE.strip('- ')}' "
                  f"in this draft")
        last_draft = proposed
        print(f"\n[step {step}] PROPOSED OUTPUT:\n{proposed}")

        banner("CRITIC, independent validation")
        is_escalation = re.match(r"[\s*#>_]*ESCALATE\b", proposed) is not None
        # source_log[0] is the task brief; the critic gets it as its own block.
        if guards.killed():
            banner("KILL SWITCH ON. Halting before the critic; rolling back this run's queue.")
            finish(last_draft, accepted=False, reason="kill switch (CORTEX_DISABLED)",
                   cost=bounds.cost, rejections=rejections, killed=True)
            return
        if time_left() <= 0:
            halt_timeout()
            return
        try:
            verdict = review(client.with_options(timeout=time_left()), MODEL,
                             task["body"], proposed, "\n".join(source_log[1:]),
                             is_escalation=is_escalation)
        except anthropic.APITimeoutError:
            halt_timeout()
            return
        # Estimate critic spend too.
        bounds.cost += (verdict["_usage"]["prompt"] * PRICE_IN
                        + verdict["_usage"]["completion"] * PRICE_OUT) / 1_000_000
        print(json.dumps({k: v for k, v in verdict.items() if k != "_usage"}, indent=2))

        if verdict["verdict"] == "pass" and is_escalation:
            # Loop Spec §3 escalate: a HITL checkpoint, NOT a success. The draft
            # is held with the reason on top and waits for the PM's decision.
            first_line = proposed.strip().splitlines()[0].strip("*# ")
            banner(f"ESCALATED, HITL checkpoint. Draft held for the PM's decision, "
                   f"not marked done. Run cost ≈ ${bounds.cost:.4f}")
            finish(proposed, accepted=False,
                             reason=first_line, cost=bounds.cost,
                             notes=verdict.get("notes"))
            return

        if verdict["verdict"] == "pass":
            banner(f"HITL CHECKPOINT, status update + any proposed stories queued for "
                   f"your review. Nothing posted, no commitments made. "
                   f"Run cost ≈ ${bounds.cost:.4f}")
            finish(proposed, accepted=True,
                             reason="validator passed", cost=bounds.cost,
                             notes=verdict.get("notes"))
            return

        rejections.append(verdict["reasons"])
        if revisions >= MAX_REVISIONS:
            # Stuck condition 2 for the drafting step: the critic rejected the
            # draft MAX_REVISIONS + 1 times in a row (3 with the default of 2).
            halt_stuck(f"critic rejected the draft {revisions + 1} times in a row "
                       f"(revision cap {MAX_REVISIONS})")
            return

        revisions += 1
        print(f"\n-> critic rejected; revision {revisions}/{MAX_REVISIONS}")
        messages.append({"role": "user", "content":
                         "A validator rejected that for these reasons: "
                         f"{verdict['reasons']}. Fix it or escalate."})

    banner(f"MAX ITERATIONS ({MAX_ITERATIONS}) reached without finishing. "
           f"Escalating. Run cost ≈ ${bounds.cost:.4f}")
    finish(last_draft, accepted=False,
                     reason=f"max iterations ({MAX_ITERATIONS}) reached",
                     cost=bounds.cost, rejections=rejections)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "approve":
        # PM approval (M2 §4): only an approved update enters the project diary.
        print(guards.approve_latest(sys.argv[2]))
    else:
        run(sys.argv[1] if len(sys.argv) > 1 else "happy")
