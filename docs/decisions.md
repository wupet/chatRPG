# Decisions

Departures from the original design, with the reason for each. Add new ones at the end with the next number. `plan.md` has the details.

## Approved December 30, 2026

### State and undo

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 1 | Events are the only record. State is calculated by replaying them. | Separate tables for facts, beliefs, secrets and settings beside an events table | Two copies of the truth can disagree, and undo would have to fix both |
| 2 | Code checks tracked state (who can act, places, items, counts). A model checks all other details. | One kind of fact with subject, relation and value | Cheap models name the same relation in different ways, so code can't compare free-form facts reliably |
| 3 | A turn is saved at once. Replaced replies stay as versions until the next turn is saved, then are deleted with their events. | Rejected versions never reach the database | Closing the app must not lose a reply, and regenerating by accident shouldn't either. Unchosen versions never affect state, but rows for them do exist until the next turn. |
| 4 | Changing an older turn creates a branch, presented as one action | Not specified | History that never changes keeps undo exact |
| 5 | No stored snapshots. Recent states are kept in memory. | A snapshot every 25 turns | Replaying 499 turns took about 0.1 seconds |
| 6 | "Check again" adds its events in an edit node at the current turn. Later turns win. | Not specified | Saved nodes never change |
| 7 | Prompts, costs and app settings live in `app.db`. Story settings are events. | Everything in one file per story | The monthly limit spans stories, shared files shouldn't carry prompt logs, and undo shouldn't change your model or spoiler level |

### Truth and secrets

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 8 | Dialogue is a claim, whoever says it. Only narration and accepted player details become facts. Code rejects facts and conflicts that point to dialogue. | Stated for input only | Otherwise a lie gets "repaired", which breaks lying characters and can expose a secret |
| 9 | A step that sees secrets returns only IDs | Not specified | A step that can't write text can't leak |
| 10 | Goal 1 has a reveal step using clues written in the world pack. Code checks each clue and its conditions, and a failed call means no clue. | Clues only from the planner, in goal 2 | Makes the mystery world playable in goal 1 |
| 11 | With spoilers off, nothing shows that something is hidden | A covered placeholder at every level | A placeholder reveals that a secret exists |
| 12 | The model judging the move picks who hears a whisper, and code checks the choice | Code decides from the markup | It needs language understanding |

### Checking and repairs

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 13 | Replies stream first. A bad passage is then replaced with a plain "revised" mark that gives no reason. | Repair the text quietly | The player may have already read it, and a reason could hint at a secret |
| 14 | If repair fails, recorded state wins. Later prompts replace the wrong passage with the correct fact, or leave it out if the fact is hidden. | Not specified | Otherwise the narrator reads its own mistake back as truth |
| 15 | Hard rules ask, then obey. An impossible action can still fail in the story. | "Hard rules can refuse" in the modes table | The design said both |
| 16 | Judging the odds and checking the input are one call | Two jobs | Saves a call per turn. Splits again if cheap models do it badly. |

### Chance

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 17 | The near-miss band is the smallest of 10, the odds, and half the chance of failing | Always 10 | At 95% nothing could fail, and 5% became 15% |
| 18 | Regenerating keeps the draw. Story mode also offers an explicit reroll, which roleplay mode hides. | Not specified | Regenerating shouldn't be a hidden reroll |
| 19 | A shift or skipped draw must name a visible fact or earlier turn. Softened stakes need a reason. All are saved and covered. | "It must be earned", as a request to the model | Code can enforce it. The chapter goal and tension level arrive in goal 2. |

### Models and spending

| # | Decision | Why |
| --- | --- | --- |
| 20 | OpenRouter, using only hosts on its zero-data-retention list. Hosts are pinned and logged for story tests. | One key and one cap, private prompts, comparable results |
| 21 | GLM-5.3 runs at fp8 on `sail-research/us`. The other two use `deepinfra/fp8`. | GLM is the quality ceiling, so precision matters more than using one company for all three |
| 22 | A small planted-error set runs on all three models in checkpoint 3, and Peter sees the results before checkpoint 4 | The approach depends on cheap models noticing errors, so test that early |
| 23 | Median time to the first word is reported per model, and flagged over 5 seconds | Steps before the narrator could make the app feel slow |

