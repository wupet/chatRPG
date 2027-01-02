# Storytelling engine design

Dec 30, 2026 · @Peter

A self-hosted, text-only engine for roleplay and storytelling in any genre. Characters act on what they believe, not on what is true. The world moves without the player, and secrets stay hidden unless the player asks to see them.

## Two principles

**Aim for great writing.** Vivid scenes, characters worth caring about, and events that follow from each other. "Good enough for AI" is never the target.

**Let the player adjust it.** Great means different things to different people, so adaptability is the main strength of this project. Between two designs, prefer the one the player can adjust, with defaults good enough that nobody has to.

One rule is fixed, and it is the only exception to the second principle: **no sexual content involving minors**, in any world, mode or model. No setting, tag, world or message can turn it off.

- **Allowed:** a character who is clearly an adult in body, behavior and life, and happens to look young for their age.
- **Never:** sexual content involving anyone under 18, or anyone presented as a child in body or behavior, whatever age is claimed. This includes making childlike traits the sexual focus.
- **If it's unclear,** the sexual content isn't written.
- **How it is enforced:** the rule goes with every call. A few unmistakable terms are blocked by code. Any other match on words only leads to a quick model check of who the sexual content involves, before the text is sent, saved or shown. If that check fails or is unsure, the text is blocked.

## How one turn works

The story database holds facts, beliefs, secrets and plans, each tied to the turn that created it. Steps run in this order:

1. **Parse (code).** Split action, dialogue and context, and note who could perceive each part.
2. **Judge the move (model).** In one call, list the items used, new details, claims made in dialogue and who could notice each part, then weigh difficulty and story impact before any roll. Can skip the roll entirely.
3. **Roll (code).** Apply item approval and world hardness to the player's input, then draw a random number and decide the result. A move with nothing uncertain in it skips this, and so does story mode unless the player turns odds on.
4. **Reveal (model, then code).** Only when a clue could surface. The model sees the secrets but can only answer with clue IDs, and code checks each one.
5. **Characters decide (model).** Each sees only their own beliefs and what they perceived, read from the database, then picks a move.
6. **Plan the scene, then narrate (models).** Planning is optional help, off unless a model tested as needing it. A cheap call picks the thread to move forward, what changes because of the move, what each person present wants and what the player needs to know. It prefers what is already open to anything new. The narrator then gets results, visible moves and clues, but never the secrets behind them. The text streams as it is written.
7. **Extract (model).** List new facts, claims, changed beliefs and time passed, as structured data.
8. **Check and save (code, then model).** Repair lines that speak or decide for the player. Catch contradictions, fastest checks first, then save the turn to the database. On a conflict, go back to step 6 to repair the text.
9. **World moves (code and model).** When time passes, advance hidden plans, threats and absent characters.

- **Model use:** a simple turn takes 4 model calls: judge, narrate, extract and check. The scene plan, reveal, each deciding character and world moves add one each when they run. Use a strong model for steps 5 and 6, and a small, cheap one for the rest.
- **Characters:** at most 2 or 3 decide per turn. Others react in the narration.
- **Waiting and cost:** on DeepSeek, the first word comes within 3 seconds, and the average turn over a normal session costs under half a cent. A reply of about a cent after a break or a rare cache miss is fine. A new step must replace or join one that exists, or show in a test that it is worth the wait.
- **Skipping steps:** step 3 draws nothing when nothing is uncertain, step 4 is skipped when no clue is possible, and step 9 when no time has passed.
- **Models propose, code decides.** Nothing a model returns is saved until code has validated it.
- **Nothing is final until the player moves on.** Every reply is saved at once, so closing the app loses nothing. Regenerated replies are kept as versions to switch between, and only the selected one affects the story. Saving the next turn deletes the others.
- **Changing an older turn makes a branch.** The original and everything after it stay as they were.
- **Every job has its own model setting.** Local servers and paid APIs both connect through the OpenAI-compatible format. Optional steps can also be switched off per model, since structure that helps a weak model can slow down a strong one.

## Three layers, so that no model is special

The engine must not become tuned to one model by accident. Everything that shapes a reply belongs to one of three layers.

