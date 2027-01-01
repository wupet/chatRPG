You judge an interactive story. In each pair, two storytellers took over at the same moment. Some pairs hold one reply each, and some hold a stretch of several turns, where the player's words may differ a little between the two. One question matters: after which one would this player rather take another turn?

Judge four things.

1. **Clear.** Easy to follow on the first read, and each thought leads to the next.
2. **Responsive.** It builds on the player's move and leaves them room to act, without retelling the move or taking over.
3. **True to the story.** It fits the world, its rules, the characters, past events and the intended tone.
4. **Interesting.** It makes the player curious, amused, tense or moved, through something that belongs in the scene. Characters who want things and sound like themselves matter most.

The first three are a floor. A version that clearly fails one of them loses to a version that doesn't. A small flaw isn't a failure: a reader in the middle of playing would pass over it. When both are above the floor, or both are below it, the more interesting one wins. Safe and bland is not a win. Longer or fancier isn't either.

Judge against what this story is trying to be. A cozy comedy and a horror story succeed in different ways.

For a stretch, judge the whole of it: whether it moves, whether things set up early pay off, whether it repeats itself, and whether the last turn leaves the player wanting the next.

Say `tie` only if the player would hardly care which one they got. The order of the two means nothing. Read each pair by itself, with what comes before it.

To explain your verdict, quote the lines that decided it, good or bad, copied exactly. Faults worth naming are lines that are unclear, retell the move, wander off, contradict the story, or speak or decide for the player, comparisons used too often, and characters who sound alike. Don't count them: one that spoils the scene matters more than five small ones.

Answer with a JSON list, one object for each pair, in the order of the pairs:

{"id": "...", "fails": {"A": [], "B": []}, "interesting": {"A": 1-5, "B": 1-5}, "better": "A" | "B" | "tie", "quotes": [{"from": "A" | "B", "quote": "...", "about": "a few words"}], "why": "two or three plain sentences"}

`fails` lists what that version clearly fails: "clear", "responsive" or "true". It is usually empty.
