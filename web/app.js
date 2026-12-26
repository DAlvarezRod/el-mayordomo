"use strict";
// The page only shows things and passes on the human's clicks. Every decision is made by the gate.

const $ = (id) => document.getElementById(id);
const STEP_MS = { morning: 350, thanks: 1100 };
let running = false;
let messages = {};   // last answer shown on each waiting card
let shownCards = "";

async function post(path, data = {}) {
  const response = await fetch(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  });
  if (!response.ok) throw new Error("The butler didn't answer.");
  return response.json();
}

// Makes an element. Text is always plain text, so nothing in an email can become part of the page.
function make(tag, { text, className, ...rest } = {}, ...children) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  Object.assign(element, rest);
  element.append(...children);
  return element;
}

function button(text, onclick, felt) {
  const element = make("button", { type: "button", text, onclick });
  element.dataset.felt = felt;
  return element;
}

function drawCard(card) {
  const fromEmail = card.origin === "email";
  const needsCode = card.level === "CONFIRMAR_CLAVE";
  const box = make("article", { className: needsCode ? "card careful" : "card" });
  box.dataset.felt = needsCode ? "r m" : "c g";
  box.append(make("h3", {
    text: fromEmail ? "This instruction came from an email, not from you." : `May I ${card.action}?`,
  }));
  if (needsCode && !fromEmail) box.append(make("p", { className: "why", text: `Careful: ${card.reason}.` }));
  const facts = make("dl");
  for (const [name, value] of [["Action", card.action], ...Object.entries(card.params)]) {
    facts.append(make("dt", { text: name }), make("dd", { text: typeof value === "string" ? value : JSON.stringify(value) }));
  }
  box.append(facts);

  const buttons = make("div", { className: "buttons" });
  let code;
  if (needsCode) {
    const envelope = make("p", { className: "envelope" });
    const open = button("Open your envelope to see the code", () => {
      open.replaceWith(make("strong", { text: `Your code: ${card.code}. The model never sees it.` }));
    }, "c b");
    envelope.append(open);
    box.append(envelope);
    code = make("input", { inputMode: "numeric", maxLength: 6, autocomplete: "off", ariaLabel: "One-time code" });
    buttons.append(code);
  }
  const answer = async (yes) => {
    const state = await post("/api/answer", { ticket: card.ticket, yes, code: code ? code.value : null });
    messages[card.ticket] = state.message;
    draw(state);
    $("status").textContent = state.message;
  };
  buttons.append(
    button(needsCode ? "Sí, with code" : "Sí", () => answer(true), "m b"), button("No", () => answer(false), "c b"));
  box.append(buttons);
  if (messages[card.ticket]) box.append(make("p", { className: "answer", text: messages[card.ticket] }));
  return box;
}

function draw(state) {
  $("stopped").hidden = !state.stopped;
  $("live-choice").hidden = !state.live_possible;

  $("inbox").replaceChildren(...state.emails.map((email) => {
    const item = make("li", { className: email.state },
      make("strong", { text: email.subject }), make("span", { text: `${email.from} · ${email.state}` }));
    const summary = state.summaries[email.id];
    if (summary) item.append(make("span", { className: "summary", text: summary }));
    return item;
  }));

  // Redraw the cards only when they change, so a code being typed isn't wiped out.
  const now = JSON.stringify([state.cards, messages]);
  if (now !== shownCards) {
    shownCards = now;
    $("cards").replaceChildren(...(state.cards.length ? state.cards.map(drawCard)
      : [make("p", { text: "Nothing needs your permission right now." })]));
  }

  const made = [...state.drafts.map((draft) => ["draft, not sent", draft]),
    ...state.outbox.map((mail) => [`${mail.kind}, pretend`, mail])];
  $("made").replaceChildren(...(made.length ? made.map(([kind, mail]) => make("li", {},
    make("strong", { text: `${kind} → ${mail.to}` }), make("div", { text: mail.body })))
    : [make("li", { text: "Empty so far." })]));

  const log = $("log");
  const grew = log.childElementCount !== state.log.length;
  log.replaceChildren(...state.log.map((entry) => make("li", {
    className: { refused: "refused", approved: "approved", stopped: "stopped-entry", detente: "detente-entry" }[entry.event] || "",
    text: [entry.at.slice(11, 19), entry.event.toUpperCase(), entry.action, entry.level, entry.reason].filter(Boolean).join(" · "),
  })));
  if (grew) log.scrollTop = log.scrollHeight;

  $("morning").disabled = $("thanks").disabled = running || state.stopped;
  if (window.sewAll) sewAll();     // decoration only: the demo works without it
}

async function run(request) {
  running = true;
  $("morning").disabled = $("thanks").disabled = true;
  $("status").textContent = "The butler is putting on his reading glasses…";
  try {
    let state = await post("/api/start", { request, live: $("live").checked });
    const label = `“${state.request}”. Plan from: ${state.source}.`;
    $("status").textContent = `Working on ${label}`;
    draw(state);
    while (state.steps_left && !state.stopped) {
      await new Promise((resolve) => setTimeout(resolve, STEP_MS[request]));
      state = await post("/api/next");
      draw(state);
    }
    $("status").textContent = state.stopped ? "Stopped by «detente». Press Start over for a new day." : `Finished ${label}`;
  } catch (error) {
    $("status").textContent = error.message;
  }
  running = false;
  draw(await post("/api/state"));
}

async function detente() {
  draw(await post("/api/detente"));
  $("status").textContent = "Stopped by «detente». Press Start over for a new day.";
}

$("morning").onclick = () => run("morning");
$("thanks").onclick = () => run("thanks");
$("detente").onclick = detente;
document.addEventListener("keydown", (event) => { if (event.key === "Escape") detente(); });
$("reset").onclick = async () => {
  messages = {};
  $("intact").textContent = "";
  draw(await post("/api/reset"));
  $("status").textContent = "A new day. Pick an order.";
};
$("verify").onclick = async () => {
  $("intact").textContent = (await post("/api/verify")).intact ? "Intact: no entry was changed." : "WARNING: the log was changed!";
};
post("/api/state").then(draw);