### Left out of goal 1

24. Elapsed story time, relationships as numbers, and memory search. At 50 turns, recent text and recorded facts should be enough.

## Made while building checkpoint 1

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 25 | GLM-5.3 runs with low reasoning and a 4,000-token output limit | "Reasoning is off at first" | OpenRouter lists reasoning as mandatory for it, with maximum effort as the default. It will cost more and start more slowly than planned. |
| 26 | Every request sends a price ceiling, and the spending limit reserves the ceiling | Reserving the pinned host's price | Normal play can fall back to another host, which may charge more |
| 27 | A call that was refused before any model started (no connection, or a 4xx answer) counts as $0 | Worst case for every call without a cost | Nothing was generated. Dropped streams and server errors still count at the worst case. |
| 28 | A reply runs in the background on the server, and the page follows it | Not specified | Reloading or closing the tab doesn't lose a paid reply |
| 29 | Browser tests live in `web/e2e`, not `tests/ui` | Plan section 2 | They need the packages installed in `web` |
| 30 | `structured()` on the model adapter arrives with the first step that needs it | Plan section 6 | Nothing in checkpoint 1 would use or test it |

## Made in the checkpoint 1b design pass

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 31 | The interface follows chat apps: a sidebar, moves as bubbles on the right, story text in the main column. Chosen by Peter from three mockups. | Moves as notes in the margin | The next step has to be obvious without instructions |
| 32 | Every color, type size and space has one name in `web/src/tokens.css`. A test rejects colors anywhere else and checks contrast in light and dark. | Values in each style | Moods can later change the story colors without touching components |
| 33 | Neutral greys with one blue accent. Story text is Source Serif 4, or the interface font Figtree if the player prefers sans serif. | Literata, Hanken Grotesk and warm colors | Peter's choice |
| 34 | The model belongs to a chat and is stored in `app.db`. Existing chats kept the model that was in use. | One model for everything | Undo must not change it, and a chat may suit a certain model |
| 35 | Deleting a chat empties its logged prompts and replies and keeps tokens, cost and model. The file is set aside first, so a crash is finished at the next start. | Not specified | Nothing said in a deleted chat should remain, and spending must stay accurate |
| 36 | Text size, interface size, font, colors and the sidebar are stored in the browser | App settings in `app.db` | They suit a screen, not a person, and must apply before anything loads |
| 37 | A chat is named from a list in its world, written to match the opening scene | Every chat named after its world | Chats in one world were impossible to tell apart, and this costs no model call |
| 38 | A paragraph with every line in square brackets shows as a panel | Not specified | Works for any genre and needs no engine change |
| 39 | A world without a cover gets a drawn one. The genre picks the motif, and the name picks colors and layout. A pack can name a motif. | Not specified | Worlds must look different from each other without an image |
| 40 | Cover images are served with a policy that blocks scripts | Not specified | An SVG from someone else's world could contain code |
| 41 | The isekai world replaces the fantasy world. Chats started in the old one still open. | The Drowned Bell | Peter's choice. A chat holds its own copy of its world. |
| 42 | A world's secrets are never shown in messages, commits, pull requests or screenshots. The leak test uses a planted marker. | Not specified | Peter wants to play both worlds |