| Layer | Holds | Rule |
| --- | --- | --- |
| Universal | State, rules, checks and the core writing instructions | The same for every model |
| Optional help | Steps such as the scene plan and the reply check | On for a model because a test showed that it needs them, never because of its name or a strength label. The player can switch each one. |
| Model profile | Sampling, reasoning, output format, price, host and any special wording | One small data file per model in `engine/models/known/` |

- **No model names in engine logic.** A test looks for them. A model without a profile works with safe defaults: no sampling settings, nothing that a host might not support, the check on and the plan off.
- **A change becomes a universal default** only if it helps overall and doesn't clearly hurt any of the three test models. If it helps only one, it goes in that model's profile, with a short note on why and which test showed it.

## Input format

The markup also decides who can perceive what, so it feeds the belief system directly. Players and the AI use the same format.

| You write | It means | Who perceives it |
| --- | --- | --- |
| `*slips the key into her sleeve*` | Action or visible detail | Anyone present who could notice |
| `"I never saw a key."` | Dialogue, stored as a claim, not a fact, whoever says it | Anyone in earshot |
| `(She's terrified he'll search her.)` | Context behind the action or words | Nobody in the story, only the narrator. It can also be a note to the storyteller, which overrules the story (see Modes). |
| Separate chat | Out-of-character request or question | Never enters the story |

**Example:** `*leans close to Mira* "Don't trust him." (He's bluffing.)` Mira hears the words. Someone across the room only sees the lean. Nobody learns he’s bluffing.

**Parsing rules**

- Code does the splitting. The outermost mark wins, so parentheses inside quotes are part of the speech.
- Unmarked text counts as action in roleplay mode and narration in story mode.
- An unclosed mark runs to the end of the paragraph and shows a small warning.
- Private chats need no extra feature: an action such as `*whispers to Mira*` limits who hears. Code can't recognise a whisper, so step 2 picks the listeners from the characters present and code checks the choice. The default is everyone present.
- Other characters’ context is hidden by default, because it reveals their thoughts.

**The out-of-character chat** can change settings, edit facts, steer the story or answer questions. It avoids spoilers unless they are switched on, and shows each change before making it.

**Writing controls:** regenerate with a note, switch versions, reroll (story mode), continue, edit, undo, branch, and “help me write”. With an empty box it offers different moves, and with text in the box it writes that out more fully, keeping its meaning, decisions and dialogue. The result goes into the box and is never sent by itself.

**Word lookup.** Select a word or phrase in the story for a short explanation that fits the scene. It runs only when asked, knows only the story up to that turn, and never becomes part of the story.

**Refusals.** If a model refuses, the page says so plainly and offers to try again or choose another model. A refusal is never saved as story text.

## Beliefs

Characters never receive the truth, only what they believe. A belief records:

- **Who** holds it, and **what** they think is true
- **How sure** they are: certain, fairly sure, suspicious, or doubting
- **Why**: saw it, was told by someone, or worked it out
- **Since when**, so old beliefs can be replaced without being erased

Beliefs can be wrong. They can also be about another person’s beliefs, such as “Mira thinks the captain doesn’t know”. Stop at that one level, because deeper nesting gets expensive and confusing.

When a character hears a claim, they accept, doubt or reject it based on trust and what they already believe. That is how lies spread, and how they get caught.

### Your own character’s beliefs

The engine tracks what your character believes too, including what they have wrong.

- **“Help me write” uses only those beliefs.** The model writing your side never receives the truth, so a draft can’t give away a twist.
- **Wrong beliefs aren’t marked.** The panel lists what your character believes. That one of them is false shows only with spoilers on.
- **You stay in charge.** You can edit any belief, and nothing stops you from acting on something your character doesn’t know.

### Characters push back

When it fits who they are, characters refuse, disagree, hold a grudge, lie, or beat the player. They answer for themselves in both modes. "I talk her into giving me the key" means that the player made their case as well as they could. She can still refuse if that fits who she is and what has happened, but a good reason or a strong argument counts. Models tend to be too agreeable, so a test measures this. Harshness for its own sake isn't the goal: somebody kind stays kind, and somebody with no reason to refuse says yes.

## Secrets and plot twists

