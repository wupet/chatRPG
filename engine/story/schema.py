"""The story file's tables. Each migration takes a file from one version to the next.

SQLite itself enforces the rules that matter most, so a bug in the code above it is refused
instead of saved.
"""

APPLICATION_ID = 0x53544F52  # marks a SQLite file as one of our stories

MIGRATIONS: list[str] = [
    """
    CREATE TABLE story (
        id           INTEGER PRIMARY KEY CHECK (id = 1),
        title        TEXT NOT NULL,
        pack_id      TEXT NOT NULL,
        pack_name    TEXT NOT NULL,
        pack_version TEXT NOT NULL,
        created_at   TEXT NOT NULL
    ) STRICT;

    CREATE TABLE nodes (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        parent_id   INTEGER REFERENCES nodes (id) ON DELETE RESTRICT,
        kind        TEXT NOT NULL CHECK (kind IN ('root', 'turn', 'edit')),
        move_id     INTEGER REFERENCES moves (id) ON DELETE RESTRICT,
        reply_text  TEXT NOT NULL,
        facts_given TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(facts_given)),
        created_at  TEXT NOT NULL,
        CHECK ((kind = 'root') = (parent_id IS NULL)),
        CHECK ((kind = 'turn') = (move_id IS NOT NULL))
    ) STRICT;
    CREATE UNIQUE INDEX nodes_one_root ON nodes (kind) WHERE kind = 'root';
    CREATE INDEX nodes_parent ON nodes (parent_id);

    CREATE TABLE moves (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        parent_id     INTEGER NOT NULL REFERENCES nodes (id) ON DELETE RESTRICT,
        raw_input     TEXT NOT NULL,
        status        TEXT NOT NULL CHECK (status IN ('running', 'interrupted', 'failed', 'done')),
        partial_reply TEXT NOT NULL DEFAULT '',
        problem       TEXT,
        created_at    TEXT NOT NULL
    ) STRICT;
    -- At most one move per story is unfinished, so two can never run at once.
    CREATE UNIQUE INDEX moves_one_open ON moves (status <> 'done') WHERE status <> 'done';

    CREATE TABLE events (
        id       INTEGER PRIMARY KEY AUTOINCREMENT,
        node_id  INTEGER NOT NULL REFERENCES nodes (id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        type     TEXT NOT NULL,
        version  INTEGER NOT NULL,
        payload  TEXT NOT NULL CHECK (json_valid(payload)),
        UNIQUE (node_id, position)
    ) STRICT;

    CREATE TABLE branches (
        id   INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        head INTEGER NOT NULL REFERENCES nodes (id) ON DELETE RESTRICT,
        tip  INTEGER NOT NULL REFERENCES nodes (id) ON DELETE RESTRICT
    ) STRICT;

    CREATE TRIGGER nodes_never_change BEFORE UPDATE ON nodes
        BEGIN SELECT RAISE(ABORT, 'saved turns never change'); END;
    CREATE TRIGGER events_never_change BEFORE UPDATE ON events
        BEGIN SELECT RAISE(ABORT, 'saved events never change'); END;
    CREATE TRIGGER moves_done_never_change BEFORE UPDATE ON moves WHEN OLD.status = 'done'
        BEGIN SELECT RAISE(ABORT, 'finished moves never change'); END;
    """,
    # Branches, versions, notes, and the chat about the story.
    """
    ALTER TABLE story ADD COLUMN branch_id INTEGER NOT NULL DEFAULT 1;
    -- 1 for a branch that undo and then writing something else left behind.
    ALTER TABLE branches ADD COLUMN kept INTEGER NOT NULL DEFAULT 0;
    -- Versions of one turn share the ID of the first. Empty means that this is the first.
    ALTER TABLE nodes ADD COLUMN version_of INTEGER;

    ALTER TABLE moves ADD COLUMN kind TEXT NOT NULL DEFAULT 'say'
        CHECK (kind IN ('say', 'continue'));
    -- The turn this move writes again. The note asks for something different this time.
    ALTER TABLE moves ADD COLUMN replaces INTEGER;
    ALTER TABLE moves ADD COLUMN note TEXT NOT NULL DEFAULT '';

    CREATE TABLE ooc_messages (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        author     TEXT NOT NULL CHECK (author IN ('player', 'guide')),
        text       TEXT NOT NULL,
        proposal   TEXT CHECK (proposal IS NULL OR json_valid(proposal)),
        decision   TEXT CHECK (decision IN ('accepted', 'declined'))
    ) STRICT;
    """,
    # What was planned before a reply, and the lines of it that were changed because they spoke or
    # decided for the player's character.
    """
    ALTER TABLE nodes ADD COLUMN plan TEXT CHECK (plan IS NULL OR json_valid(plan));
    ALTER TABLE nodes ADD COLUMN repairs TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(repairs));
    """,
    # The story's memory is in the events. Besides them: what didn't fit into the narrator's
    # prompt, and what a move clashed with and whether the player sent it anyway.
    """
    ALTER TABLE nodes ADD COLUMN left_out TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(left_out));
    ALTER TABLE moves ADD COLUMN ruling TEXT CHECK (ruling IS NULL OR json_valid(ruling));
    """,
]