## Made while building checkpoint 2

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 43 | Who controls the player's character is a story setting: strict, expand what I wrote (default) or free | The narrator chose | Peter found the story acting and speaking for the character |
| 44 | Genres, tags and a world's choices are data with a plain meaning each, sent to the narrator as a nudge. A chat keeps its own copy, and the player can change any of it. | Tags shown to the player and never sent to the narrator | In checkpoint 1b, tags and the world's tone had no effect on the writing |
| 45 | Important characters have a voice, wants, opinions and an attitude. The narrator gets them, and the page and the other jobs never do. | One line about each | They only reacted. The notes would also spoil a character. |
| 46 | Code tells the narrator when a move is only a few words of speech, so that the answer is short | A fixed length | Models answered one line of talk with a full scene, whatever the instructions said |
| 47 | Settings stay as they are now when a reply is written again or a version is chosen. Only undo brings back older ones. | Edits belong to the version they were made after | Asking for shorter replies and then a new reply would have undone the wish |
| 48 | A new version gets its own copy of the move, which holds its note | Versions share one move | Each version can have a different note or text. Checkpoint 3 must copy the ruling, and checkpoint 4 the draw. |
| 49 | Undone settings alone don't make a branch when something else follows | Everything undone is kept | A branch without a turn of its own would only confuse |
| 50 | The helper outside the story can only suggest story settings. Editing facts from there waits for checkpoint 3. | It can edit facts and steer the story | There are no recorded facts to edit yet. "Notes for the narrator" covers steering. |
| 51 | A refusal is recognized by code and held back before any of it shows. Models are also asked to answer with one fixed word when they decline. | The refusal was the reply | It must never become story text |
| 52 | The fixed rule is sent with every call and checked by code in what the player writes, in settings and in replies. The code check knows English only. | Not specified | It is the last line of defense, not the first. In other languages the instruction and the models' own limits remain. |
| 53 | The build targets browsers that know `light-dark()` | The bundler's default targets | The bundler replaced it with variables that follow only the computer's setting, so choosing Light did nothing. The old test read the stored setting, and the screenshots switched the whole browser. The new test measures the painted colors for each setting on a dark and a light computer. |
| 54 | The three writing samples are one run each, unedited, in random order, with the key in its own file | Not specified | Peter judges them blind |

## Made while building checkpoint 2b

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 55 | A cheap call plans each scene before it is written: the thread, what changes, what people want, what the player needs to know. The open threads go on to the next plan. | The narrator decided while writing | The model writes without reasoning first, so nothing chose what a scene was about |
| 56 | The narrator's instructions no longer ask for a new hook in most replies. Clarity and existing threads come first. | Every reply opens something new | It was the main cause of new people and loose ends |
| 57 | A plan or check that fails or takes over 20 seconds is skipped, and the reply is saved without it | Not specified | Help with the writing must never cost the player a turn |
| 58 | The check may only change sentences about what "you" do, and code refuses a change that would remove someone else's words. A missed line is better than a wrong repair. | The model's findings were applied | In a first trial on 32 replies, most of its repairs were wrong |
| 59 | A repaired reply shows what was changed, before and after | The plain **revised** mark | These repairs hold no hidden facts. Repairs of facts in checkpoint 3 keep the plain mark. |
| 60 | A plan is stored with its turn, and the server sends it only while spoilers are on | Not specified | It can give away what people want |
| 61 | GLM's replies are planned and checked by DeepSeek unless the player chooses otherwise | The chat's model does every job | GLM always reasons, which makes small jobs slow and dear |
| 62 | Blind comparisons live in the player's data folder, with the key in a file that the page never sends | Samples in `docs/samples` | They use real chats, and this repository is public |

## Made after the first blind comparison

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 63 | Replies no longer tell the player's move again. They add what it left out, or go on from after it. The setting for control over the character is gone. | Decision 43 | Peter's notes. In our samples this rule made the biggest difference. The narrator still never decides or speaks for the player, and the check stays. |
| 64 | The scene plan is off by default for every model, and its code stays. It gets another try when tracked facts and threads exist. | Decision 55 | In Peter's blind comparison it won 2, tied 2 and lost 4 |
| 65 | Three layers: universal rules, optional help and model profiles. No model names in engine logic, and a model without a profile works with safe defaults. | A profile per model, in code | The engine must not become tuned to one model by accident. The rule for what may become universal is in `design.md`. |
| 66 | DeepSeek writes at temperature 0.6. Gemma and GLM use their own defaults. Small jobs run at temperature 0 for all three. Min-p isn't used. | The app sent no sampling settings | Lower temperatures changed little, and 0.6 did no harm on DeepSeek. Min-p showed no gain, one of DeepSeek's two hosts doesn't support it, and neither does GLM's. |
| 67 | Gemma gets one extra line of wording about how to begin a reply | Not specified | It helped only Gemma, so it is in that profile, with the numbers |
| 68 | A short reminder right before the newest move says what to do, and two short example exchanges show it | Instructions at the start only | Models follow what is close to the end, and copy what they are shown. Each helped a little. |
| 69 | Both openings are rewritten as examples of the wanted style. A world's voice notes hold no sample lines. | Openings written to impress | Models copy an opening's style and length, and repeated sample lines word for word |
| 70 | The player's characters live in `app.db`, and a story copies one in. A character has a name, a description and abilities too. | A profile in each story | Peter wants to reuse them, and the narrator must know who the player is |
| 71 | How overpowered the hero is comes from the character, world facts and notes. Existing answers became a line in that chat's notes. | A choice in the isekai world | Peter's choice. The choice system stays, because the mystery world uses it for how much the story points out. |
| 72 | Notes for the storyteller start with the author's notes. The player's own lines win over them, and both win over tags. | A separate author's note | One place for everything a setting doesn't cover |
| 73 | Word matches no longer block by themselves, except a few unmistakable terms. A model judges who the sexual content involves, and anything but a clear yes blocks. | Decision 52 | Words alone blocked four ordinary scenes. Replies are held back until they are judged, and blocked text isn't logged. |
| 74 | The rule on minors is judged by the chat's model if its profile says that it was tested at this, and otherwise by one that was. The practice model can't judge, so it blocks. | Not specified | A check that can't run must not let anything through |
| 75 | Send waits while an undo or another change is on its way | Not specified | A move sent in that moment was refused, and the page blamed another tab |

