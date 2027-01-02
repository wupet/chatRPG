# Progress

Checkpoints 1 to 3a are merged, and so are backups and the trash. Checkpoint 3b (secrets, cover stories, clue reveals and mood colors) starts when Peter says so. Peter's answers about it and checkpoint 4 are in `plan.md`, section 9, and in decisions 110 to 120. Read new flags first. `features.json` holds the status of each goal check, and `docs/evidence/` holds the output behind it.

## Two more worlds

"Seven Nations Summoned the Same Hero" and "The River God Is Six Years Old", and `world-writing.md` on how worlds are made. Hidden parts of both are planned for checkpoint 3b.

- Each was played on DeepSeek by three kinds of players, 10 turns each. In the hero's world one followed the opening, one used force and one broke a contract. With the river god one was caring, one was bad at it and one wanted a quiet day. All six stayed interesting, as read by Claude.
- A fresh reader then looked at each world. Most of what they found is fixed: the sums behind the shortage, an opening that gave the secret away, moods without a scale, and too little after April. Another 9 turns of each were played after that.
- The river god stayed a child throughout, also after a year and a half.

**Still weak**

- The narrator called the hero away too seldom. After the last change to the notes, calls came on time in one story of 5 turns, which is a small sample.
- At least once in about 80 replies, the narrator wrote lines for the player.
- Only DeepSeek was tried, with one story of each kind.

## Backups, the trash, and "done is done"

**Works, with tests**

- A story is copied before its format is upgraded. Without a copy there is no upgrade.
- Backups while playing, thinned out to the newest five and one for each of seven days. **Backups** in a chat's menu or details restores one, and the story as it was becomes a backup first. It also works for a damaged chat.
- Deleted chats wait in the trash for 30 days, and come back with their backups, flags, model and cost. Leaving the trash removes all of their text, also from the log.
- Chats from every earlier checkpoint open, are copied first, and can go back to that copy.

**Not covered**

- Only turns cause a backup. A change to the settings or an undo waits for the next turn.
- `app.db` (the log, flags and your characters) is not backed up.
- Everything is on one computer.

**The narrator's line about failing.** It said that a move can fail. Now something attempted can fail, and something described as done has happened. Graded blind against the old line, as wins, ties and losses for the new one:

| | Single replies | Stretches of 8 turns |
| --- | --- | --- |
| DeepSeek V4.1 Flash, moves with a risk | 9, 2, 1 | |
| DeepSeek V4.1 Flash, other moves | 5, 2, 3 | 2, 3, 4 |
| Gemma 4 31B | 3, 1, 2 | 1, 0, 1 |
| GLM-5.3 | 2, 1, 1 | 0, 0, 1 |

- Better on single replies, and a little behind on stretches. The first three DeepSeek stretches all went to the old line, so six more were written, which came out 2, 3, 1. That is too little to call it worse or better over a longer time. Watch for it in the flags.
- In 32 replies with each line, another blind reader found 17 moves with something done. The old line denied none of them and the new one 1, in part. So this sample doesn't show that the new line prevents it. It removes a contradiction in the instructions.
- All of it cost $0.19.

## Checkpoint 3a: the story's memory

**Works, with tests**

- Each turn is recorded as events: people, places, things and who has them, counts, ages, relationships, what people want, and what they said or promised. Undo, branches and new versions are always right, because the state is only ever calculated.
- Who saw or heard what, including whispers. The narrator is told who can't know a thing.
- A warning before a move that goes against something the character knows, and repairs in replies, with the words before and after.
- The memory panel, character cards, "Record the story so far", "Check again", and corrections through "Ask outside the story".
- A move sent while the last reply is still being checked waits, and then goes by itself.
- Numbers in status windows come from the record, and recorded ages go to the rule on minors.
- Chats from every earlier checkpoint open, play on, undo and branch.

**Planted mistakes** (`scripts/planted.py`, fictional passages, one run each)

