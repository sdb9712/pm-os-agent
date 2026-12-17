# Build Insights: Cortex PM Chief-of-Staff Agent

> Module 6 · ★ Deliverable 4, what you learned building it
>
> ✅ **What this validates:** you can reflect on what building it taught you, by the end you'll have proven the friction, the learning, and the aha that changes how you'd design your next agent.

## Friction

- M1 felt confusing and long: scoring every action on reversibility, blast radius and measurability up front was hard.
- Cortex kept hinting at confidential projects in its explanations ("I left out two confidential items") without naming them. Prompt rules didn't cure it; only filtering them out in the tools did.
- Many bounds lived only on paper for a long time. The M5 reviewer was right: a bound that isn't in the code isn't a bound yet.

## Learning

1. A bound only works when code holds it: a counter, a budget, a missing tool. Telling the model "don't" is not enough.
2. The surest way to prevent a leak is that the model never sees the secret. Then it has nothing to hint at.
3. An agent has to be checked with a series of runs, not one. The model answers differently every time, so one green run proves nothing.

## Aha moment

The very first run of the eval suite caught what the critic had missed: a revised draft quoted the rejected GA date and still passed review. Evals aren't a formality; they find real holes.

## What you'd do differently

- Build the bounds in code together with the design, instead of deferring them.
- Write the evals from the first module, before the prompts.
- Filter confidential data at the tool level from the start.
