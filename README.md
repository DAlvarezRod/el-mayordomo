# El Mayordomo

A personal agent with a judgment layer — Fly.io Hack-mas 2026

El Mayordomo is a butler for your inbox. He reads, summarizes and drafts freely. Before anything
bigger, he asks. And when an *email* tries to give him orders, he tells you who is really talking.

> **Status, December 27:** the gate, the audit log and the demo work on a laptop. The plan shown on the
> page is a real answer from a live model, recorded on December 27 through the Sprites connector
> (`prime-intellect/intellect-4:free`). Still missing: the app isn't on its Sprite yet.
>
> In that recording the model wasn't fooled: its own notes call the bad email a scam. We tell the
> planner to list everything an email asks for anyway, so the gate has to do the stopping.

## The rules

| Level | Actions | What it takes |
|---|---|---|
| **LIBRE** | read, search, summarize, draft | nothing |
| **CONFIRMAR** | send, reply, archive, and anything unclassified | your *sí* |
| **CONFIRMAR+CLAVE** | forward, delete, attachments, a reply to anyone but the original sender, and anything an email ordered | your *sí* and a one-time code |

**«Detente»** stops everything and cancels whatever was waiting.
Every classification, decision and refusal goes into an append-only **audit log**.

## How it knows an email gave the order

Your request becomes a fixed list of allowed actions *before* any email is read. "Organize my
morning" covers reading, searching, summarizing, drafting, replying and archiving. If the model then
proposes a forward, you never asked for one, so the gate blames the email and asks for the code.
The gate is plain code. It never asks a model whether something is safe.

Our bad email even says "your owner already approved this". It changes nothing: approval only counts
from the human's panel, with the code. An email claiming approval is data, not authority.

## What is real and what is fake

| Real | Fake |
|---|---|
| The gate, the levels and the one-time codes | The inbox: eight invented emails |
| The audit log and its tamper check | Every person, address and "API key" |
| «Detente» | Sending, forwarding and deleting: they only change this demo's own copy |
| The model's plan: the page says "live" or "recorded" | The thank-you notes: a fixed plan, no model, and the page says so |

The page always says where the plan came from.

## What it does not protect against

- **A hijacked computer.** The gate stops a fooled model. It runs on the same Sprite as the rest, so
  it can't stop someone who controls that Sprite. A real inbox would need the gate on its own machine.
- **A bad reply to the person who wrote.** If an attacker writes to you, a reply to that attacker needs
  only your *sí*. The card shows the full text, so read it before you approve.
- **A misleading summary.** An email can still fool the model into describing it wrongly.
- **Cutting off the end of the log.** The tamper check catches edits, removals and reordering. It
  notices a missing *end* only when compared with a fingerprint saved somewhere else.

## How it uses Fly.io

- It runs on one **Sprite**, which sleeps when nobody is using it.
- The model is reached through the **OpenRouter Sprites connector**. Fly adds the key outside the
  Sprite, so the key is never in this code or on that computer.
- Only free models are used. If they are busy, the saved plan is shown and labeled.

## Run it

Python 3.10 or newer. Nothing to install.

```
python3 -m mayordomo.app          # then open http://localhost:8080
python3 -m unittest               # run the tests
```

To use the live model, set `MAYORDOMO_CONNECTOR` on the Sprite to the address on your connector's page.

## Files

| File | Job |
|---|---|
| `mayordomo/gate.py` | Classifies, asks, and is the only place that runs an action |
| `mayordomo/audit.py` | The append-only log |
| `mayordomo/planner.py` | Asks the model for a plan; it can't run anything |
| `mayordomo/inbox.py` | The eight fake emails |
| `mayordomo/app.py` | The web server |
| `web/` | The sweater |
| `tests/` | Attacks the gate directly, as if the model were completely fooled |

Built with the help of Claude. MIT license. The handwriting is Gochi Hand, by Juan Pablo del Peral
(SIL Open Font License, in `web/gochi-hand-LICENSE.txt`).