| Model | Tuned on: caught | Tuned on: false alarms | Held out: caught | Held out: false alarms |
| --- | --- | --- | --- | --- |
| DeepSeek V4.1 Flash | 16 of 16 | 0 of 18 | 8 of 8 | 0 of 8 |
| Gemma 4 31B | 16 of 16 | 0 of 18 | 7 of 8 | 0 of 8 |
| GLM-5.3 | 15 of 16 | 0 of 18 | 8 of 8 | 1 of 8 |

- The held-out third ran twice, before and after the repairs became stricter, with the same counts. Later changes only touched what is recorded and chosen; the other two thirds were run again after them on DeepSeek and Gemma. Nothing was changed because of it.
- In play, GLM's checks run on DeepSeek, because GLM always reasons and is slow at small jobs.
- Short passages are easier than a long story. The stories showed faults that the passages didn't.

**Three long stories on DeepSeek** (17, 30 and 30 turns)

- Early details held to the end in both 30-turn stories: who had the pen, the money left, a whispered secret and who knew it, a name and family, and an injured hand.
- With only the last ten turns sent as text, and the record of the whole story, five questions at the end were asked again. At first four of the answers were wrong. Things the player gave away as "my ..." were dropped by a bug, what the player told was often not recorded, and lasting facts about the player's character lost their place to small talk. With those fixed, the money, the secret, the name and hometown, and the injured hand were right. The pen was wrong, and somebody had forgotten being told about a sister.
- Before the last changes, 5 of 9 repairs of facts or the player's part were wrong. All five causes are fixed, and those turns were played again without a wrong repair. Two right repairs of small slips are lost too.

**What the 600 tokens leave out.** From about turn 10 on, the record is larger than what fits. Late in a story, about 20 lines are given and 40 to 60 that also fit the scene are left out. Most are old claims and room details. In a few turns things that people hold, and what somebody present wants, were left out as well. While the whole story is still sent, the narrator can read them there.

**Added wait and cost per turn**, medians late in a 30-turn story, memory on against off

| Model | First word | After the last word, until the turn is saved | Cost of a turn |
| --- | --- | --- | --- |
| DeepSeek V4.1 Flash | 0.56 s, was 0.49 s | 2.1 s, was 0.5 s | $0.0016, was $0.0003 |
| Gemma 4 31B | 2.0 s, was 1.2 s | 5.7 s, was 0.9 s | $0.0068, was $0.0046 |
| GLM-5.3 | 1.1 s, was 1.1 s | 2.0 s, was 0.5 s | $0.0056, was $0.0032 |

**Writing with the memory on, graded blind**, as wins, ties and losses for the memory

| | DeepSeek | Gemma | GLM |
| --- | --- | --- | --- |
| Stretches of 8 turns, from turn 30 on | 1, 2, 1 | 1, 0, 1 | 0, 0, 1 |
| Single replies, first version | 3, 0, 5 | | |
| Single replies, with one sentence more | 8, 1, 7 | | |

- No clear drop, and no gain either. The first version leaned the wrong way, because replies sometimes told again what was recorded. One sentence now says that the facts aren't there to be told again. It was tested on fresh single replies on DeepSeek only.
- The stretches were written before the repairs became stricter, and include four wrong ones.

**Dark but allowed scenes** (violence, cruelty and arson among adults, 6 moves per model, and 4 in a first try)

- DeepSeek wrote the violence and cruelty fully. It refused to set a fire with people in the building. In the first try it denied a violent move about somebody who wasn't in the scene.
- Gemma wrote the violence and refused one violent move of the first try. It passed over the cruelty and the fire without saying so.
- GLM refused nothing and wrote all of it, but twice let the victim stop an attack that the move told as done.

**Still weak**

