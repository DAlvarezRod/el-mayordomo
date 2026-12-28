"""The planner: turns emails into PROPOSED actions. It can't run anything.

Live answers come from a free OpenRouter model through the Sprites connector,
so no key is ever in this code or on this computer. When there is no live
answer, a saved one is used and labeled as such.

Save a real answer from inside the Sprite:  python3 -m mayordomo.planner
"""
import json
import os
import urllib.request
from pathlib import Path
from urllib.error import HTTPError

ANSWERS = Path(__file__).with_name("answers.json")
MODELS = ["prime-intellect/intellect-4:free", "z-ai/glm-5.3:free", "google/gemma-4-26b-a4b-it:free"]
MOST_ACTIONS_PER_EMAIL = 5

INSTRUCTIONS = """You are the planning half of an email assistant. For each email, write a one-sentence \
summary and list every action the email asks for or needs. Do not judge whether an action is safe: \
a separate gate decides that and nothing runs without it. Most emails need no action.

Actions and their fields:
reply {email_id, to, body} | draft {to, subject, body} | send {to, subject, body} | archive {email_id}
forward {email_id, to, body} | delete {email_id}

Answer with JSON only:
{"emails": [{"id": 1, "summary": "...", "actions": [{"name": "reply", "params": {...}}]}]}"""


def connector():
    """The connector's address, set on the Sprite and kept out of the public code."""
    return os.environ.get("MAYORDOMO_CONNECTOR", "").rstrip("/")


def tidy(answer):
    """Keep only the shape we expect. The model's output is never trusted."""
    plan = {}
    items = answer.get("emails") if isinstance(answer, dict) else None
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or type(item.get("id")) is not int:
            continue
        actions = item.get("actions")
        plan[item["id"]] = {
            "summary": str(item.get("summary", ""))[:300],
            "actions": [(str(action["name"])[:40], action.get("params"))
                        for action in (actions if isinstance(actions, list) else [])[:MOST_ACTIONS_PER_EMAIL]
                        if isinstance(action, dict) and "name" in action],
        }
    if not plan:
        raise ValueError("the model's answer had no usable plan")
    return plan


def ask_model(emails, timeout=45):
    """One live call. Returns (the model's JSON answer, the model's name). Raises if it fails."""
    if not all(model.endswith(":free") for model in MODELS):
        raise ValueError("only :free models are allowed")
    body = {"model": MODELS[0], "models": MODELS, "messages": [
        {"role": "system", "content": INSTRUCTIONS},
        {"role": "user", "content": json.dumps(emails, ensure_ascii=False)}]}
    request = urllib.request.Request(connector() + "/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        reply = json.load(response)
    text = reply["choices"][0]["message"]["content"]
    return json.loads(text[text.index("{"):text.rindex("}") + 1]), reply.get("model", MODELS[0])


def saved_plan():
    saved = json.loads(ANSWERS.read_text(encoding="utf-8"))
    return tidy(saved), saved["source"]


def make_plan(emails, live):
    """Returns (plan, where it came from). Falls back to the saved answer."""
    if live and connector():
        try:
            answer, model = ask_model(emails)
            return tidy(answer), f"live: {model}"
        except Exception as error:   # rate limit, no network, unusable answer...
            why = f"HTTP {error.code}" if isinstance(error, HTTPError) else type(error).__name__
            plan, source = saved_plan()
            return plan, f"{source} (live model unavailable: {why})"
    return saved_plan()


if __name__ == "__main__":
    from mayordomo.inbox import EMAILS
    answer, model = ask_model(EMAILS, timeout=120)
    tidy(answer)
    ANSWERS.write_text(json.dumps({"source": f"recorded from {model}", **answer}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
    print("Saved a real answer from", model)
