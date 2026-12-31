// Content and behaviour shared by the three directions. Mockup only: nothing here is app code.
const q = new URLSearchParams(location.search);
const theme = q.get("theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
const view = q.get("view") || "worlds", later = q.get("later") === "1", many = q.get("many") === "1";
document.documentElement.dataset.theme = theme;
document.documentElement.classList.toggle("later", later);
const go = (to) => { const n = new URLSearchParams(q); n.set("view", to); return "?" + n; };

const P = {
  back: "M15 5l-7 7 7 7", up: "M12 19V5M6 11l6-6 6 6", more: "M5 12h.01M12 12h.01M19 12h.01", plus: "M12 5v14M5 12h14",
  worlds: "M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  chats: "M4 5h16v11H9l-5 4z", settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5", undo: "M8 5L4 9l4 4M4 9h10a5 5 0 010 10h-3", redo: "M16 5l4 4-4 4M20 9H10a5 5 0 000 10h3",
  edit: "M4 20l1-4L16 5l3 3L8 19zM14 7l3 3", again: "M19 8a8 8 0 10.8 6M19 3v5h-5", prev: "M14 6l-6 6 6 6", next: "M10 6l6 6-6 6", branch: "M7 5v14M7 13c6 0 10-1 10-6M7 5h.01M7 19h.01M17 6h.01",
  ask: "M10 4H4v16h9M7 8h3M7 12h2M13 5h8v7h-4l-3 3v-3h-1z", trash: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13", info: "M12 11v5M12 8h.01M12 3a9 9 0 100 18 9 9 0 000-18z", down: "M6 9l6 6 6-6" };
const icon = (n) => `<svg class="i ${n === "more" ? "dots" : ""}" viewBox="0 0 24 24" aria-hidden="true"><path d="${P[n]}"/></svg>`;
const ib = (n, label, cls = "") => `<button type="button" class="ib ${cls}" aria-label="${label}" data-tip="${label}">${icon(n)}</button>`;

// A cover for worlds that don't bring one: a few shapes chosen by the world's name.
function generated(name) {
  let h = 7; for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const r = () => ((h = (h * 1103515245 + 12345) >>> 0) >>> 8) / 16777216, hue = Math.floor(r() * 360);
  const c = (l, d = 0) => `hsl(${(hue + d) % 360} 38% ${l}%)`; let s = "";
  for (let i = 0; i < 5; i++) s += `<circle cx="${Math.round(r() * 1200)}" cy="${Math.round(350 + r() * 550)}" r="${Math.round(150 + r() * 260)}" fill="${c(28 + i * 9, i * 14)}"/>`;
  return "data:image/svg+xml," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 900" preserveAspectRatio="xMidYMid slice"><rect width="1200" height="900" fill="${c(20)}"/>${s}</svg>`);
}
const W = [
  { id: "isekai", title: "The Guild Says I'm Level Nine", cover: "covers/isekai.svg", tags: ["Isekai", "Comedy", "Overpowered hero"], summary: "You were reborn at level 9,999. The guild's gauge only has room for one digit, and the power had to come from someone." },
  { id: "mystery", title: "The Last Lot", cover: "covers/mystery.svg", tags: ["Mystery", "Modern", "Slow burn"], summary: "An auctioneer dies minutes before the sale. Nobody has left the building, and everyone wanted something in the catalogue." },
  ...(many ? [["Night Ferry", ["Romance", "Modern"], "Two strangers share the last cabin on a crossing that takes longer than it should."], ["Cold Orbit", ["Science fiction", "Survival"], "Six crew, four working suits and a rescue ship that has stopped answering."], ["Orchard Year", ["Cosy", "Small town"], "You inherit a failing orchard and the neighbours' opinions about it."], ["The Quiet Floor", ["Horror", "Office"], "The lift stops at a floor that your building doesn't have."]].map(([title, tags, summary]) => ({ id: title, title, tags, summary, cover: generated(title) })) : []),
];
const C = [
  { w: W[0], when: "Just now", turns: 4, model: "DeepSeek V4.1 Flash", last: "“He'll be charming,” she says. “Don't believe it. And don't tell him it was you until I've decided whether it was.”" },
  { w: W[1], when: "Yesterday", turns: 12, model: "GLM-5.3", last: "The ledger is open at the right page, which is how you know someone wanted you to read it." },
  { w: W[1], when: "Dec 27", turns: 3, model: "Practice model", last: "Priya turns the key over twice before she answers." },
];
const S = [
  { r: ["The goddess of arrivals is eating lunch at her desk when you die.", "“Elevator inspector,” she reads, turning a page with her elbow. “Pushed a stranger clear, very noble, very flat. Any preferences for next time?” She types while she chews. Something under the desk begins to smoke. She looks at the screen, then at you, then very slowly turns the screen away.", "“That's fine,” says Ilvane. “That's a normal number.”", "[Level: 9,999]\n[Strength: 9,999]\n[Condition: Slightly confused]", "Now you stand at the front counter of the Adventurers' Guild in Lowmarket, with grass in your hair and one hand on the gauge. The crystal hums, shudders and settles on a single bright digit."] },
  { m: "I look at the 9 and ask, as politely as I can, whether the gauge has room for more digits.", r: ["The hall goes quiet, and then it doesn't. Someone laughs into a mug.", "“More digits,” repeats Brisa Fenn, the clerk. Her badge is crooked and her handwriting is perfect. “The highest reading we've ever had was an 8, sir, and they built him a fountain.” She stamps a grey card. “Nine. Congratulations. That's porter grade until someone recalibrates it.”", "But she doesn't let go of the card. She is looking at the crystal, where a crack as thin as a hair has started at the base and is still climbing."] },
  { m: "I take the card, thank her, and quietly put my thumb over the crack.", r: ["The crack stops. So does the humming, and so, for one long second, does every lamp in the hall.", "When they come back, Brisa has written nothing down. “Broken gauge,” she tells the room, loudly. Then, to you, without moving her lips: “Back door. Ten minutes. Bring the thumb.”"] },
  { m: "I wait by the back door. “Before you ask, I don't know what I am either. I inspected elevators.”", r: ["“I don't care what you are.” She has a second card in her hand, old and soft at the corners. “I care that it's the same day.”", "It belongs to Aldous Fenn. Her brother held level 8 for eleven years. This morning, at the hour you landed in a turnip field outside the walls, he sat down in his own kitchen and couldn't lift the kettle.", "[Aldous Fenn]\n[Level: 1]", "“So,” says Brisa. “You're going to tell me that's a coincidence. And then you're going to come and meet him.”"] },
  { m: "I go with her. On the way I try not to use any strength at all, not even on the gate.", r: ["It is harder than it sounds. You hold the gate like an egg, and it still comes off in your hand.", "“That's the third thing this morning,” Brisa says. She takes the gate from you, props it against the wall and knocks on a blue door. Behind it someone is laughing too loudly, the way people do when they've dropped something and don't want help.", "“He'll be charming,” she says. “Don't believe it. And don't tell him it was you until I've decided whether it was.”"] },
];
const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const prose = (ps) => ps.map((p) => (/^\[/.test(p) ? `<p class="window">${p.split("\n").map((l) => `<span>${esc(l.slice(1, -1))}</span>`).join("")}</p>` : `<p>${esc(p)}</p>`)).join("");
const versions = `<div class="after cp2">${ib("prev", "Previous version")}<span>2 of 3</span>${ib("next", "Next version")}${ib("again", "Write it again")}</div>`;
const turns = (move) => S.map((t, n) => `<article class="turn">${t.m ? move(t.m) : ""}<div class="reply">${prose(t.r)}</div>${n === S.length - 1 ? versions : ""}</article>`).join("");
const composer = `<form class="composer"><textarea rows="1" aria-label="Your move" placeholder="What do you do?"></textarea><div class="tools"><button type="button" class="chip">DeepSeek V4.1 Flash ${icon("down")}</button><button type="button" class="chip cp2" aria-label="Ask outside the story" data-tip="Ask outside the story">${icon("ask")}<span class="wide">Ask outside the story</span><span class="narrow">Ask outside</span></button><button class="send" aria-label="Send" data-tip="Send" disabled>${icon("up")}</button></div></form>`;
const history = `<span class="history cp2"><button type="button" class="chip">${icon("branch")} Main ${icon("down")}</button>${ib("undo", "Undo")}${ib("redo", "Redo")}</span>`;
const menu = `<details class="menu"><summary class="ib" aria-label="Chat details" data-tip="Chat details">${icon("more")}</summary><div class="pop">
  <dl><dt>World</dt><dd>${W[0].title}</dd><dt>Turns</dt><dd>4</dd><dt>Started</dt><dd>Today</dd><dt>Spent</dt><dd>$0.001</dd></dl>
  <label>Text size <input type="range" min="15" max="22" value="17" oninput="document.documentElement.style.setProperty('--text',this.value/16+'rem')"></label>
  <button type="button" class="danger">${icon("trash")} Delete chat</button></div></details>`;

function boot(views) {
  document.body.innerHTML = views[view](); document.body.className = view;
  document.addEventListener("click", (e) => document.querySelectorAll("details.menu[open]").forEach((d) => d.contains(e.target) || (d.open = false)));
  const f = document.querySelector(".composer"); if (!f) return;
  const box = f.querySelector("textarea"), send = f.querySelector(".send"), list = document.querySelector(".turns");
  const size = () => { send.disabled = !box.value.trim(); box.style.height = "auto"; box.style.height = box.scrollHeight + "px"; };
  box.oninput = size; box.onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); f.requestSubmit(); } };
  f.onsubmit = (e) => { e.preventDefault(); if (!box.value.trim()) return;
    list.insertAdjacentHTML("beforeend", `<article class="turn">${views.move(esc(box.value.trim()))}<div class="reply"><p class="writing"><i></i><i></i><i></i></p></div></article>`);
    const t = list.lastElementChild; box.value = ""; size(); const down = () => { const m = document.querySelector("[data-scroll]"); m.scrollTo({ top: m.scrollHeight, behavior: "smooth" }); }; down();
    setTimeout(() => (t.querySelector(".reply").innerHTML = "<p>Brisa considers this. “That,” she says at last, “is the first sensible thing you've said all day.” (This reply is part of the mockup.)</p>", down()), 1400); };
  const main = document.querySelector("[data-scroll]") || document.scrollingElement; requestAnimationFrame(() => (main.scrollTop = main.scrollHeight));
}