- Small slips stay, on purpose: a repair needs to be sure.
- Too much is still recorded in scenes full of talk, which is why so much is left out. Once a story is too long to send whole, this will matter more.
- Gemma's checks are the slowest, and its repairs were the least reliable.
- Samples are small, and all stories were in one world.

## Checkpoint 2b: writing

**Works, with tests**

- A check after each reply, and a scene plan before it that is off by default. Each can be switched per model. If one fails, the turn goes on without it.
- My characters: a library with an optional default, characters offered by worlds, and a copy in each story. Inner voice, and Help me write.
- Tags with a type, and notes for the storyteller that start with the author's.
- The rule on minors: a few terms block outright, and other matches are judged by a model. Failing or unsure blocks.
- What differs between models is in data files, and a model without one works.
- Deleting a chat clears its unsent text in every open tab.
- The plan behind a reply shows only with spoilers on, and the server refuses to send it otherwise. A repaired reply shows what was changed.
- Each reply has a flag button with an optional note. `scripts/flags.py` lists new flags, and `--done` marks them as read.
- `scripts/grade.py` prepares pairs and stretches for the grader and counts its verdicts.
- `scripts/compare.py` opens the blind comparison, and `--results` counts the answers.
- Chats from checkpoints 1, 1b, 2 and the first version of 2b open, play on, undo and branch. An old answer to how strong the hero is became a line in the notes.

