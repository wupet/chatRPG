# Progress

Checkpoint 1 is merged. Checkpoint 1b, the design pass, is waiting for Peter to review. Checkpoint 2 must not start before that. `features.json` holds the status of each goal check, and `docs/evidence/` holds the output behind it.

## Checkpoint 1b: design pass

**Works, with tests**

- Pages for worlds, one world's details, chats, settings and the guide. Worlds and chats can be searched.
- A model per chat, with a default for new chats.
- Renaming, suggested names, and deleting a chat along with its logged text. Its cost stays in the total.
- Text size, interface size, story font, light or dark, and the sidebar are remembered.
- Drawn covers for worlds without one, and panels for status windows.
- At the bottom of a chat, the last line sits clear of the text box.
- Chats made by checkpoint 1 open, play on and can be deleted. The test uses real files made by that version, in `tests/fixtures/checkpoint-1`.

**Not done**

- **Neither world has a `secrets.yaml`.** An attempt to have one written out of Peter's sight was stopped by a safety filter, and it wasn't retried. The loader, its checks and the leak test are ready. The files are needed before checkpoint 3's reveal step.
- The new world hasn't been played with a real model.

## Checkpoint 1: thin slice

- Start, send, stream, close, reopen, stop, retry and change a move. Two tabs can't overwrite each other.
- The monthly limit is checked before each call, at the call's worst-case price.
- The enforced rules: denied key file, key scan before commits, no network in tests, Stop hook, genre word scan, and the GitHub rule for main.
- Real model: two turns with DeepSeek V4.1 Flash on DeepInfra. First word on the page after 0.9 and 1.5 seconds, 2,350 tokens in, 430 out, $0.0003 in all. Two turns are too few for a reliable median. Gemma and GLM haven't been tried.

## For the next checkpoint

- Story file: `engine/story/schema.py` holds the migrations, and `engine/appdb.py` those of `app.db`. Add a new one and never edit an old one. Test it on the checkpoint 1 fixture.
- One branch, "Main", is assumed: `StoryFile` uses the branch with ID 1.
- `plan.md` section 9 says where the new controls go.
- Moves are shown exactly as typed. The narrator is asked for plain prose until the markup parser exists.
- Practice model: `[slow]`, `[drop]`, `[fail]`, `[empty]` or `[cut]` in a move causes that problem.
- GLM-5.3 always reasons, so watch its time to the first word and its cost.
