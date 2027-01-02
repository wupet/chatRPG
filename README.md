# Storytelling engine

A self-hosted, text-only engine for roleplay and storytelling in any genre. The project has no final name yet.

It is at checkpoint 2b of [goal 1](docs/goal-1.md): you can choose a world and adjust how its story is told, play, undo, branch, edit and rewrite, close the app and carry on later. The [guide](docs/guide.md) explains the controls. See [progress](docs/progress.md) for what works, and [the design](docs/design.md) for where it is going.

## Play

You need [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org) 22 or later.

```sh
uv run play
```

The first start builds the page, then opens it at http://127.0.0.1:8420. Only this computer can reach it.

It starts with a practice model that is free, works offline and gives scripted replies. For a real one, open Settings. It shows which file to paste an [OpenRouter](https://openrouter.ai/settings/keys) key into, what you have spent this month and where it stops.

Stories, settings and the key live in your user folder, not here: `%LOCALAPPDATA%\chatRPG` on Windows, `~/Library/Application Support/chatRPG` on macOS and `~/.local/share/chatRPG` on Linux. A `.story` file holds a whole story, so you can copy it. The app also keeps its own copies in `backups`, and deleted chats in `trash` for 30 days. `app.db` holds a log of every prompt and reply.

## Work on it

```sh
uv sync
npm ci --prefix web
git config core.hooksPath .githooks              # scan for keys before each commit
uv run python scripts/check.py                   # lint, types and fast tests
uv run python scripts/check.py --full            # everything, including the browser tests
uv run python scripts/evidence.py --all          # prove the goal checks and update features.json
uv run python scripts/api_types.py               # after changing the API
uv run python scripts/compare.py                 # blind comparison of replies, if you have pairs
uv run python scripts/flags.py                   # the replies you flagged while playing
```

The browser tests need `npx playwright install chromium` once, run inside `web`. No test can reach a real model.

## License

[AGPL-3.0](LICENSE)
