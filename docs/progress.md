# Progress

Checkpoints 1, 1b and 2 are merged. Checkpoint 2b (writing) has an open pull request. Checkpoint 3 must not start before Peter has done the blind comparison. `features.json` holds the status of each goal check, and `docs/evidence/` holds the output behind it.

## Checkpoint 2b: writing

**Works, with tests**

- A scene plan before each reply and a check after it. Each can be switched off per model. If one fails, the turn goes on without it.
- Character profile, inner voice, and Help me write.
- The plan behind a reply shows only with spoilers on, and the server refuses to send it otherwise. A repaired reply shows what was changed.
- `scripts/compare.py` opens the blind comparison, and `--results` counts the answers.
- Chats from checkpoints 1, 1b and 2 open, play on, undo and branch.

**Measured on DeepSeek V4.1 Flash, medians of 8 replies each**

| | Without | With |
| --- | --- | --- |
| Plan: first word after | 1.2 s | 4.1 s |
| Plan: cost of a turn | $0.00014 | $0.00029 |
| Check: added after the last word | | 1.4 s |
| Check: added cost | | under $0.0001 |

The check caught 9 of 10 kinds of planted lines in each of two runs, and changed nothing in 32 ordinary replies. The rules were tuned on these same lines, so expect a little less in play.

**Still weak**

- Replies still contradict earlier turns now and then, with and without a plan. Recorded facts in checkpoint 3 address that.
- Plans sometimes state something the story never said, and sometimes add more events than a short move needs.
- Clever asides and comparisons are rarer and not gone.
- Samples are small, so the numbers are impressions.
- The check's code half knows English only. Gemma hasn't been tried.

## Checkpoint 2: story controls

**Works, with tests**

- Undo, redo, branches, edit, continue, new reply with or without a note, and versions. A property test plays hundreds of random sequences against a separate, simple model of the tree.
- Markup for actions, speech and reasons. Reasons reach only the narrator.
- Story settings before the start and at any time after: genres, tags, the world's own choices, control over the player's character, length, description and notes. They follow undo and branches.
- Write my part (now Help me write), talk outside the story, and word lookup. They get what the player has seen and nothing else, and never enter the story. Each can have its own model.
- Refusals are named and never saved. The fixed rule goes with every call and is checked in code.
- Light mode. The new browser test measures painted colors and fails on the old build.
- Chats from checkpoints 1 and 1b open, play on, undo and branch.

**Writing**

- The same 10 moves are in `docs/samples` in three unlabeled versions. `key.md` says which is which.
- Seen in single runs, so take them as impressions: moves with several parts are told in order, places are clear, characters act for their own reasons, and no status window appeared without a reason.
- Still weak: odd details that lead nowhere, too many comparisons, new minor people in most scenes, and small things that contradict earlier turns. Recorded facts in checkpoint 3 address the last one.

**Not done**

- Neither world has secrets. They are written in checkpoint 3, as `plan.md` section 9 describes.
- The code check for the fixed rule knows English only, and can't catch an age that is only implied or was stated many turns earlier.
- The Gemma model hasn't been tried with the new instructions.

## Checkpoint 1b: design pass

**Works, with tests**

- Pages for worlds, one world's details, chats, settings and the guide. Worlds and chats can be searched.
- A model per chat, with a default for new chats.
- Renaming, suggested names, and deleting a chat along with its logged text. Its cost stays in the total.
- Text size, interface size, story font, light or dark, and the sidebar are remembered.
- Drawn covers for worlds without one, and panels for status windows.
- At the bottom of a chat, the last line sits clear of the text box.
- Chats made by checkpoint 1 open, play on and can be deleted. The test uses real files made by that version, in `tests/fixtures/checkpoint-1`.

## Checkpoint 1: thin slice

- Start, send, stream, close, reopen, stop, retry and change a move. Two tabs can't overwrite each other.
- The monthly limit is checked before each call, at the call's worst-case price.
- The enforced rules: denied key file, key scan before commits, no network in tests, Stop hook, genre word scan, and the GitHub rule for main.
- Real model: two turns with DeepSeek V4.1 Flash on DeepInfra. First word on the page after 0.9 and 1.5 seconds, 2,350 tokens in, 430 out, $0.0003 in all. Two turns are too few for a reliable median. Gemma and GLM haven't been tried.

## For the next checkpoint

- Story file: `engine/story/schema.py` holds the migrations, and `engine/appdb.py` those of `app.db`. Add a new one and never edit an old one. Test it on the fixtures of checkpoints 1, 1b and 2, and make a fixture with this version first.
- A version copies its move (decision 48), so the ruling and the draw have to be copied too.
- `expected_turn` in the API is the ID of the current step, which can be a settings change and not a turn.
- `CharacterAdded` events hold notes only for the narrator. `view.py` has no field for them, and character cards must not add one.
- The loader, its checks and the leak test for `secrets.yaml` are ready. An earlier attempt to have the files written out of Peter's sight was stopped by a safety filter.
- Practice model: `[slow]`, `[drop]`, `[fail]`, `[empty]`, `[cut]` or `[refuse]` in a move causes that problem, and `[speak]` makes the reply speak for the player. "shorter" in a question outside the story gets a suggestion to accept.
- `scripts/play_moves.py` plays a list of moves on a real model, with its own database and spending limit.
- GLM-5.3 always reasons, so watch its time to the first word and its cost.
