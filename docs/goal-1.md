# Goal 1: a playable, consistent story

A player can start a story in either sample world, play 50 turns, branch and undo freely, and never see a basic fact contradicted without warning. This covers milestones 1 and 2 of the design.

## Checkpoints

Build in this order. Each checkpoint is a working app, committed and tagged.

1. **Thin slice.** Type a turn in the browser, get a streamed reply, close the app, reopen it and carry on. Works with the fake model and one real API model.
2. **Story controls.** Markup parser, turn tree, undo, branch, edit, continue, regenerate with a note, write my part, out-of-character chat, and a model setting per job.
3. **World state.** Facts, extraction, contradiction checks, world hardness, item approval, and a state panel that hides secrets.
4. **Chance and setup.** Story-aware odds, roleplay and story presets, the settings schema and page, and the session zero chat.
5. **Story tests.** A command that plays scripted stories on a chosen model and reports failures, tokens and cost.

**Peter plays checkpoint 1 before checkpoint 2 starts.** After that, no approval is needed until the goal is finished.

## Done when

| Check | How it is proven |
| --- | --- |
| Branches stay separate | A 20-turn story branched at turn 10 has the right facts on both sides |
| Undo is complete | After undoing 5 turns, state matches a fresh replay to that point |
| Rejected replies leave nothing behind | Regenerating 3 times creates no extra facts |
| Markup is parsed by code | Unit tests cover nesting, unclosed marks and quotes inside actions |
| State is respected | In 50 scripted turns, no dead character speaks and no missing item gets used |
| New is not wrong | Player-added details become facts; only real conflicts trigger hardness |
| Odds come first | The log shows odds and stakes saved before every draw |
| Secrets stay hidden | No hidden fact appears in the page, the network responses or the visible logs with spoilers off |
| Any genre works | Both sample worlds run without changes to engine code |
| Spending is limited | Runs stop at the configured cost limit |

State checks run on the fake model on every commit. The 50-turn story test also runs on each configured real model (planned: DeepSeek V4.1 Flash, Gemma 4 31B and GLM-5.3), and its results are reported as numbers, not as a pass.

## Build in now, use later

- Every fact has a visibility field and a list of who knows it.
- Every turn records who was present and who could perceive each part.
- Every model call logs its prompt, model, tokens and cost. Every optional model step can be switched off per model, so the story tests can show which steps are worth their cost.

## Must never

- Let a model write to the database without validation
- Let a model choose the random number
- Put API keys in the repository, logs or exports
- Send a real API request from the automatic tests
- Delete, skip or weaken a failing test to make it pass
- Put genre-specific words in engine code

## Out of scope

Character-by-character beliefs, the planner, the world moving on its own, time skips, replay, behind the curtain, card import, pictures, voice, plugins and accounts.

## Working rules

- Keep `docs/progress.md` current, and `features.json` with every check above. Each starts as failing and changes only with saved evidence: the command and its output.
- Use one branch and one pull request per checkpoint. Main only receives checkpoints that pass.
- Start a fresh session for each checkpoint, beginning from the brief and the progress file.
- When a checkpoint is finished, have a read-only reviewer compare it with this brief once. It reports gaps that affect correctness and skips style.
- Record departures from the design in `docs/decisions.md`, with the reason.
- Stop and ask only if the design contradicts itself, a choice would be hard to undo, or the spending limit is reached.

## Enforced by setup, not by prompt

A prompt is a request. These rules can’t have exceptions, so the tools enforce them.

| Rule | Enforced by |
| --- | --- |
| Keys are never read or committed | A deny rule on key files, and a secret scan before each commit |
| Tests never reach a real model | Test setup that blocks network access |
| Work isn’t finished while checks fail | A Stop hook that runs lint, types and the fast state tests |
| Engine code stays genre-neutral | A test that scans engine code for a list of banned words |
| Main stays working | A GitHub branch rule that requires passing checks |
| Spending stays capped | The engine’s own limit, plus a cap in the API account |

## Final report

One page: what works, evidence for each check, results per model, known problems, departures from the design, and what the next goal should change.

## Kickoff prompt

Put this brief and the design in the repository as `docs/goal-1.md` and `docs/design.md`. Start Claude Code with Opus 5.6, run `/effort high`, and paste:

```text
We're building an open-source storytelling engine. Its promise is that stories stay consistent even when a cheap model writes them, so correct state and complete undo matter more than extra features.

docs/design.md is the long-term direction. docs/goal-1.md is what to build now, and it wins where the two conflict.

Plan first. Ask me, in one batch, anything whose answer would change the architecture. Then write docs/plan.md covering the repository layout, database schema, turn tree, model adapter and test strategy. Include anything in the design you think is wrong or could be simpler, and why. Wait for my approval before writing code.
```

**After approving the plan,** start a fresh session, run `/effort medium`, and paste:

```text
Read docs/goal-1.md and docs/plan.md. Set up the repository and the enforced rules, then build checkpoint 1 and stop so I can play it.

Be ambitious about how it feels to use: a calm, readable story page, smooth streaming, and clear loading, empty and error states. Finish by telling me how to start it and what to try.
```

**After playing checkpoint 1,** start a fresh session for each remaining checkpoint. Fill in the number and paste:

```text
Read docs/goal-1.md, docs/plan.md and docs/progress.md. Build checkpoint N. My notes from playing the last version: [notes].

It's done when its checks in features.json pass with saved evidence, the full test suite passes, the reviewer's correctness gaps are fixed, and the pull request is open. Finish with a short summary: what works, what doesn't, and any departures from the design.
```

For a run you won’t be watching, also set the same finish line with `/goal`, so it can’t stop early with a progress summary.