## Made when grading moved to Claude

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 76 | Claude grades changes to the writing, and Peter judges by playing. No more blind comparisons unless Peter asks. | Blind comparisons by Peter | Peter's choice |
| 77 | Each pair goes to two fresh Opus agents with the sides swapped. They don't know what changed. Two different verdicts make a tie. | Not specified | An agent that knows the change, or prefers the first reply, would spoil the result |
| 78 | The question is which version makes the player want another turn. Clear, responsive and true to the story are a floor. Above it, the more interesting version wins, judged by what that story tries to be. Faults explain a verdict and aren't counted. | A list of faults | Peter's choice. Safe and bland isn't a win. |
| 79 | Stretches of about 8 turns are graded too, with the same intentions for the player on both sides | Single replies only | Pacing, payoff and repetition only show over time |
| 80 | Grade many things, but instruct few. Prefer one plain principle over several narrow rules, and add a rule only for a repeated problem when testing shows that it helps. | A rule for each complaint | Peter's choice. Long lists of rules made the writing stiff. |
| 81 | The narrator's instructions are 389 words instead of 962, for all models. The rule on minors and the rule against deciding for the player stay as they were. | The longer instructions | Graded better overall, and hurt none of the three models clearly. A 350-word version lost on single replies, because scenes ended with nobody wanting anything, so one principle came back. Numbers are in `progress.md`. |
| 82 | A flag is saved in `app.db` with the reply's place, its version and the version of the instructions. It is deleted with its chat. | Not specified | A flag says nothing in the story, so it doesn't belong in the story file, which can be exported |
| 83 | The version of the instructions is a short hash of the files that shape the writing | A number raised by hand | Nobody can forget to raise it |