A separate planner model writes secrets during setup and adds more as the story grows. Each secret has a truth, the people who know it, and a few possible clues.

**The narrator never receives the secret.** It gets only the clue to place, such as “the butler’s sleeve is damp”. Models that know a secret tend to leak it, even when writing as the author. The checker does know the secrets, so it can catch narration that contradicts one.

**Whoever hides something has a cover story,** written beforehand with the secret. It holds three things:

- what they claim
- what they avoid talking about
- what they do when they are caught out

The narrator gets the cover story as something this person says, never the truth behind it and never that there is one. A lie then stays the same lie from scene to scene, and the narrator has nothing to leak.

**Important secrets have several independent routes.** Each route is enough by itself, so one missed clue or one broken friendship never closes the story.

**Clues come up naturally.** They follow from what the player does, asks or looks at, and from what people would do anyway. A clue never drops in from nowhere.

**A fair nudge.** If the player has been stuck for a while, the story may offer one. It points at a route that is already open, happens inside the story like anything else, and never solves anything. The player can turn nudges off. The setting is the same in every world, so it says nothing about whether this one has secrets.

**A step that sees a secret can't write text.** The reveal step returns only clue IDs, and the checker returns only fact IDs and which sentence is wrong. Code confirms that a clue exists and that its conditions are met before the narrator gets it. If the reveal step fails, the turn continues with no clue and the player isn't told.

**What has been shown is fixed; what hasn’t can change.**

| State | Can it be rewritten? |
| --- | --- |
| Hidden, no clues shown | Freely |
| Clue shown | Only in ways that still fit every clue |
| Revealed | No, it follows the world hardness setting |

In story mode, the player's overrule goes above this table. If it conflicts with something hidden, the hidden part changes to fit, and nothing shows that it was ever there.

The chapter outline follows the same rule. After each chapter, and whenever the player does something big and unexpected, the planner decides whether to keep, bend or drop the plan. It should prefer dropping it over forcing the player back.

## Spoiler control

Hide everything the player’s character hasn’t learned, in every panel, log and explanation. With spoilers off, nothing shows that something is hidden, because a placeholder would give that away. Placeholders appear from the Hints level up.

| Level | Shows |
| --- | --- |
| Off (default) | Only what has been seen in the story |
| Hints | That something hidden exists, without details |
| Peek | One item, after a click |
| Full | Everything, including the outline and private thoughts |

## A world that moves

Step 9 runs when a scene ends or time passes, not on every turn. It advances absent characters’ goals, planned events and threats, then records what happened. Anything the player couldn’t know stays hidden until they come across the consequences.

Ignored threats grow by default in both modes, because the world doesn't wait for the player. The player can switch this off.

## Chance

Odds belong to roleplay mode. In story mode they are off unless the player turns them on. When the result of something the player's character does is uncertain, the odds decide it, however the move was worded. Ordinary actions with nothing at stake just happen.

The AI sets the odds from the difficulty before the draw, and code draws the number. A move with nothing uncertain in it has no odds and no draw. There are no dice types or stat sheets, so it works in any genre.

1. The model rates the difficulty as one of five odds: nearly certain (95%), likely (75%), even (50%), unlikely (25%) or desperate (5%).
2. It states what success and failure would mean.
3. Code draws a number from 1 to 100. A near miss becomes a success with a cost. The near-miss band is the smallest of 10, the odds, and half the chance of failing, so easy things can still fail and desperate ones stay desperate.
4. The narrator writes the result it is given.

The model must never pick the random number itself, and must commit to the odds first. Otherwise it can steer every result toward the story it wants. Fixed odds also keep similar challenges consistent. Impossible actions are refused without a draw.

### Story-aware odds, only if play shows that they are needed

Checkpoint 4 starts with plain odds. Shifted odds, skipped draws and softened stakes wait until play shows a need for them. This is how they would work.

Like a human game master, the AI can bend or skip a draw when the story calls for it. It sees what the player has set up earlier and, once goal 2 adds them, the current chapter goal and tension level.

| Story influence | What the AI may do |
| --- | --- |
| None | Difficulty only |
| Light | Shift the odds one step |
| Strong | Shift up to two steps, or skip the draw at a major moment |
| Full | Decide any outcome by story sense |