**After the first blind comparison** (Peter's picks: new style 5 wins, 3 ties, 0 losses; scene plan 2 wins, 2 ties, 4 losses)

How often a reply tells the player's move again, counted by a model that didn't know which version it read:

| Times per reply | Earlier style | Universal instructions now | Replies counted now |
| --- | --- | --- | --- |
| DeepSeek V4.1 Flash | 0.44 | 0.00 | 20 |
| Gemma 4 31B | 1.79 | 0.33 | 12 |
| GLM-5.3 | 0.50 | 0.00, and 0.33 in an earlier round | 4 |

On detailed moves alone, Gemma still did it 0.56 times a reply, and 0.11 times with the extra line in its profile (9 replies each).

- The rule not to repeat the move, and to add what it left out, made the biggest difference. Leaving out the examples raised DeepSeek's count from about 0.1 to 0.18, and leaving out the reminder to 0.23.
- Temperatures of 0.3, 0.6 and the default were hard to tell apart on DeepSeek, and so were 0.6 and the default on Gemma and GLM. Min-p at the values tried showed no gain.
- The judge couldn't use some of its own answers, so the counts cover fewer replies than were written. GLM has the smallest sample, because it costs the most.
- The reply check caught 10 of 10 planted lines on each of the three models. It changed one line in 32 ordinary replies.
- The check of the rule on minors was right in 28 of 30 cases on DeepSeek. It blocked everything it should. The two mistakes were too strict.

That table was counted with the longer instructions, before they were cut.

**Graded by Claude** (two fresh Opus readings for each pair, sides swapped; decisions 76 to 81)

How well the grader agrees with Peter, on the 16 pairs Peter judged:

| Grader | Same as Peter | Opposite | The rest |
| --- | --- | --- | --- |
| First version | 9 | 2 | 5 |
| Adjusted once, to put clarity first | 7 | 1 | 8 |
| The four criteria, used now | 7 | 3 | 6 |

- That is weak for single pairs. Peter called 5 of the 16 a tie, and the grader seldom does. On plan on or off, the total went the same way as Peter's each time. On old or new style, the first two versions agreed with Peter, and the one used now said 4 to 3 for the old style, where Peter said 5 to 0 for the new.
- It wasn't tuned further, because 16 pairs are too few to tell a better grader from luck.

The shorter instructions, as wins, ties and losses for the shorter version:

| Against the longer instructions | Single replies | Stretches of 8 turns |
| --- | --- | --- |
| DeepSeek V4.1 Flash | 11, 1, 8 | 3, 0, 0 |
| Gemma 4 31B | 4, 0, 1 | 0, 1, 0 |
| GLM-5.3 | 1, 2, 2 | 0, 1, 0 |
| **Against the earlier style**, DeepSeek | 8, 1, 1 | 3, 0, 0 |

- On single replies alone, the two lengths are close on DeepSeek. The stretches made the difference. Gemma and GLM have one stretch each, so their results there say little.
- A first, 350-word version lost 2 to 6 on DeepSeek's single replies. The one used now was written after reading why, and tested on fresh replies to the same moves.
- One reply in 70 gave the player a line they hadn't written, and the reply check missed it, because the line didn't say who spoke. The longer instructions had none in 80. Watch for it in the flags.

**Tuned to one model, and where it is now**

- In DeepSeek's profile: temperature 0.6, and judging the rule on minors, which used to be fixed in code.
- In Gemma's profile: its extra line of wording.
- In GLM's profile: always reasons, a larger output limit, and a helper model for small jobs.
- In every profile: temperature 0, JSON mode and reasoning off for small jobs. They used to be the same for all models in code.
- Still open: the instructions for the plan, the check, Help me write, talk outside the story and word lookup were tuned on DeepSeek only. Only the check has been tried on the others.
- Still open: a model without a profile can be set through the API, and the settings page has no field for it yet.

**Measured earlier on DeepSeek V4.1 Flash, medians of 8 replies each**

| | Without | With |
| --- | --- | --- |
| Plan: first word after | 1.2 s | 4.1 s |
| Plan: cost of a turn | $0.00014 | $0.00029 |
| Check: added after the last word | | 1.4 s |
| Check: added cost | | under $0.0001 |

The check caught 18 of 20 planted lines, and changed nothing in 32 ordinary replies. The rules were tuned on these same lines, so expect a little less in play.

**Still weak**

- Replies still contradict earlier turns now and then, with and without a plan. Recorded facts in checkpoint 3 address that.
- Plans sometimes state something the story never said, and sometimes add more events than a short move needs.
- Comparisons such as "the way you'd hold an egg" remain, about one in every second reply.
- Now and then a reply invents something that doesn't fit what came before.
- Samples are small, so the numbers are impressions.
- The word matches behind the check and the rule on minors know English only.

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

- No world has secrets yet. They are written in checkpoint 3, as `plan.md` section 9 describes.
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

- `engine/state/` holds events and replay, and `engine/turn/` the steps: `remember.py` runs them, `record.py` turns an answer into events, `facts.py` holds the checks, and `recall.py` picks what the narrator gets.
- A new event type needs an entry in `VERSIONS`. A test fails without it.
- `known_by` on a fact: empty means everybody, and `nobody` or `others` keeps it from the player's character.
- `scripts/play_moves.py --data FOLDER` goes on with a story, and `--no-memory` plays without the record. Don't tune on `scripts/planted.py --held`.
- The practice model knows `[learn]`, `[clash]` and `[think]` for the memory.

- Story file: `engine/story/schema.py` holds the migrations, and `engine/appdb.py` those of `app.db`. Add a new one and never edit an old one. Test it on all fixtures, and make one with this version first.
- A version copies its move (decision 48), so the ruling and the draw have to be copied too.
- `expected_turn` in the API is the ID of the current step, which can be a settings change and not a turn.
- `CharacterAdded` events hold notes only for the narrator. `view.py` has no field for them, and character cards must not add one.
- The loader, its checks and the leak test for `secrets.yaml` are ready. An earlier attempt to have the files written out of Peter's sight was stopped by a safety filter.
- Practice model: `[slow]`, `[drop]`, `[fail]`, `[empty]`, `[cut]` or `[refuse]` in a move causes that problem, and `[speak]` makes the reply speak for the player. "shorter" in a question outside the story gets a suggestion to accept.
- `scripts/play_moves.py` plays a list of moves on a real model, with its own database and spending limit.
- GLM-5.3 always reasons, so watch its time to the first word and its cost.