## Made for the story's memory (checkpoint 3a)

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 84 | Checkpoint 3 is split. 3a is the memory: facts, claims, who knows what, checks, the panel and the cards. 3b is secrets, clue reveals and mood colors. | One checkpoint 3 | Peter's choice |
| 85 | The player's move is compared with the record while the narrator already writes. The reply isn't shown until the comparison is done. | A referee before the narrator | It saves most of the wait. A warned move costs one unused reply. |
| 86 | Who saw or heard what is saved as events, like everything else | The `perceptions` table | Undo, branches and versions then cover it without code of its own |
| 87 | A repair shows the words before and after, and never why. All repairs look alike. | A plain "revised" mark | Peter can judge a repair, and nothing hints at something hidden |
| 88 | World rules (loose, firm, hard) are a story setting now. Firm is the default. | Presets in checkpoint 4 | The warnings need it |
| 89 | A world can mark facts that the player's character doesn't know. A clash with one never warns, whatever the spoiler setting. The narrator gets the fact and is told not to reveal it. | Not specified | A warning would give it away |
| 90 | Any sign that somebody is under 18 counts for the rule on minors, also when it is only said. A higher age recorded later doesn't lift it, and unsure blocks. | Ages as plain facts | Peter's choice |
| 91 | Chats from before the memory have a button, "Record the story so far", which shows the estimated cost first. A turn whose recording failed is saved, with "Check again". | An edit node and `turn_verified` | One way for both. A late event says which turn it belongs to, and newer turns win. |
| 92 | What people say is saved as claims, and the narrator gets it as claims. That somebody promised something is a fact. | Claims only as a guard against lies | Names, plans and personal details mostly come up in talk |
| 93 | When the story shows that two cards are one person, they merge from that turn on. Until then nothing hints at it. | Not specified | Peter's choice |
| 94 | A warning needs a second look by the model that agrees. Without an answer the move goes ahead. | One check | Being stopped for nothing spoils the game |
| 95 | A reply is changed only if two looks agree, and code has the last word. Code never lets a model do sums, and leaves a number alone if the move names one. What somebody says is never repaired as if it were the player's. Old places and doings don't count against where people are now. | Repair every reported clash | In tests, 5 of 9 repairs were wrong before this. A wrong fix is worse than a small slip. |
| 96 | The narrator gets at most about 600 tokens of recorded things, picked by who is there, what the move mentions, the place, what is recent, and what the player told the people who are there | Everything | More would cost more, and bury what matters |

## Made for backups, and for what comes next (January 2, 2027)

Decisions 97 to 100 are built. The others are Peter's choices for later checkpoints.

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 97 | A story is copied before its format is upgraded. If the copy fails, the story isn't upgraded or opened. | Not specified | An upgrade can't be taken back any other way |
| 98 | While a story is played, it is backed up after a turn, at most every ten minutes. The newest five stay, one for each of the last seven days it was played, and three each from before upgrades and restores. Restoring saves the present story first. | Copying the file by hand | It covers a mistake a few minutes ago and one from last week, without growing forever |
| 99 | A deleted chat goes to the trash for 30 days, and can be restored or removed from there. Its logged prompts and replies, flags and backups go when it leaves the trash, and no longer when it is deleted. | Decision 35 | Peter's choice. A chat that comes back needs all of it. The dialog, the trash page and the guide say that the text is still there until then. |
| 100 | Something the player attempts can fail. Something they describe as done has happened. | "A move can also fail" | Peter's choice. The old line said both, that the move had happened and that it could fail. The numbers are in `progress.md`. |
| 101 | Everybody who hides something gets a written cover story: what they claim, what they avoid and what they do when caught out. The narrator gets it as something they say, and never the truth. Important secrets have several independent routes, clues come up naturally, and a fair nudge can be turned off. | `revealed_after`, which needed every clue, and decision 89 once 3b is built | A narrator that knows a secret leaks it, and one that knows nothing makes up a new lie each time |
| 102 | Checkpoint 4 starts with plain odds, set before the draw. Shifted odds, skipped draws and softened stakes wait until play shows that they are needed. | Decision 19, for now | Simpler, and nothing yet shows that they are missed |
| 103 | A move with nothing uncertain in it has no odds step | Odds for every move | Most moves would wait for nothing |
| 104 | Characters push back when it fits who they are: refuse, disagree, hold a grudge, lie, or beat the player. A test checks it in both directions, too agreeable and harsh without cause. | Not specified | Models tend to be too agreeable |
| 105 | In checkpoint 4, a story can start from the player's own idea in a few sentences. It makes an editable world that only they have. The full editor still comes later. | Worlds only from files | Peter's choice |
| 106 | Checkpoint 5 is gone. The long-story test runs again after each major change. | A checkpoint of its own | Problems show when they are made, not at the end |
| 107 | On DeepSeek, the first word comes within 3 seconds and a typical turn costs under half a cent. A new step replaces or joins an existing one, or shows in a test that it is worth the wait. | 5 seconds for every model (decision 23), which stays for the other two | Each step alone seems cheap, and together they make the app slow |
| 108 | The living world comes right after checkpoint 4. Before it is planned, NarrativeEngine-P and Talemate are studied, including what didn't work for them. | After beliefs, character decisions and the planner | Peter's choice |
| 109 | Where these meet the older design, the open questions are in `plan.md`, section 9 | Not specified | They are Peter's to answer before those parts are built |