- **It must be earned.** A boost needs a reason from the story, such as a clue followed, an ally won over or a sacrifice made. AI models lean toward pleasing the player, so without this rule the hero would always win. Code enforces it: a shift or a skipped draw must name a visible fact or an earlier turn, or the plain odds apply.
- **It works both ways.** A betrayal can land, or a plan can fail, because that makes the better story.
- **It can soften the failure instead.** At a climax, losing might mean a terrible cost rather than death. This often works better than raising the odds.
- **It stays hidden.** The player sees the result, not that the odds were bent, because knowing kills the tension. The original odds and stakes, the adjustment and the reason are saved for Behind the curtain. This includes skipped draws and softened failures.
- **It is decided before the draw.** A bad result is never quietly rerolled. Regenerating keeps the same draw. In story mode the player can choose an explicit reroll, which makes a new draw on the same odds. Roleplay mode hides it.

## Interruptions

One slider sets how easily the world interrupts actions and time skips.

| Slider | What can interrupt |
| --- | --- |
| Never | Nothing; events are summarized afterward |
| Rarely | Danger to life or a major plot event |
| Sometimes | Anything that affects the player’s goals |
| Often | Minor encounters and visitors too |

A time skip is split into chunks, and each one is checked for events above the slider’s level. A turn with several actions stops at the first interruption, and the unused actions return to the input box.

## Contradictions

The check returns one of three answers: consistent, new, or contradicts. New details from the player simply become true.

**Dialogue can't contradict anything.** What any character says, including the player’s, is saved as “X said Y”. Only narration and accepted player details become facts, so a lie is never repaired or marked.

For a real contradiction:

1. **If the AI caused it,** and two looks agree, replace the passage and show the words before and after. It never says why, because that could hint at a secret. If it isn't sure, the writing stays: a wrong fix is worse than a small slip.
2. **If the player caused it,** apply world hardness: loose accepts and logs it, firm warns once and then obeys, hard shows the conflict and asks how to reconcile it, then obeys. In roleplay mode an impossible action is different: it can simply fail in the story. An overrule in story mode is never questioned (see Modes).
3. **Either way, it can become plot.** The planner may offer an in-story reason: a lie, a false memory, an impostor. Never for something the player overruled, because that would bring the old idea back.

**If a repair fails,** the recorded state wins. The player gets a warning when the clash is with something they know. Later prompts replace the wrong passage with the correct fact, or leave it out if the fact is hidden.

Keep the third option rare. If every mistake becomes a conspiracy, twists stop meaning anything. Start with a limit of one per chapter, adjustable in settings.

## Modes

Roleplay and story mode are presets over the same switches, and players can save their own.

**In both modes,** the player decides what their character does, and other people answer for themselves.

| The player's character | Story mode | Roleplay mode |
| --- | --- | --- |
| Does something, told as done | It has happened | If the result is uncertain, the odds decide |
| Tries something | It can fail | If the result is uncertain, the odds decide |
| Does something ordinary, with nothing at stake | It just happens | It just happens |

### Story mode: the story feels alive, and the player has the final say

**Alive.** People have their own reasons, plans and limits, and the world goes on without waiting for the player. Refusals, setbacks, twists and consequences come from that, including ones the player didn't plan or ask for. The story doesn't play it safe or ask permission first.

**Surprise is a result, not a goal.** Nothing happens only to be surprising, and looking back, it makes sense. Quiet moments are part of being alive too.

**The final say.** The player can overrule any of it, before or after it happens:

- by how they design the world, its facts and their notes
- with a note in parentheses in a move
- with a note when they ask for a new reply
- through the chat outside the story

**An overrule is followed fully.** The story doesn't argue, ask why, do it halfway or bring the old idea back later. What the player set up in the world or the notes always beats the AI's own ideas. If an overrule conflicts with something still hidden, the hidden part changes to fit, and nothing reveals that it existed.

**Easy to find, never in the way.** The page makes it clear how to overrule something, but the story is never interrupted to offer it.

The rule on minors stands above all of this.

### What the presets set

