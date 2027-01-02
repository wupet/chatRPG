# Goal 1 plan

December 30, 2026 · Status: approved, and changed on January 2, 2027 (decisions 97 to 120). Checkpoints 1 to 3a are merged.

This plan covers goal 1 only. [Section 10](#10-what-changed-in-the-design) lists what changed in the design, and `decisions.md` records each decision with its reason.

## 1. The main ideas

1. **Current state is never stored, only calculated.** Each turn saves a list of events, such as "the key moved to Mira". State is what you get by replaying the events from the start of the story to the current turn. Undo moves a pointer back, so there is no undo code that could miss something.
2. **Models propose, code decides.** A model's output is checked against a schema and then against the current state. Only events that pass are saved.
3. **Two kinds of facts.** Who can act, where things are, who holds what, and counts are *tracked state*, which code checks exactly. Everything else ("Mira's father was a sailor") is a *detail*, which a model checks. Code can't reliably tell that "eye colour: green" conflicts with "her brown eyes", so the plan doesn't pretend it can. What a character *says* is neither kind. It is saved as a claim, and claims can be false.
4. **A call that sees a secret can't write text.** It can only return IDs from a list. No prompt wording is needed to stop a leak through that path.

### Your decisions

| Question | Decision |
| --- | --- |
| Checking a streamed reply | Stream first, then replace a bad passage and show a plain "revised" mark. The mark never says why. Code checks run first. |
| How secrets surface | A reveal step that returns clue IDs only. Code checks the ID and its conditions. If the call fails, the turn continues with no clue. |
| Provider | OpenRouter. Hosts are pinned and logged for story tests, and must not train on prompts. |
| Editing an old turn | Creates a branch, but feels like one action. |
| Dialogue | A claim, never a fact, whoever says it. A lie is not a contradiction. |
| Trying and doing | In story mode an attempt can fail, and what the player's character does has happened. In roleplay mode the odds decide anything uncertain. Other people always answer for themselves. |
| Regenerating | Keeps the same draw. Earlier replies stay as versions until the next turn is saved. |
| Reroll | A new draw on the same odds. Offered in story mode, hidden in roleplay mode. |

## 2. Repository layout

```text
engine/              Python package. No genre words, enforced by a test.
  markup.py          Parser: text to segments
  state/             Events, replay, validation, conflicts (pure functions, no I/O)
  story/             Turn tree, branches, undo, story file, migrations
  turn/              The turn pipeline, one file per step
  models/            Adapter, OpenRouter client, fake client, cost ledger
  prompts/           Markdown prompt templates, also scanned for genre words
  view.py            The only code that turns state into something a player can see
  settings.py        Story settings, with their choices in settings.yaml
  packs.py           World pack loader and validation
  api/               FastAPI routes and streaming
web/                 TypeScript, React and Vite. API types generated from the backend.
                     src/tokens.css holds every color, type size and space.
packs/genres.yaml    What each genre means to the narrator, and tags.yaml for tags
packs/isekai/        world.yaml, characters.yaml, secrets.yaml, style.md, opening.md, cover image
packs/mystery/
storytests/          Scripted stories and the planted-error set
tests/               unit/ property/ api/ leaks/ ui/
scripts/             check.py (all checks), evidence.py (updates features.json)
docs/                guide (also shown in the app), design, goal-1, plan, progress, decisions
features.json  LICENSE  .github/workflows/ci.yml  .claude/settings.json
```

- **Dependency rule:** `state/` and `markup.py` import nothing else from the engine. This keeps the part that must be correct small and fast to test.
- **Tools:** Python 3.13 with uv, FastAPI, Pydantic, httpx and the built-in `sqlite3`; ruff and pyright; pytest and Hypothesis; npm, Vitest and Playwright.
- **One process to play:** FastAPI serves the built web page. It listens on `127.0.0.1` only, because there are no accounts to protect it on a network.
- **Player data stays outside the repository**, in the operating system's per-user app folder: `stories/*.story` (SQLite), `backups/` and `trash/` with copies of stories, `app.db` and `config.toml`, which holds the API key. The app creates `config.toml` with a placeholder and you paste the key in.

## 3. Database schema

There are two kinds of database. The story file holds the story and nothing about money or prompts, so it can be copied. `app.db` holds what spans stories.

### Story file

| Table | Holds |
| --- | --- |
| `story` | One row: title, pack name and version, schema version |
| `nodes` | The turn tree: parent, kind (`root`, `turn`, `edit`), move, reply text and segments with their speakers and items used, regenerate note, scene plan, repaired lines, IDs of the facts the narrator was given, flags (`revised`, `unverified`) |
| `moves` | What the player did: raw input, segments, ruling, clues found, status, partial reply. Kept apart from the reply so a regenerated reply reuses the same move. |
| `rolls` | At most one per move: base odds, shift, final odds, both stakes, softened failure stakes, result if the draw was skipped, the reason and its source, time saved, then number drawn, result and time drawn |
| `events` | Every state change: node, order, type, version, JSON payload |
| `perceptions` | Which character could perceive each segment of the input and reply |
| `branches` | Name, `head` (where you are) and `tip` (how far redo can go) |
| `ooc_messages` | Out-of-character chat, with any proposed change and whether it was accepted |

SQLite itself enforces the rules that matter most:

| Rule | How |
| --- | --- |
| Nodes and events never change after saving | Triggers reject updates |
| A turn that something follows can't be deleted | Foreign key with `RESTRICT` |
| A turn a branch points at can't be deleted | Foreign key with `RESTRICT` |
| Deleting a reply deletes all its events | Foreign key with `CASCADE` |
| Odds are saved before the draw, never changed, and drawn once | Three triggers |
| A shift, skip or softening always has a reason, and a skipped roll never gets a number | Check constraints |
| Only one move runs at a time in a story | Partial unique index |

I tested these in a throwaway script, including versions and rerolls. All 13 kinds of forbidden operation I tried were blocked, and sending the next turn removed exactly the unchosen versions, with their events and draws.

### `app.db`

| Table | Holds |
| --- | --- |
| `calls` | Every model call: job, model, host, prompt, reply, tokens, cost, time, status, and whether it saw hidden facts |
| `timings` | For each turn: time from Send to the first visible word, time per step, and the models used |
| `stories` | File location, title, last opened |
| `app_settings` | Model per job, whether each model's replies are planned and checked, spending limits, spoiler level |

### Events

`entity_added`, `status_set`, `moved`, `item_moved`, `counter_changed`, `detail_added`, `detail_ended`, `claim_made`, `clue_shown`, `fact_revealed`, `learned`, `setting_changed`, `passage_overruled`, `passage_accepted`, `turn_verified`.

- **Facts:** every fact, tracked or detail, carries `visibility`, `known_by`, `hardness` and `source` from the first version.
- **Claims are separate:** `claim_made` stores who said it, what they said and who heard it. No claim can change a fact.
- **Genre-neutral status:** a pack names its own statuses and says whether each one `can_act`. The engine only knows "can't act", which covers a dead knight and a switched-off robot.
- **Packs are copied in:** starting a story writes the pack into the root node as events, so a later pack edit can't change a running story.
- **Versions:** each event type has a version, and old versions are upgraded when read. Stories from checkpoint 1 must always open.

### Backups and the trash

`engine/story/copies.py` keeps both. The file names hold the time and the reason, so there is no list that could disagree with the files.

- **A backup** is made with SQLite's own copy function and gets its name once it is whole.
- **Restoring** prepares everything on a copy and swaps it in as the last step. The restored file never gives out a turn number that was used before, because flags, timings and open tabs know a turn by its number.
- **A story that can't be read** can be restored too. The damaged file is kept.
- **Deleting** is one rename into the trash. Emptying renames once more, clears the log, and removes the file last, so a crash is finished at the next start.

## 4. Turn tree

```text
root ─ 1 ─ … ─ 9 ─ 10 ─ 11 ─ 12        Main (head and tip at 12)
                     └─ 11'─ 12'        "Lied to the captain" (head and tip at 12')
```

**One rule covers everything:** a turn that something follows never changes. Until then, its replies are *versions* you can switch between. Changing an earlier turn makes a branch instead.

| Action | What happens |
| --- | --- |
| Send | Adds a node, moves `head` and `tip` to it, and deletes the unchosen versions of the turn before it |
| Undo | Moves `head` to its parent. Nothing is deleted. |
| Redo | Moves `head` one step towards `tip` |
| Send after undo | Keeps the undone turns as their own branch, then adds the new turn |
| Regenerate the last turn | Adds a sibling with the same move and selects it. The earlier reply becomes a version. If the call fails, nothing changes. |
| Reroll the last turn | The same, but with a new move that copies the input, odds and stakes and has its own draw |
| Switch version | Moves `head` and `tip` to that version |
| Regenerate, reroll or edit an earlier turn | Creates a sibling and a branch, and switches to it |
| Continue | A turn with no player input |
| Edit a fact or story setting | Adds an `edit` node, so undo covers it too |

- **Regenerating keeps the ruling, the draw and any clues found.** Otherwise it becomes a free reroll until you win. If the reveal call failed the first time, it is tried again.
- **Reroll is the honest way to try again.** It never changes the old draw, because it saves a second one next to it. The reveal step runs again, since a clue can depend on the result. The `allow_reroll` setting is on in the story preset and off in the roleplay preset, where the button is hidden and the server refuses the request. It only appears on turns that had a draw.
- **Changing your own input** gives a new ruling and a new draw.
- **Closing the app is safe.** A finished reply is already saved. If the app stops mid-reply, reopening it shows the partial text and offers to retry with the same odds and draw.
- **Two tabs can't collide.** Each request says which node it expects to be current, and a mismatch reloads the page instead of saving.

### Versions

An unchosen version is a node that no branch leads to, so it needs no special marking and can't affect state. When the next turn is saved, the same transaction deletes that turn's unchosen versions, with their events, moves and draws. If the next turn fails, they are all still there.

- **Undoing and then writing something else** also deletes the undone turn's unchosen versions. The chosen one stays on the branch that is kept.
- **Branching from a version** keeps it, because a branch now leads to it.
- **Fact and setting edits made after a reply belong to that version** and come back when you switch to it. Story settings are different: they always stay as they are now, and only undo brings older ones back.
- **Exporting a story** leaves unchosen versions out.

**Does this weaken a guarantee? One, slightly.**

| Guarantee | Now |
| --- | --- |
| Unchosen replies never affect state | Unchanged, and true at every moment |
| Undo is complete | Stronger, since regenerating can now be undone until the next turn |
| Rejected replies leave nothing in the story file | **Weaker:** true once the next turn is saved, instead of immediately |

The goal 1 check "regenerating 3 times creates no extra facts" is therefore tested twice: state is right after every regeneration and switch, and the file has no leftover rows after the next turn. As before, the text of every reply also stays in the call log in `app.db`, because its cost still counts. A backup can hold versions that were there when it was made.

### How branching feels

- The current branch name is always visible above the story, next to the turn number. Clicking it opens the switcher, which lists each branch with its last line, its length and where it split off. Names are edited in place there.
- **Every turn has the same Edit button and the same Save button.** Saving an older turn is one request and one transaction. You land on the new version with a short note, "Original kept as *Main*", and a link back to it.
- New branches get a readable name from the edited text, never an ID. The original always keeps its name.
- A turn with more than one version shows a small "2 versions" control for switching right there.
- Branches kept automatically after an undo are listed separately, so they don't bury the ones you made.

## 5. One turn

**As built in checkpoint 3a** (decisions 84 to 96), where this section says otherwise:

- The move is compared with the record beside the narrator, not before it. There is no referee yet; odds come in checkpoint 4a.
- After the reply, three calls run at once: the check for speaking for the player, the comparison with the record, and the recording. Only if something was found, a fourth decides what to change.
- Who heard what is saved as events. A late recording also goes in as events that name their turn.

| # | Step | Who | Notes |
| --- | --- | --- | --- |
| 1 | Parse | Code | Splits action, dialogue and context |
| 2 | Referee | Cheap model | One call returns items used, new details, claims made in dialogue, who could notice each part, and whether the outcome is uncertain. Only then does it give odds and stakes. Sees no secrets. It joins the comparison with the record, see section 9. Odds only in roleplay mode, unless turned on. |
| 3 | Rule | Code | Player claims and world hardness. May pause to ask you something. |
| 4 | Draw | Code | Saves plain odds and stakes, then draws, then saves the number. Skipped when nothing is uncertain. |
| 5 | Reveal | Cheap model | Only when a clue is eligible. Returns clue IDs only. |
| 6 | Plan | Cheap model | Since checkpoint 2b, and off by default (decision 64). Picks the thread, what changes, what people want and what the player needs to know. The turn goes on without it after 20 seconds or an error. Can be off per model. |
| 7 | Narrate | Strong model | Streams. Gets the plan. Gets visible facts, the result, clue text and cover stories as things people say, never a secret. |
| 8 | Check | Code, then cheap models | See below. Since checkpoint 2b, lines that speak or decide for the player are repaired here. |
| 9 | Save | Code | Node, events, perceptions and branch pointer in one transaction |

That is four model calls on an ordinary turn, or five when a clue is eligible. A scene plan adds one.

### Dialogue is a claim

This covers the player and every other character.

- The referee (for your input) and the extractor (for the reply) save speech as "X said Y", with who heard it.
- **Code enforces it.** The parser already knows which segments are dialogue. Any fact event that points to a dialogue segment is rejected, and any conflict the checker reports in one is dropped. A cheap model therefore can't turn a lie into a fact or a repair.
- Facts come only from narration and from player details that were accepted. Saying "I have the key" doesn't give you one, and isn't a claim to rule on.
- A claim that disagrees with a fact, visible or hidden, causes no repair, no mark and no hint. The narrator sees claims labelled as things people said, which may be untrue.
- Reported speech in narration ("she swore she had never seen it") is also a claim. Only a model can recognise it, so the planted-error set includes it.
- The check that a speaker is able to act still applies, because it is about who speaks and not what they say.

### Story-aware odds (not in checkpoint 4a)

These wait until play shows that plain odds aren't enough (decision 102). The referee could then make three adjustments, within the limit set by the story influence setting. All are saved before any draw.

| Adjustment | Allowed at | Needs |
| --- | --- | --- |
| Shift the odds | Light (one step), strong (two steps), full | A reason that names a visible fact or an earlier turn |
| Skip the draw at a major moment and state the result | Strong, full | The same |
| Soften the failure stakes, for example a terrible cost instead of death | Strong, full | A reason |

- Code checks the limit and that the named source exists. If either is wrong, that adjustment is dropped and the plain odds apply.
- The original odds, the original stakes, the adjustment and the reason are always saved and always covered while spoilers are off. The narrator gets only the result and the stakes that apply, so it can't mention that the odds were bent.

### Checks, fastest first

1. **During streaming, code only.** The narrator starts each spoken line with a speaker tag, which the server removes before sending the text to the page. If the speaker can't act, code catches the line *before you see it* and starts the repair. Weak models may forget the tags, so this is an early net, not the only one.
2. **When the reply ends, code only.** Empty, cut-off or badly marked-up replies are repaired without waiting for a model.
3. **Extractor and checker, at the same time.** The extractor lists events, speakers and items used, and code validates them against the state. The checker compares the narration with details and hidden facts, and returns only fact IDs and which sentence is wrong. Code skips it when nothing relevant exists. If the extractor's result already shows a conflict, the repair starts without waiting for the checker.

You can type at any time. Send unlocks the moment the turn is saved, and it doesn't wait for anything else.

### Repairs

- The narrator is told which of its own sentences to replace. If the clash is with a visible fact, it is told the fact. If it is with a hidden one, it is told only "write this differently".
- The page swaps the passage and shows a plain **revised** mark. The mark is identical in every case, on the page and in the network response, and carries no reason, no ID and no link.
- After two failed repairs, the recorded state wins and the clashing events are dropped. If the clash is with a visible fact, a warning names it and offers to regenerate, edit or accept the change. If it is with a hidden fact, only the covered log records it, since a warning would be a spoiler.
- If the extractor keeps returning invalid data, the turn is saved as `unverified` with no events and a visible "Check again" button. It is never treated as passed.

### When wrong text stays on the page

A `passage_overruled` event records which sentences lost and to which fact. Every later prompt is built from the story text with those sentences handled in code:

- **Visible fact:** the sentences are replaced by the correct fact as it stood then, such as "At this point, Mira held the key."
- **Hidden fact:** the sentences are left out, with no gap marker. Nothing about this reaches the page.
- **If you accept the change,** an edit node updates the fact and adds `passage_accepted`, and the original text is used again.

These are events, so they follow undo and branches like everything else.

### "Check again" on an unverified turn

Saved nodes never change, so the result goes into a **new edit node at the current turn**, even if the unverified turn is far back:

1. The extractor and checker run on the old turn's text, against the state as it was then.
2. Code tests each event they find against the *current* state. If a later turn already changed the same thing, the later turn wins and the old event is skipped.
3. If a later turn contradicts what was found, such as a character speaking after the turn in which they died, that item isn't applied. You are shown both and choose.
4. The remaining events are saved in the edit node, with `turn_verified` pointing to the old turn. The page lists what was added, and one undo removes it all. If the old text contradicts a fact, it gets `passage_overruled`, because old text is never rewritten.

**The limit:** the facts are right from the current turn onwards, but not for the turns in between. If you branch from before the edit node, the old turn shows as unverified there and can be checked again on that branch.

### Reveal step

Packs write each secret like this:

```yaml
- id: cellar-visit
  truth: The butler was in the cellar at midnight.
  known_by: [butler]
  cover:                     # the narrator gets this, as what the butler says
    claims: He was polishing silver in the pantry until one.
    avoids: The cellar, and why he changed his shirt.
    caught_out: He says he went down for candles and didn't want to worry anyone.
  routes:                    # any one of them is enough
    - [damp-sleeve, missing-candle]
    - [cook-heard-steps, cellar-key]
  clues:
    - id: damp-sleeve
      text: The butler's left sleeve is damp to the elbow.
      found_by: Looking closely at the butler or his clothes
      needs: { present: [butler], draw: not_failed }
```

1. **Code** picks the clues whose `needs` are met. If there are none, the call is skipped.
2. **The model** sees the move, those clues and their secrets, and answers with clue IDs. The schema has no free-text field.
3. **Code** checks that each ID exists, was offered, hasn't been shown and still meets its conditions. Anything else is dropped and logged.
4. **The narrator** gets the text of those clues and nothing about the secret.
5. **Code** marks the secret as revealed once every clue of any one route has been shown.

- **Cover stories:** everybody who hides something has one. It is given as a claim, like anything else a person says, and the narrator isn't told that it covers something.
- **Routes:** an important secret needs at least two that share no clue and don't depend on the same person or place. The loader checks the clues. The writer checks the rest.
- **Nudges:** code counts the turns since the last clue while one is still open. After enough of them, the reveal step may also offer a clue that points at an open route. It is a story setting, on at first, in every world. Nothing on the page says that a clue was a nudge.

If the call fails or times out, the turn continues with no clue. Nothing is shown to you, because an error message would reveal that a secret was nearby. The covered log records it.

### Player input against the state

- **An overrule in story mode** is followed fully and never questioned (`design.md`, under Modes). The rest of this list is about everything else.
- **New details become facts.** Only a real conflict triggers hardness: loose accepts and logs it, firm warns once and then obeys, and hard asks how to reconcile it and then obeys.
- **What you claim:** one rule covers anything you say you have, know, can do or are connected to, instead of a separate item approval. It is in `design.md` under "Agreed for later".
- **A detail that conflicts with a hidden fact** looks the same in the panel as any other detail you added, so nothing gives the secret away. Internally it is marked as disputed and isn't given to the narrator as truth. In story mode, from 4a on, an overrule changes the hidden fact instead.

### Keeping secrets off the page

- Every response, stream message, error and visible log line goes through `view.py`, whose output types have no field for a hidden fact.
- Story-adjusted odds, their reasons and the prompts of calls that saw secrets are covered in the same way.
- The out-of-character chat, "help me write" and session zero never receive hidden facts while spoilers are off. "Help me write" gets only facts your character knows.

## 6. Model adapter

```python
class ModelClient(Protocol):
    def stream(self, request: ModelRequest) -> AsyncIterator[Delta | Finished]: ...
    async def structured(self, request: ModelRequest, schema: type[T]) -> Result[T]: ...
```

- **Two implementations:** one OpenAI-compatible client written on httpx, and one fake client that plays scripted replies, delays, errors and malformed output. A local server later needs only a different address.
- **The narrator's model is chosen per chat**, with a default for new chats. It lives in `app.db`, so undo and branches don't change it.
- **Eleven jobs:** narrator, plan, check, guard (the rule on minors), draft ("help me write"), out-of-character chat, word lookup, referee, reveal, extractor and setup. The first seven exist. The narrator uses the chat's model, and so do the others unless you choose one for them under Advanced in Settings. GLM is slow at small jobs, so its replies are planned and checked by DeepSeek.
- **The fixed rule goes with every call,** whatever the job. Code also looks at settings, the player's text and the model's reply, blocks a few unmistakable terms, and asks a model about anything else that matches. Players and worlds can't change it, because it isn't a setting.
- **A profile per model** is a data file in `engine/models/known/`. It sets the price, output limit, sampling, reasoning, JSON mode, pinned host, special wording and which optional steps are on. A model without one gets safe defaults.
- **Invalid output:** every reply is validated with Pydantic, even when the host promises a schema, because [OpenRouter says](https://openrouter.ai/docs/guides/routing/provider-selection) its routing doesn't guarantee strict enforcement. One retry includes the validation error, and after that the step counts as failed.
- **Reasoning is off for structured jobs at first.** It adds cost, and [one outside test](https://dev.to/synthorai/deepseek-v4-flash-api-cost-thinking-mode-corrupts-strict-json-31p8) found it corrupted numbers in an earlier DeepSeek Flash model. The story tests can show whether turning it on helps.

### Hosts and privacy

Every request sends `data_collection: "deny"`, `zdr: true` and `require_parameters: true`. If no host qualifies, the call fails with a clear message instead of using another host.

**All three models meet your no-training condition.** On December 30, 2026, OpenRouter's zero-data-retention list included many hosts for each that also support JSON schemas. OpenRouter describes its policy labels as its best knowledge, not a guarantee.

| Model | Qualifying hosts | Proposed pin | Price per million tokens, in / out |
| --- | --- | --- | --- |
| DeepSeek V4.1 Flash | 28 | `deepinfra/fp8` | $0.14 / $0.42 |
| Gemma 4 31B | 17 | `deepinfra/fp8` | $0.20 / $0.40 |
| GLM-5.3 | 35, of which 2 at fp8 | `sail-research/us` (fp8) | $0.75 / $3.00 |

- **GLM is the quality ceiling, so it runs at fp8.** Five of its seven fp8 hosts fail a condition: three don't list JSON schemas, one isn't on the zero-retention list, and one fails both. Both that pass belong to Sail Research. The pinned one had 100% uptime over the last day, against 97% for `sail-research/fp8`, which is the backup.
- Some hosts don't publish their precision. They aren't used for GLM, because "unknown" could be anything.
- Hosts now differ between models, so a difference in speed may come from the host. The report names the host next to every result.
- **Story tests** turn off fallback, so they fail when the pinned host is down. **Normal play** prefers the pin but can use another qualifying host. The host that answered is logged for every call.

### Spending

- Before each call, the engine adds its worst-case cost to what has been spent this month. If that passes the limit, the call isn't made. An unknown price also blocks the call.
- The real cost comes from OpenRouter's reply. If a call ends without one, the worst case is recorded.
- **Agreed limits:** $10 per month, $1 of real-model runs in each of checkpoints 1 to 4. The $4 meant for checkpoint 5 pays for long-story runs, up to $1 at a time. I ask before going over. A limit can also be set per story-test run and per story. The [OpenRouter key's own monthly limit](https://openrouter.ai/docs/api/reference/limits) is the second barrier.
- **Limits for every later feature,** on DeepSeek: a first word within 3 seconds, and under $0.005 for the average turn over a normal session. About a cent after a break or a rare cache miss is fine, and real play measures how often misses happen. A new step must replace or join an existing one, or show in a test that it is worth the wait. Each checkpoint reports both numbers, late in a long story too.
- **Rough cost of the 50-turn test:** about $0.08 on DeepSeek, $0.34 on Gemma and $0.28 on GLM, going by the cost of a turn late in a 30-turn story in checkpoint 3a.

### Speed

- Every turn logs the time from Send to the first visible word, and the time of each step. The page measures it in normal play and the server measures it in story tests. Turns that paused to ask you something are left out.
- Each checkpoint reports the median for each model. **If DeepSeek is over 3 seconds, or another model over 5, I tell you**, with the step that causes it.
- The referee and reveal calls run before the narrator, so they are the likely cause. The first thing to try would be skipping the referee when a turn is only dialogue, with the extractor saving your claims instead.

## 7. Settings, presets and setup

- One Pydantic schema in `settings.py` defines each setting's name, type, range, default, description, whether it is basic or advanced, and its scope. The settings page and the setup chat are both generated from it.
- **Story settings** (hardness, chance) are events, so they follow branches and undo. **App settings** (models, limits, spoiler level) aren't, because undoing a turn shouldn't change your model or uncover secrets.
- Roleplay and story presets are data files. Settings that only matter in later goals aren't shown.
- The setup and out-of-character chats can only propose changes. Code validates each one and you confirm it.

## 8. Test strategy

| Layer | Proves |
| --- | --- |
| **Unit** | Parser nesting, unclosed marks, quotes inside actions; odds arithmetic; every validation rule |
| **Property** (Hypothesis) | Hundreds of random sequences of send, undo, redo, branch, edit, regenerate, reroll and version switches, compared with a very simple model of the tree. After every step, live state must equal a fresh replay from the reopened file, and no other branch may change. |
| **Crash** | Stop at each save point and reopen. The story is either before or after the turn, never between. |
| **Leaks** | Every hidden fact contains a unique marker. Tests play full stories and search every response, stream message, error and visible log for the markers. They also check that "revised" marks for hidden and visible conflicts are identical. |
| **Claims** | The player and another character each lie, including about a hidden fact. Result: a saved claim, no repair, no "revised" mark, no fact saved, and nothing different in the network response. Repeated with a fake extractor and checker that wrongly report the lie as a fact and a conflict. |
| **Versions** | Regenerate, reroll and switch in any order. Only the selected version affects state, a failed send loses nothing, and the next turn removes the rest from the file. |
| **Odds** | Odds and stakes are saved before every draw. A move with nothing uncertain has neither. In roleplay mode, "I pick the lock" and "I try to pick the lock" are drawn alike. In story mode nothing is drawn unless odds are on. Reroll is refused in roleplay mode. |
| **Alive** (checkpoint 4a, real models) | Setbacks, twists and consequences have a reason that can be found in the story so far. Ones without a reason count as failures, and so does a story in which nothing ever goes against the player. |
| **The final say** (checkpoint 4a) | Each way to overrule works, before and after something happened. Many turns later the old idea hasn't come back. Code checks that the prompts hold the overrule, and that nothing on the page or in the network shows a hidden part that changed. Real models are checked for arguing, asking why and doing it halfway. |
| **Pushback** (checkpoint 4a, real models) | Scripted requests to characters with a reason to refuse, and to others with a reason to agree, in both modes, also worded as done ("I talk her into it"). A strong argument must do better than a weak one. It counts who gives in without cause, and who is harsh without cause. Both are failures. |
| **Cover stories** (checkpoint 3b) | The narrator's prompt holds the cover story and no marker of the truth. The same question asked twice, many turns apart, gets the same lie. |
| **Overruled text** | After a failed repair, no later prompt contains the wrong passage. The correct fact appears if it is visible, and nothing appears if it is hidden. |
| **Check again** | Late events land in an edit node at the current turn, never override later turns, and disappear with one undo |
| **Reveal** | Invented, ineligible and already-shown clue IDs are dropped. Failed and slow calls leave a normal turn with no clue. |
| **Story, fake model** | The 20-turn branch test and the 50-turn state test, on both worlds, with the fake narrator deliberately making mistakes |
| **Browser** (Playwright) | Send, stream, reload, undo, edit an old turn, switch and rename a branch, against the fake model |
| **Rules** | Banned genre words in `engine/`, no network access, no keys in the files |

**What the fake model can't prove.** Its extractor is scripted to be right, so those tests show that the engine rejects bad state, not that a cheap model notices it. Real-model runs therefore also use a **planted-error set**: written passages, some with a known contradiction and some clean. It reports the share of errors caught and the share of false alarms for each model. I expect it to be the most useful number we get.

- **A small version arrives in checkpoint 3**, with the extractor and checker: 30 passages, 20 with an error and 10 clean. The clean ones include lies in dialogue and reported speech. It covers both tracked state and details.
- It runs on all three models for about $0.40, so checkpoint 3's $1 covers two runs.
- **You get the results before checkpoint 4 starts.** I'd suggest treating fewer than 80% caught, or more than 10% false alarms, as too much. With 30 passages the numbers are rough, good enough to spot a bad approach but not to rank close models.
- It is repeated, and grown where it is weak, together with the long-story test.

**The story-test command** takes a script, model and limit, for example `uv run storytest --script mystery-50 --model gemma --limit 0.50`. It shows a cost estimate before starting, and reports failures by type, repairs, invalid replies, median time to first word, tokens, cost and host. Optional steps can be switched off to see which ones earn their cost.

**Speed.** The fast suite (unit, property, crash, leaks, fake stories) runs in parallel, with a target of under one minute. Browser tests run in CI and before each pull request.

### Rules enforced by tools

| Rule | Tool | Limit to know about |
| --- | --- | --- |
| Keys never read | Deny rule for `config.toml` in `.claude/settings.json` | It may not stop every shell command, so the key's own spending limit matters |
| Keys never committed | `detect-secrets` before each commit and again in CI | |
| Tests never reach a real model | Only `127.0.0.1` allowed during tests, and the real client refuses to start | |
| Not finished while checks fail | Stop hook running lint, types and the fast suite | |
| Evidence is real | `scripts/evidence.py` runs the command and writes `features.json` itself | |
| Main stays working | GitHub branch rule requiring CI | [Free only on public repositories](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) |

## 9. Checkpoints

| # | Builds | Goal 1 checks it should turn green |
| --- | --- | --- |
| 1. Thin slice | Repository and enforced rules, story file with the tree and events from day one, fake and OpenRouter clients, cost limit, time-to-first-word log, story page with streaming, reopening | Spending is limited |
| 1b. Design pass | Worlds, world details, My chats, chat and Settings pages; model per chat; rename and delete; text and interface size; generated covers; panels; the isekai world | None |
| 2. Story controls | Parser, undo, redo, branches, edit, continue, regenerate with a note, versions, drafts, out-of-character chat, model per job | Markup; undo and branches at tree level |
| 2b. Writing pass | Scene plan, plainer style, character profile, inner voice, "help me write", a check for speaking for the player, blind comparison page, writing grader, flags | None |
| 3a. Memory | Events for facts and claims, who knows what, the check of player claims, ages as facts, recording, checks, repairs, overruled text, "Check again", world rules, memory panel, character cards, planted-error set on all three models | Branches; undo; rejected replies; new is not wrong; any genre |
| 3a+. Safety | Backups, trash, "trying can fail, done is done" | None |
| 3b. Secrets | All four worlds' secrets, cover stories for everything a world hides today, several routes, nudges, reveal step, mood colors, the story-test command with its first long story | Secrets |
| 4a. Modes and odds | Story and roleplay mode, story mode's main principle, plain odds, reroll, characters who push back, tests for all of it | Odds come first |
| 4b. Setup | A story from your own idea, made the way `world-writing.md` says, presets, settings page, session zero, final report | State is respected |
| Next: the living world | Starts with a study of NarrativeEngine-P and Talemate | Goal 2 |

**There is no checkpoint 5.** The long-story test runs again after each major change, on DeepSeek, and on all three models at the end of each checkpoint. At the costs measured in 3a, 50 turns are about $0.08 on DeepSeek and $0.70 on all three.

### What Peter decided for these (decisions 110 to 120)

1. **Waiting for odds.** The call that compares a move with the record also says whether its result is uncertain. The narrator starts right away, and starts over with the result only if it is. This is built only if a test shows that it stays within 3 seconds. Odds run only in roleplay mode, unless the player turns them on.
2. **Who decides what.** The player decides what their character does, and other people answer for themselves, in both modes. In story mode, what the player's character does has happened, and trying can fail. In roleplay mode, the odds decide anything uncertain, however it was worded.
3. **Story mode** follows its main principle in `design.md`, under Modes.
4. **Hidden facts** become secrets with a cover story in 3b, and the "don't tell" mark goes away.
5. **Your own worlds** hide their secrets until you ask to see them.
6. **Checkpoint 4 is split** into 4a and 4b, as in the table above.
7. **The living world's study** says how small beliefs, character decisions, the planner and story time can each be.
8. **Long-story runs** are paid from the $4 meant for checkpoint 5, up to $1 at a time.
9. **The cost limit** is for the average turn over a normal session. A reply of about a cent after a break or a rare cache miss is fine. Real play measures how often misses happen. If they are common, less of the story is sent, or another host is suggested.

**To settle while building 4a**

- **Until then, the narrator's instructions stay as they are.**
- **Parentheses get a second use.** Today they hold what the character thinks or why they act. A note such as "(no, the door was never locked)" overrules the story instead. The narrator has to tell the two apart, and a test covers both.
- **A plain move that clashes with a recorded fact** isn't one of the ways to overrule, so it still gets the one warning that World rules sets. An overrule never does.
- **Changing something hidden needs a step that writes.** Steps that see secrets may only return IDs today. This one may write, but only into the hidden record. Nothing it writes reaches the page, and if it fails, the overrule still counts.
- **An overrule must last.** It is saved as an event, so that it follows undo and branches, and it is in every later prompt that could bring the old idea back.

**Where checkpoint 2's controls are:**

- The right of the chat's header: the branch and its list, once there is more than one, then undo, redo, story settings and details.
- Beside each move: edit. Under the newest reply: versions, a new reply, one with a note, and continue.
- Below the text box: the model, "Ask outside the story" and "Help me write". On a phone the last two keep one visible word each.
- On a world's page: its choices, and its genres, tags and writing settings, all before starting.

### Checkpoint 3 also builds

**Character cards.** Clicking a name shows who they are, your relationship, and when you first and last met, or that you have only heard of them.

- A card uses only what your character knows or believes. The narrator's notes on a character (voice, wants, opinions, attitude) never appear on it.
- If two names are secretly the same person, they stay two cards until you find out. Nothing about the page, the network or the IDs may hint at it, and the leak tests check that.
- "Met" and "heard of" come from recorded events, so undo and branches cover them.

**The worlds' secrets.** All four worlds get theirs. They are written in the main session, not handed to another agent.

- The writer may know them and checks that each can be solved: an important secret can be reached by several routes that don't depend on each other, every clue can be found, and the clues of any one route are enough to work it out without a guess.
- Everybody who hides something gets a cover story.
- They are never revealed in messages, summaries, pull requests, commits or screenshots. Commit messages say only that the files were added.
- If a safety filter stops the work, it stops there and Peter is told. It isn't tried another way.
- Chats started before then won't contain them, because a chat holds its own copy of its world.

**The fixed rule** gets a test with the checker: an age stated many turns earlier, or only implied, is beyond what the text check in code can catch.

**From checkpoint 3, panels show recorded numbers.** The narrator writes status windows freely until then. After that, any number the engine tracks must be filled in from recorded state, and a mismatch counts as a contradiction.

**Stops:** you play checkpoint 1 before checkpoint 2 starts, and see the planted-error results before checkpoint 4 starts. These apply even if you're away.

**Merging:** I open each pull request and wait for you to merge it. If you're away, I build at most one checkpoint ahead on the unmerged branch.

Tables arrive with the checkpoint that needs them, each with a migration tested on a story from the checkpoint before.

## 10. What changed in the design

All of these are approved, and `design.md` now matches.

### Wrong or contradictory

1. **The near-miss rule makes easy things impossible to fail.** At 95%, a miss is always within 10, so it always becomes a success with a cost. At 5%, the chance of getting through triples to 15%. *Change:* the near-miss band is the smallest of 10, the odds, and half the chance of failing.

   | Odds | Design: chance of not failing | Changed |
   | --- | --- | --- |
   | 95% | 100% | 97% |
   | 75% | 85% | 85% |
   | 50% | 60% | 60% |
   | 25% | 35% | 35% |
   | 5% | 15% | 10% |

2. **"Repair the text quietly" can't happen once text has streamed.** Settled by your decision.
3. **Pending turns can't stay out of the database.** The design saves a turn only when the player moves on, but checkpoint 1 must survive closing the app. *Change:* save it at once and keep replaced replies as versions until the next turn (section 4).
4. **Code can't decide who hears a whisper.** `*whispers to Mira*` needs language understanding, and a list of whisper words would only work in English. *Change:* the referee picks from the characters present, and code checks the choice. Everyone present is the default.
5. **Hard rules both obey and refuse.** The contradictions section says hard asks and then obeys, but the modes table says it can refuse. *Change:* a statement about the world is always obeyed in the end, while an impossible *action* can fail in the story.
6. **Spoilers "off" is described two ways:** showing covered placeholders, and showing only what has been seen. A placeholder tells you a secret exists. *Change:* off shows nothing, and hints shows placeholders.
7. **Story-aware odds depend on a chapter goal and tension level** that don't exist until goal 2. *Change:* until then, a shift or skipped draw must name a visible fact or earlier turn as its reason. Code checks that it exists, and otherwise the plain odds apply. This also turns "it must be earned" into a rule that code enforces.

### Could be simpler

8. **Events and fact tables store the same thing twice** and can disagree. *Change:* events are the only record. The `facts`, `secrets` and `settings` tables become part of the calculated state, as `beliefs`, `plans` and `relationships` can later.
9. **Snapshots every 25 turns aren't needed yet.** Replaying 499 turns with 10 events each took about 0.1 seconds on this machine. *Change:* keep recent states in memory. Nodes never change, so that cache can't become outdated.
10. **Judging the odds and checking the input can be one call.** Both read the same move, so combining them saves a call per turn. If cheap models handle it badly in the story tests, it splits back into two.
11. **One file per story doesn't fit a monthly limit or prompt logs.** Spending spans stories, and logged prompts would travel with every shared file. *Change:* both go in `app.db`. A shared story file still contains its secrets, so export will say so.
12. **Leave out until needed:** elapsed story time, relationships as numbers, and memory search. At 50 turns, recent text plus the recorded facts should fit in the prompt.

### Risks I can't design away

- **Tracked state is only as good as the extractor.** If it misses that a character died, code can't enforce it. The planted-error set measures this, and the state panel lets you correct it.
- **Speaker tags may hurt the prose** or be ignored by some models. They can be switched off per model.
- **You will sometimes see a passage change.** The report will include how often.
- **The first word waits for the referee,** and sometimes the reveal step. Section 6 covers how that is measured.

## 11. Before checkpoint 1 can finish

You need to set up:

- An OpenRouter account with some credit, and a key with a $10 monthly limit, pasted into `config.toml` when the app creates it
- A public GitHub repository, and the GitHub command line tool, which isn't installed here

The project name can wait. The Python package is simply called `engine`.