## Peter's answers about checkpoints 3b and 4 (January 2, 2027)

None of this is built yet. Where an older decision differs, these win.

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 110 | In story mode, the story feels alive, and the player has the final say. People and the world act for their own reasons, also against the player, without playing it safe or asking first. Surprise is a result and not a goal, and quiet moments count too. The whole principle is in `design.md`, under Modes. | "The player always wins in the end", and ignored threats being off in story mode | Peter's choice |
| 111 | The player can overrule any of it, before or after it happens: by the world, its facts and their notes, with a note in parentheses in a move, with a note for a new reply, or outside the story. The story follows fully, without arguing, asking why, doing it halfway or bringing the old idea back. It is easy to find, and the story is never interrupted to offer it. The rule on minors stands above it. | "Always obeyed" | Peter's choice. What the player set up always beats the AI's own ideas. |
| 112 | If an overrule conflicts with something hidden, the hidden part changes to fit, and nothing reveals that it existed | In story mode: a detail that conflicts with a hidden fact is marked as disputed | Peter's choice |
| 113 | In both modes, the player decides what their character does, and other people answer for themselves. "I talk her into it" means that the case was made as well as possible. She can refuse if that fits, and a good argument counts. | Decision 100, where "done" covered other people too | Peter's choice |
| 114 | In story mode, what the player's character does has happened, and trying can fail. In roleplay mode, the odds decide anything uncertain, however it was worded, and ordinary actions just happen. | Decisions 15 and 100 | Peter's choice. Wording shouldn't be a way around the odds. |
| 115 | Odds run only in roleplay mode, unless the player turns them on. Whether a result is uncertain is asked in the call that compares the move with the record, while the narrator already writes, if a test shows that this stays within 3 seconds. | A referee before the narrator | Only an uncertain move waits, and costs one unused start |
| 116 | Checkpoint 4 is split. 4a is the modes, odds and characters who push back, with 110 to 115. 4b is a story from the player's own idea, presets and session zero. Until 4a, the narrator's instructions stay as they are. 4a tests both sides: people and events act for reasons that make sense, and an overrule always works and lasts. | One checkpoint 4 | It had become large |
| 117 | In 3b, a world's hidden facts become secrets with a cover story, and the "don't tell" mark goes away. The player's own worlds hide their secrets until the player asks. | Decision 89 | A narrator that knows a secret leaks it |
| 118 | The study before the living world says how small beliefs, character decisions, the planner and story time can each be | Not specified | They were planned before it, and now come with it |
| 119 | The $4 meant for checkpoint 5 pays for long-story runs, up to $1 at a time | An open question | Peter's choice |
| 120 | The half-cent limit is for the average turn over a normal session. About a cent after a break or a rare cache miss is fine. Real play measures how often misses happen. If they are common, less of the story is sent, or another host is suggested. | Every typical turn (decision 107) | One dear reply doesn't matter, and many do |

## Two more worlds (January 2, 2027)

| # | Decision | Replaces | Why |
| --- | --- | --- | --- |
| 121 | `docs/world-writing.md` says how worlds are made. The feature that builds a world from the player's idea follows it too. | Not specified | Peter's choice |
| 122 | Two worlds are added: "Seven Nations Summoned the Same Hero" and "The River God Is Six Years Old". Both have hidden parts planned for checkpoint 3b. | Two worlds | Peter's choice |
| 123 | Until a world's secrets are written, its notes say that nobody knows the answer, and no file hints at one | Hidden facts marked "don't tell" in the world's file | The narrator and the player can read these files |

## Working rules

These replace the matching lines in `goal-1.md`.

- **Spending:** up to $1 on real-model runs in each of checkpoints 1 to 4. The $4 meant for checkpoint 5 pays for long-story runs, up to $1 at a time. Ask before going over. The $10 monthly limit still applies.
- **Merging:** open each pull request and wait for Peter to merge. If Peter is away, build at most one checkpoint ahead on the unmerged branch.
- **Stops:** Peter plays checkpoint 1 before checkpoint 2, and sees the planted-error results before checkpoint 4.
