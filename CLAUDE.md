# Working on this project

Start with `docs/progress.md`, then `docs/plan.md`. `docs/decisions.md` wins where they differ.

## Privacy

- This repository is public. Peter's chats, comparison pairs, verdicts and flags stay on this computer: never in a commit, pull request, screenshot or test.
- Never reveal a world's secrets, clues or solutions. Peter plays all of them.

## Writing changes

- Peter judges by playing. Don't ask for blind comparisons unless Peter requests one.
- **Grade many things, instruct few.** `scripts/grading.md` is for the grader: never copy its criteria or faults into the narrator's instructions. Prefer one plain principle over several narrow rules. Add a rule only for a repeated problem, and only when testing shows that it helps.
- **Grade every change to the writing** before it is done, with single replies and with stretches of about 8 turns. Use one run each, unedited:
  1. `uv run python scripts/grade.py split SET OUT` writes two packets with the sides swapped.
  2. Give each packet to its own fresh Opus subagent. Tell it only to read its packet and where to write its verdict, never what changed or which side is which.
  3. `uv run python scripts/grade.py join SET OUT`. If the two verdicts disagree, the pair is a tie.
- Trust the total over a set, not a single pair. The grader often differs from Peter on close ones. Don't tune it until it only fits pairs that Peter already judged.
- A change becomes a universal instruction only if it helps overall and clearly hurts none of the three test models. Otherwise it goes in that model's file in `engine/models/known/`.
- **Read new flags at the start of each checkpoint:** `uv run python scripts/flags.py`, then `--done`. Look for patterns.

## Checks

`uv run python scripts/check.py --full` runs everything. It takes about two minutes.
