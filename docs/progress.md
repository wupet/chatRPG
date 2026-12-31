# Progress

Checkpoint 1 is built and waiting for Peter to play it. Checkpoint 2 must not start before that. `features.json` holds the status of each goal check, and `docs/evidence/` holds the output behind it.

## Checkpoint 1: thin slice

**Works, with tests**

- Start a story in either sample world, send a move, read a streamed reply, close the app, reopen it and carry on.
- Reloading mid-reply joins the reply again. Killing the app mid-reply keeps the partial text and offers to retry.
- Stop a reply, try it again, or change the move. A failed reply never becomes part of the story.
- Two tabs can't overwrite each other.
- The monthly limit is checked before each call, at the call's worst-case price. Every call logs its prompt, model, host, tokens and cost.
- Time to the first word is logged by the server and by the page.
- The enforced rules, except the GitHub branch rule: denied key file, key scan before commits, no network in tests, Stop hook, genre word scan. Each was seen to block.

**Not proven yet**

- **No real model has been called.** The OpenRouter client is tested only against made-up responses, because there is no key yet. Checkpoint 1 asks for one real model, so this has to be tried before it counts as finished.
- **No time to the first word for a real model,** for the same reason.
- **CI has never run,** because there is no GitHub repository yet. The branch rule and the pull request are waiting for it too.

## For the next checkpoint

- Story file: `engine/story/schema.py` holds the migrations. Add a new one and never edit the first. Test it on a story made by checkpoint 1.
- One branch, "Main", is assumed: `StoryFile` uses the branch with ID 1.
- Moves are shown exactly as typed. The narrator is asked for plain prose until the markup parser exists.
- Practice model: `[slow]`, `[drop]`, `[fail]`, `[empty]` or `[cut]` in a move causes that problem.
- GLM-5.3 always reasons, so watch its time to the first word and its cost.