| Setting | Roleplay | Story |
| --- | --- | --- |
| Chance | On | Off, or on request |
| Story influence on odds (later, if needed) | Strong | Full |
| Reroll a draw | Hidden | Offered |
| Relationships | Change only through events | Player can edit directly |
| Ignored threats | Grow | Grow |
| Interruptions | Sometimes | Rarely |
| Player overrules the story | Follows world hardness, then obeyed | Followed fully, without a question |

## Settings and session zero

Define every setting once, in a single schema with a name, type, range, default and plain description. The settings page and the setup chat are both generated from it, so they can’t drift apart.

- **Session zero chat:** the AI asks about tone, danger, pacing, topics to avoid and how much control the player wants. It then fills in the settings and shows what it changed and why.
- **Settings page:** starts with about 10 basics, with the full list behind “Advanced”. A huge list on first launch would scare people off.
- **Mid-story changes:** any setting can change later, by hand or by asking in the out-of-character chat.
- **Two scopes:** story settings follow branches and undo. App settings, such as models, spending limits and the spoiler level, don’t.

### How the story is told

These are story settings, so they follow branches and undo. A world suggests them, and the player can change them before starting and at any time after.

| Setting | Choices |
| --- | --- |
| Reply length | Shorter, fits the moment (default), longer. It shifts a tendency and never fixes a word count. |
| Description | Lighter, balanced (default), richer |
| Inner voice | Off, light (default), rich. What the character notices, remembers or physically feels. Never decisions, opinions, dialogue or major emotions. |
| Your character | Who they are: name, description, abilities, personality, goals, background and way of speaking. All optional. The narrator always gets it. |
| Genres and tags | See below |
| The world's own choices | For example, how much a mystery points out |
| Notes for the storyteller | Anything else, in plain words. They start with the author's notes, and the player can change or remove any of them. |

**Trying and doing.** Modes, above, says what can fail. Until checkpoint 4a builds the modes, the narrator's instructions stay as they are: an attempt can fail, and what the player describes as done has happened.

**What the player already wrote isn't told again.** The narrator adds what a move left out: skipped details, how an attempt turned out, a surprise, or an experience the player only named, such as "I stroll through the park". If the move is already detailed and nothing unexpected happens, the reply goes on from after it. The narrator never decides, speaks or invents major feelings for the player's character. This replaces the setting for control over the character, and the reply check stays.

**Clear is the default.** Everyday words and complete sentences. Unusual words are rare unless the story or its author calls for them.

**When wishes disagree,** the player's notes win over the author's, and both win over genres and tags.

**Characters are reusable.** The player keeps a library of their own, and one of them can start every new story. A world can offer ready-made ones. A story gets its own copy, so changing it there never changes the original. How powerful the hero is comes from the character, the world's facts and the notes, and not from a setting.

## Genres

The engine itself knows nothing about magic, swords or spaceships. All of that lives in a **world pack**, a folder people can edit and share.

**Genres and tags.** Each world has one main genre, optional further genres, and tags. A tag can be about anything useful: a trope, theme, setting, tone or pacing. It can say which with an optional type. The main genre sets the overall feel and the rest add flavor. They nudge the prose and events and are never hard rules: a comedy can have serious moments, and a romance can be funny. The narrator receives a short plain meaning for each, and the author's note on how to blend them and how far to go. The meanings are data (`packs/genres.yaml`, `packs/tags.yaml`), and worlds and players can add their own or change one.

**Choices.** A world can ask its own questions at the start, each with a list of answers and what each answer tells the narrator. Nothing else in the world may force one of them.

A world pack holds:

- World facts and rules, each with its own hardness
- Characters, each with a voice, wants, opinions and an attitude toward the player, and later their beliefs and relationships
- Things to track, such as gold, sanity, fuel or reputation
- Tone, writing style and opening scene
- Suggested settings, notes for the storyteller and ready-made characters to play

Build two packs from the start: an isekai comedy with an overpowered hero, and a modern murder mystery. If the mystery needs an engine change, something specific to the other world has leaked in. A mystery is also the hardest test of secrets and beliefs.

## Reader features

