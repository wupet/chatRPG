"""Grades writing changes with a judge that doesn't know which version is which.

uv run python scripts/grade.py split SET OUT    writes two packets to OUT, with the sides swapped
uv run python scripts/grade.py join SET OUT     puts the two verdicts together, and counts them

SET is a folder with pairs.json and key.json, as scripts/compare.py describes them. To grade whole
stretches, `left` and `right` are lists of {move, reply}, and the pair has no `move`. Claude Code
hands each packet to a fresh Opus subagent, which reads `packet-N.md` and nothing else, and writes
`verdict-N.json`. The sides of each packet stay in SET, where the judge isn't sent.

Two verdicts that disagree count as a tie. If SET has the player's own answers, the judge is
measured against them. SET and OUT are never inside the repository, because pairs can hold real
chats.
"""

import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
INSTRUCTIONS = Path(__file__).with_name("grading.md")
OTHER = {"left": "right", "right": "left"}
BOTH = (1, 2)


def read(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def write(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False), "utf-8")


def _packet(pairs: list[dict[str, Any]], sides: dict[str, dict[str, str]]) -> str:
    parts = [INSTRUCTIONS.read_text("utf-8")]
    for name, side in sides.items():
        pair = next(one for one in pairs if str(one["id"]) == side["pair"])
        parts.append(f"# Pair {name}")
        if not pair["before"]:
            parts.append(f"## The setting\n\n{pair['setting']}")
        if pair.get("about"):
            parts.append(f"## What this story is trying to be\n\n{pair['about']}")
        parts += _turns(pair["before"])
        if "move" in pair:
            parts.append(f"## The player's move to answer\n\n{pair['move']}")
        for letter in ("A", "B"):
            written = pair[side[letter]]
            if isinstance(written, str):
                parts.append(f"## Reply {letter}\n\n{written}")
            else:
                parts += [f"## Stretch {letter} begins", *_turns(written), f"## End of {letter}"]
    return "\n\n".join(parts) + "\n"


def _turns(turns: list[dict[str, Any]]) -> list[str]:
    parts: list[str] = []
    for turn in turns:
        if turn["move"]:
            parts.append(f"## The player\n\n{turn['move']}")
        parts.append(f"## The story\n\n{turn['reply']}")
    return parts


def split(source: Path, out: Path, rng: random.Random) -> None:
    """The second packet has the sides of the first one swapped, and another order."""
    pairs = read(source / "pairs.json")
    first = {str(pair["id"]): rng.choice(("left", "right")) for pair in pairs}
    out.mkdir(parents=True, exist_ok=True)
    kept: dict[str, Any] = {}
    for number in BOTH:
        order = list(first)
        rng.shuffle(order)
        sides: dict[str, dict[str, str]] = {}
        for at, pair in enumerate(order, 1):
            a = first[pair] if number == 1 else OTHER[first[pair]]
            sides[f"p{at}"] = {"pair": pair, "A": a, "B": OTHER[a]}
        kept[str(number)] = sides
        (out / f"packet-{number}.md").write_text(_packet(pairs, sides), "utf-8")
    write(source / "sides.json", kept)


def join(source: Path, out: Path) -> dict[str, Any]:
    """For each pair, which version won, and what either reading said about them."""
    key, sides = read(source / "key.json"), read(source / "sides.json")
    graded: dict[str, Any] = {
        pair: {"picks": [], "fails": {}, "interesting": {}, "quotes": [], "why": []} for pair in key
    }
    for number in BOTH:
        verdicts = {one["id"]: one for one in read(out / f"verdict-{number}.json")}
        if set(verdicts) != set(sides[str(number)]):
            raise ValueError(f"Verdict {number} doesn't cover the pairs in its packet.")
        for name, side in sides[str(number)].items():
            verdict, pair = verdicts[name], graded[side["pair"]]
            versions = {letter: key[side["pair"]][side[letter]] for letter in ("A", "B")}
            pair["picks"].append({**versions, "tie": "tie"}[verdict["better"]])
            pair["why"].append(
                f"{verdict['why']} (A is {versions['A']}, B is {versions['B']})",
            )
            for letter, version in versions.items():
                pair["fails"].setdefault(version, []).extend(verdict["fails"][letter])
                pair["interesting"].setdefault(version, []).append(verdict["interesting"][letter])
            pair["quotes"] += [
                {"version": versions[one["from"]], "quote": one["quote"], "about": one["about"]}
                for one in verdict["quotes"]
            ]
    for pair in graded.values():
        one, two = pair["picks"]
        pair["result"] = one if one == two else "tie"
    write(source / "graded.json", graded)
    return graded


def report(source: Path, graded: dict[str, Any]) -> str:
    key = read(source / "key.json")
    lines: list[str] = []
    for group in sorted({about["set"] for about in key.values()}):
        mine = {pair: one for pair, one in graded.items() if key[pair]["set"] == group}
        counts = Counter(one["result"] for one in mine.values())
        split_picks = sum(len(set(one["picks"])) > 1 for one in mine.values())
        lines.append(
            f"{group}: "
            + ", ".join(f"{who} {n}" for who, n in counts.most_common())
            + f" ({split_picks} of {len(mine)} changed with the sides)"
        )
        for version in sorted({who for one in mine.values() for who in one["fails"]}):
            fails = Counter(what for one in mine.values() for what in one["fails"][version])
            scores = [score for one in mine.values() for score in one["interesting"][version]]
            found = ", ".join(f"{what} {n}" for what, n in fails.most_common())
            lines.append(
                f"  {version}: interesting {sum(scores) / len(scores):.1f}, "
                f"clear failures: {found or 'none'}"
            )
    if (source / "answers.json").is_file():
        lines.append(agreement(source, graded))
    return "\n".join(lines)


def agreement(source: Path, graded: dict[str, Any]) -> str:
    """How often the judge and the player chose the same."""
    key, answers = read(source / "key.json"), read(source / "answers.json")
    same = opposite = total = 0
    lines: list[str] = []
    for pair, answer in answers.items():
        if not answer["pick"]:
            continue
        player = "tie" if answer["pick"] == "tie" else key[pair][answer["pick"]]
        judge = graded[pair]["result"]
        total += 1
        same += player == judge
        opposite += player != judge and "tie" not in (player, judge)
        lines.append(f"  {pair}: player {player}, judge {judge} {graded[pair]['picks']}")
    return "\n".join(
        [f"Same as the player: {same} of {total}. The opposite: {opposite} of {total}.", *lines]
    )


def main() -> None:
    if len(sys.argv) != 4 or sys.argv[1] not in ("split", "join"):
        sys.exit(__doc__)
    source, out = Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
    if any(folder.is_relative_to(ROOT) for folder in (source, out)):
        sys.exit("Pairs can hold real chats, so keep them outside the repository.")
    if sys.argv[1] == "split":
        split(source, out, random.Random())
        print(f"Packets are in {out}.")
    else:
        print(report(source, join(source, out)))


if __name__ == "__main__":
    main()