- **Why this sentence?** Click a passage to see the facts, beliefs and random draws the narrator was given. Hidden items appear as “1 hidden fact”. It shows what was in the prompt, not proof of what the model used.
- **Replay as someone else.** Rewrites a past scene using only what another character perceived and believed. It’s saved as a side text and never changes the story. It can expose secrets, so it asks first when spoilers are off.
- **Behind the curtain.** At the end of a story, or on request, shows the secrets, the dropped plans, what each character got wrong, and events the player never found.
- **Panels.** A paragraph with every line in square brackets shows as a panel: a status window, a phone screen or a ship's console. The engine doesn't know which. Any number in one that the engine tracks comes from recorded state.
- **Character card import.** Reads SillyTavern cards and turns their text into starting facts and beliefs for review.

## Data model

**Events are the only record of what is true.** Current state is rebuilt by replaying them from the start of the story to the current turn. Undo moves a pointer back, so nothing can be left behind.

| Stored in the story file | Holds |
| --- | --- |
| `nodes` | The turn tree: parent, reply, the facts the narrator was given. The parent link makes branches. |
| `moves` | What the player did and how it was judged, kept apart from the reply so versions can share it |
| `rolls` | Difficulty odds, story adjustment and reason, stakes, number drawn or skipped, result |
| `events` | Every change, tied to a node |
| `branches` | Name, current turn and furthest turn |
| `ooc_messages` | The out-of-character chat |

| Calculated from events | Holds |
| --- | --- |
| Tracked state | Who can act, where things are, who holds what, counts. Checked exactly by code. |
| Details | Every other fact, in plain words. Checked by a model. |
| Claims | Who said what, and who heard it |
| Beliefs | Holder, claim, certainty, source, since, until, and optionally whose belief it is about |
| Secrets | Truth, who knows, clues, clues shown, state |
| Plans | Chapter outline, character goals, threats, due time, status |
| Relationships | From, to, trust, affection, reason for the last change. One-way. |
| Story settings | Current values on this branch |

Every fact has a source, hardness, visibility and a list of who knows it. Saved nodes and events never change, so a later correction is a new node at the current turn.

Prompts, model costs and app settings go in a separate app database, because spending spans stories and shared files shouldn’t carry prompt logs. Snapshots can be added if replaying ever gets slow. It took about 0.1 seconds for 500 turns.

**Backups and the trash** are whole copies of story files, kept beside them on the player's computer.

- A story is copied before its format is upgraded, and without that copy there is no upgrade.
- While it is played, it is copied after a turn, at most every ten minutes. The newest five stay, and one for each of the last seven days it was played.
- Restoring one saves the story as it is now first, so it can be undone.
- A deleted chat waits in the trash for 30 days with everything that belongs to it, including its text in the log. Then, or when the player empties the trash, all of that is removed, and only the cost stays.

## Tech choices

- **Backend:** Python with FastAPI, because most AI libraries support Python first
- **Database:** SQLite, one file per story, easy to copy and share, plus one app database. A shared story file contains its secrets, so export says so.
- **Meaning search:** a SQLite vector extension with a small local embedding model
- **Frontend:** a small TypeScript web app that streams replies
- **World packs and prompts:** YAML and Markdown files
- **API keys:** kept in a local config file outside the repository, and never written to logs or exports

**Starting hardware:** begin with a paid API through OpenRouter, using only hosts that don’t train on prompts, since the current laptop has only integrated graphics. Move the small jobs to a local model first once a PC with a graphics card is available, then compare the narrator. Graphics memory (VRAM) matters most for local speed; ordinary RAM can run models too, but much more slowly.

Include a fake model that returns scripted replies, so most tests run free and offline.

## Build plan

Each milestone is done when its test passes. Claude Code receives them as three goals: goal 1 is milestones 1 and 2, goal 2 is milestones 3 and 4, and goal 3 is milestone 5. Goal 1 is the winter break target. The living world now comes right after checkpoint 4 of goal 1, before the rest of milestone 3.

| Milestone | Builds | Done when |
| --- | --- | --- |
| 1. Playable loop | Markup parser, narrator, streaming, turn tree, undo, branch, regenerate with a note, continue, write my part, out-of-character chat, model per job | A 20-turn story branched at turn 10 keeps both versions separate |
| 2. World state | Facts, extraction, checks, hardness, chance, item approval, settings, presets, session zero, spoiler-safe state panel | In 50 scripted turns, no dead character speaks and no missing item gets used |
| 3. Beliefs and secrets | Perception, character decisions, beliefs, planner, clues | In a 50-turn mystery, no character uses something they never perceived, and no secret shows early |
| 4. Living world | World moves, time skips, interruptions, threats, chapter outline, contradictions as plot | A three-week skip changes the world in ways the player can later discover |
| 5. Reader features | Why this sentence, replay, behind the curtain, card import, install guide, license | Someone else installs it and plays both world packs without help |

**Before planning the living world,** study how NarrativeEngine-P and Talemate do it, including what didn't work for them. The study also says how small beliefs, character decisions, the planner and story time can each be.

Long-term memory search arrives with milestone 3, once stories are long enough to need it.

**Left out for now:** voice, blind model comparison, maps, multiplayer and plugins.

## Agreed for later

Two parts are built, and say so. None of the rest belongs to the checkpoint that comes next.

**Session zero** can also help write the character, world facts, tags and notes, not only settings.

**What the player claims** (built in checkpoint 3a, with story mode's behavior). Item approval is no longer separate. One rule covers anything the player claims to have, know, be able to do or be connected to, judged against the character, the world and the notes.

| The claim is | What happens |
| --- | --- |
| New, and ordinary for this character | Accepted |
| New, and a significant advantage | Story mode accepts it. Roleplay mode asks: had it all along, try without it, or change the move. |
| Against recorded facts | World hardness decides |

- In story mode the player has the final say, as described under Modes.
- Until modes arrive in checkpoint 4a, accepting is what happens everywhere.
- A conflict with a hidden fact is never revealed.

**Ages as facts** (built in checkpoint 3a). They are recorded, and the rule on minors uses them. Any sign of under 18 counts, also one that is only said. A later claim to be older doesn't clear it.

**Story threads** (unscheduled). Track the open questions, promises, threats and goals a reader would expect to matter. Color isn't a thread.

- The more threads are open, the harder it is to start one.
- Pay off threads the player returns to, let ignored ones fade, and merge them when that fits what has been shown. Never force the player back.
- The player can pin or drop the ones their character knows about.
- The scene plan gets another try once tracked facts and threads exist.

**Endings** (unscheduled). Stories are endless by default. A switch starts an ending, and can be turned off again. The player chooses roughly how long it takes, and it never rushes. Afterward they can write an epilogue, continue or branch.

**Filters and sorting** for worlds and chats, including clicking a tag to filter by it.

**Scene cues.** After a reply, the AI may choose a mood, a background sound, a one-off sound, and whether the moment deserves an image. It picks from fixed lists, and code does the rest. Cues use only what the player can already see, so they never hint at a secret. Each type can be turned off.

- **Mood colors:** checkpoint 3b, as part of the extractor's call. Text must stay readable against its background, and reduced-motion settings are respected. A mood may change only the story colors in `web/src/tokens.css`.
- **Sound:** goal 2 or later. A library with clear reuse licenses, volume and mute controls, and off by default.
- **Images:** later. First a "Generate image" button with an optional request, then automatic images with a spending cap and consistent character looks.

**A story from your own idea** (checkpoint 4b). The player describes an idea in a few sentences, and gets a world from it that they can edit and that only they have. It is saved with their stories and never in this repository. Its secrets stay hidden until the player asks to see them. The full editor still comes later.

**World editor.** Every part of any world can be changed, including downloaded ones. Editing makes the player's own copy, so the original stays intact and updates never overwrite the player's changes. The editor hides secrets unless the player chooses to see them.

**Sharing worlds:** goal 3 or later. First import and export a world as one file, then import from a link, then an online browser.

- Every imported world is untrusted. It is data only and never code, with checks on size, file paths and image types.
- Its text must not be able to change settings, spending or safety rules.
- Each world carries an author, license, version and content notes.

## Open decisions

- [ ] Project name
- [x] License: AGPL-3.0 (approved December 30, 2026)
- [x] Models: DeepSeek V4.1 Flash, Gemma 4 31B and GLM-5.3, with a $10 monthly limit (approved December 30, 2026)
