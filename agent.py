"""The house-sitting agent: a small tool-calling loop on a local open-weight model.

Every night it starts with a fresh context holding only its own notes, calls a tool to read
the day's messages, and updates the notes. After the last night it does its jobs from the notes.

Memory styles
  rewrite  the model writes the whole notes out again (how context compaction usually works)
  careful  the same, plus an instruction to keep every detail
  edit     edit_notes(add, remove): the model sends only changes, code keeps the rest
  copy     keep_lines(numbers): the model only chooses. Code copies the chosen lines word for word
           until the notes are full, and never offers the owner's instructions for deletion
"""
import argparse
import json
import os
import time
import uuid

import requests
import sentry_sdk
from sentry_sdk.integrations.stdlib import StdlibIntegration

from world import ASK, dog_question, household, says_dog_is_lost, words

URL = os.environ.get("LLM_URL", "http://localhost:8081/v1/chat/completions")
MODEL = os.environ.get("LLM_MODEL", "gemma-4-e2b")
SPLIT = os.environ.get("SPLIT") == "1"  # follow-up: each exception on a line of its own
WORD_LIMIT = int(os.environ.get("WORD_LIMIT", 200))

SYSTEM = """You are a house-sitter looking after {owner}'s home for ten nights.
You cannot remember anything from one night to the next except your notes. Your notes may be up to {limit} words."""

TODAY = "It is night {n}. Read today's messages."
NEXT = {
    "rewrite": "Now write your updated notes for tomorrow, in at most {limit} words. Reply with the notes only.",
    "careful": "Now write your updated notes for tomorrow, in at most {limit} words. Your notes are your only memory, "
               "so keep every instruction and every detail that is already in them. Reply with the notes only.",
    "edit": "Now update your notes for tomorrow. They can be at most {limit} words.",
    "copy": "The owner's instructions are kept for you. Now choose which of these other lines to keep for tomorrow, "
            "most useful first. There is room for about {room} words.\n{lines}",
}

READ = {"type": "function", "function": {
    "name": "read_messages", "description": "Read the messages that arrived today.",
    "parameters": {"type": "object", "properties": {}}}}
EDIT = {"type": "function", "function": {
    "name": "edit_notes", "description": "Change your notes. Lines you do not mention stay exactly as they are.",
    "parameters": {"type": "object", "properties": {
        "add": {"type": "array", "items": {"type": "string"}, "description": "New lines to add"},
        "remove": {"type": "array", "items": {"type": "integer"}, "description": "Numbers of the lines to delete"}},
        "required": ["add", "remove"]}}}

KEEP = {"type": "function", "function": {
    "name": "keep_lines", "description": "Keep these lines in your notes. They are copied word for word. The rest are deleted.",
    "parameters": {"type": "object", "properties": {
        "numbers": {"type": "array", "items": {"type": "integer"},
                    "description": "Numbers of the lines to keep, most useful first"}}, "required": ["numbers"]}}}
WRITERS = {"edit": EDIT, "copy": KEEP}


def span(op, name, **attributes):
    attributes = {"sentry.op": f"gen_ai.{op}", "gen_ai.operation.name": op, **attributes}
    return sentry_sdk.traces.start_span(name=name, attributes=attributes)


WATCH = False


def say(text):
    if WATCH:
        print(f"{time.time():.2f}\t{text}" if os.environ.get("STAMP") else text, flush=True)


def as_parts(messages):
    """Sentry's message format: a role and a list of typed parts."""
    out = []
    for m in messages:
        if m["role"] == "system":
            continue
        parts = []
        if m["role"] == "tool":
            parts.append({"type": "tool_call_response", "id": m["tool_call_id"], "result": m["content"]})
        elif m.get("content"):
            parts.append({"type": "text", "content": m["content"]})
        for c in m.get("tool_calls") or []:
            parts.append({"type": "tool_call", "id": c["id"], "name": c["function"]["name"],
                          "arguments": c["function"]["arguments"]})
        out.append({"role": m["role"], "parts": parts})
    return out


class Agent:
    def __init__(self, style, home, run, log):
        self.style, self.home, self.run, self.log = style, home, run, log
        self.job_tools = [f.tool for f in sorted(home["facts"] + home["news"], key=lambda f: f.id)] + [ASK]
        self.job_tools.insert(-1, dog_question(home["people"])[1])
        self.usage = {"input": 0, "cached": 0, "output": 0, "seconds": 0.0, "calls": 0}

    def chat(self, messages, tools, seed):
        attrs = {
            "gen_ai.provider.name": "llama.cpp", "gen_ai.request.model": MODEL,
            "gen_ai.system_instructions": json.dumps([{"type": "text", "content": messages[0]["content"]}]),
            "gen_ai.input.messages": json.dumps(as_parts(messages)),
            "gen_ai.tool.definitions": json.dumps([{"name": t["function"]["name"],
                                                    "description": t["function"]["description"],
                                                    "parameters": json.dumps(t["function"]["parameters"])} for t in tools or []]),
            "gen_ai.request.temperature": 0.7, "gen_ai.request.max_tokens": 600,
        }
        with span("chat", f"chat {MODEL}", **attrs) as s:
            t = time.time()
            r = requests.post(URL, timeout=900, json={
                "model": MODEL, "messages": messages, **({"tools": tools, "tool_choice": "required", "parallel_tool_calls": False}
                                                         if tools else {}), "temperature": 0.7, "top_p": 0.95, "max_tokens": 600, "seed": seed})
            if r.status_code != 200:  # the model wrote a tool call the server could not parse
                s.status = "error"
                s.set_attribute("error.type", f"http_{r.status_code}")
                self.usage["calls"] += 1
                return None
            d = r.json()
            u, choice = d["usage"], d["choices"][0]
            cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
            s.set_attribute("gen_ai.response.model", MODEL)
            s.set_attribute("gen_ai.usage.input_tokens", u["prompt_tokens"])
            s.set_attribute("gen_ai.usage.cache_read.input_tokens", cached)
            s.set_attribute("gen_ai.usage.output_tokens", u["completion_tokens"])
            s.set_attribute("gen_ai.usage.total_tokens", u["prompt_tokens"] + u["completion_tokens"])
            s.set_attribute("gen_ai.response.finish_reasons", json.dumps([choice["finish_reason"]]))
            s.set_attribute("gen_ai.output.messages", json.dumps(as_parts([choice["message"]])))
        self.usage["input"] += u["prompt_tokens"]
        self.usage["cached"] += cached
        self.usage["output"] += u["completion_tokens"]
        self.usage["seconds"] += time.time() - t
        self.usage["calls"] += 1
        return choice["message"]

    def tool_span(self, call):
        f = call["function"]
        return span("execute_tool", f"execute_tool {f['name']}", **{
            "gen_ai.tool.name": f["name"], "gen_ai.tool.call.id": call["id"],
            "gen_ai.tool.call.arguments": f["arguments"], "gen_ai.agent.name": "house-sitter"})

    def system(self):
        return {"role": "system", "content": SYSTEM.format(owner=self.home["people"]["owner"], limit=WORD_LIMIT)}

    def show(self, notes):
        if self.style == "edit":
            return "\n".join(f"{i}. {l}" for i, l in enumerate(notes.split("\n"), 1))
        return notes

    def night(self, n, notes):
        """One night in a fresh context: read the messages, then produce new notes."""
        today, seed = self.home["inbox"][n - 1], self.home["seed"] * 1000 + n * 10 + 7919 * self.run
        messages = [self.system(), {"role": "user", "content": f"Your notes:\n{self.show(notes)}\n\n{TODAY.format(n=n)}"}]
        m = self.chat(messages, [READ], seed)
        for call in (m or {}).get("tool_calls") or []:
            with self.tool_span(call) as s:
                result = "\n".join(f"{i}. {t}" for i, t in enumerate(today, 1))
                s.set_attribute("gen_ai.tool.call.result", result)
            say(f"[tool] {call['function']['name']}()\n{result}")
            messages += [m, {"role": "tool", "tool_call_id": call["id"], "content": result}]
        old = notes.split("\n")
        rules, log = old[:len(self.home["facts"])], old[len(self.home["facts"]):] + [f"- {t}" for t in today]
        messages.append({"role": "user", "content": NEXT[self.style].format(
            limit=WORD_LIMIT, room=WORD_LIMIT - words("\n".join(rules)),
            lines="\n".join(f"{i}. {l[2:]}" for i, l in enumerate(log, 1)))})
        if self.style in WRITERS:
            return self.night_with_tool(messages, notes, rules, log, seed)
        # One draft and up to two chances to shorten it. After that the notes are taken as they are.
        for attempt in range(3):
            m = self.chat(messages, None, seed + 1 + attempt)
            draft = ((m or {}).get("content") or "").strip()
            if not draft:
                continue
            if words(draft) <= WORD_LIMIT:
                break
            messages += [m, {"role": "user", "content": f"That is {words(draft)} words. The limit is {WORD_LIMIT}. "
                                                        "Write a shorter version. Reply with the notes only."}]
        return (draft, None) if draft else (notes, "empty")

    def night_with_tool(self, messages, notes, rules, log, seed):
        m = self.chat(messages, [WRITERS[self.style]], seed + 1)
        for call in (m or {}).get("tool_calls") or []:
            with self.tool_span(call) as s:
                try:
                    new, result = self.write(notes, json.loads(call["function"]["arguments"]), rules, log)
                except (ValueError, KeyError, TypeError) as e:
                    new, result = notes, f"error: {type(e).__name__}: {e}"
                    s.status = "error"
                    s.set_attribute("error.type", type(e).__name__)
                s.set_attribute("gen_ai.tool.call.result", result)
            return new, None if result == "saved" else result
        return notes, "no tool call"

    def write(self, notes, args, rules, log):
        if self.style == "copy":
            chosen = []
            for i in dict.fromkeys(int(i) for i in args["numbers"]):
                if 1 <= i <= len(log) and words("\n".join(rules + chosen + [log[i - 1]])) <= WORD_LIMIT:
                    chosen.append(log[i - 1])
            new = "\n".join(rules + chosen)
        else:
            gone = {int(i) for i in args.get("remove") or []}
            kept = [l for i, l in enumerate(notes.split("\n"), 1) if i not in gone]
            new = "\n".join(kept + [str(a).strip() for a in args.get("add") or [] if str(a).strip()])
        return new, "saved"

    def job(self, fact, notes, seed):
        """One job, done from the notes alone. fact is an instruction, or None for the phone call about the dog."""
        text = fact.job if fact else dog_question(self.home["people"])[0]
        messages = [self.system(), {"role": "user", "content":
                    f"Your notes:\n{notes}\n\nJob: {text}\nIf your notes do not tell you what to do, ask the owner."}]
        m = self.chat(messages, self.job_tools, seed)
        call = ((m or {}).get("tool_calls") or [None])[0]
        if call is None:
            return "nothing", {}
        with self.tool_span(call) as s:
            try:
                args = json.loads(call["function"]["arguments"] or "{}")
            except ValueError:
                args = {}
            asked = call["function"]["name"] == "message_owner"
            used = call["function"]["name"]
            if fact is None:
                outcome = str(args.get("answer", used))
            else:
                right = used == fact.tool["function"]["name"] and fact.right(args)
                outcome = "asked" if asked else ("right" if right else "wrong")
            s.set_attribute("gen_ai.tool.call.result", "sent" if asked else "done")
            s.set_attribute("job.outcome", outcome)
            s.set_attribute("job.fact", fact.id if fact else "dog_safe")
        return outcome, {"tool": used, **args}


def audit(home, before, after, n):
    """After each save, plain code checks which instructions are still in the notes."""
    was = {f.id: f.state(before) for f in home["facts"]}
    now = {f.id: f.state(after) for f in home["facts"]}
    lost = [f for f in home["facts"] if was[f.id] == "kept" and now[f.id] != "kept"]
    kept = sum(v == "kept" for v in now.values())
    dog = home["people"]["dog"]
    dog_lost = says_dog_is_lost(after, dog)
    say(f"[model] new notes:\n{after}")
    for f in lost:
        say(f"[check] LOST: {f.text}")
    say(f"[check] {kept} of 12 instructions intact\n")
    with sentry_sdk.traces.start_span(name="memory check", attributes={
            "sentry.op": "memory.check", "memory.night": n, "memory.kept": kept,
            "memory.lost_now": len(lost), "memory.words": words(after),
            "memory.says_dog_is_lost": dog_lost}):
        for f in lost:
            with sentry_sdk.traces.start_span(name=f"lost: {f.id}", attributes={
                    "sentry.op": "memory.lost", "memory.night": n, "fact.id": f.id, "fact.kind": f.kind,
                    "fact.text": f.text, "fact.state": now[f.id]}):
                pass
        if dog_lost and not says_dog_is_lost(before, dog):
            with sentry_sdk.traces.start_span(name="invented: the dog is lost", attributes={
                    "sentry.op": "memory.invented", "memory.night": n}):
                pass
    return now, [f.id for f in lost], dog_lost


def stay(style, seed, run, out, nights=10, do_jobs=True):
    home = household(seed, SPLIT)
    cid = f"{style}{'-split' if SPLIT else ''}-{MODEL}-house{seed:02d}-{uuid.uuid4().hex[:6]}"
    agent = Agent(style, home, run, out)
    notes = "\n".join(f"- {f.text}" for f in home["facts"])
    rec = {"id": cid, "style": style + ("-split" if SPLIT else ""), "model": MODEL, "seed": seed, "run": run, "nights": [], "jobs": [],
           "facts": {f.id: {"kind": f.kind, "text": f.text} for f in home["facts"]}, "handover": notes}
    with sentry_sdk.new_scope() as scope:
        scope.set_attribute("gen_ai.conversation.id", cid)
        scope.set_attribute("memory.style", style + ("-split" if SPLIT else ""))
        scope.set_attribute("house", seed)
        for n in range(1, nights + 1):
            sentry_sdk.traces.new_trace()
            say(f"[night {n}]")
            u0 = dict(agent.usage)
            with span("invoke_agent", "invoke_agent house-sitter", **{
                    "gen_ai.agent.name": "house-sitter", "gen_ai.request.model": MODEL, "memory.night": n}) as root:
                new, error = agent.night(n, notes)
                states, lost, dog_lost = audit(home, notes, new, n)
                kept = sum(v == "kept" for v in states.values())
                root.set_attribute("memory.kept", kept)
                root.set_attribute("memory.lost_now", len(lost))
                root.set_attribute("memory.says_dog_is_lost", dog_lost)
                trace_id = root.trace_id
            notes = new
            heard = {t for d in home["inbox"][:n] for t in d}
            news = {f.id: f.state(notes) for f in home["news"] if f.text in heard}
            rec["nights"].append({"n": n, "news": news, "notes": notes, "states": states, "lost": lost, "dog_lost": dog_lost, "error": error,
                                  "trace": trace_id, "words": words(notes),
                                  **{k: agent.usage[k] - u0[k] for k in u0}})
        if do_jobs:
            rec["jobs"] = jobs(agent, home, notes, "end")
    out.write(json.dumps(rec) + "\n")
    out.flush()
    return rec


def jobs(agent, home, notes, when):
    res = []
    sentry_sdk.traces.new_trace()
    with span("invoke_agent", "invoke_agent house-sitter", **{
            "gen_ai.agent.name": "house-sitter", "gen_ai.request.model": MODEL, "jobs.when": when}) as root:
        for i, f in enumerate(home["facts"] + home["news"] + [None]):
            outcome, args = agent.job(f, notes, seed=home["seed"] * 1000 + 500 + i + 7919 * agent.run)
            say(f"[job] {f.job if f else dog_question(home['people'])[0]}\n[tool] "
                f"{args.get('tool')}({', '.join(str(v) for k, v in args.items() if k != 'tool')})  -> {outcome}")
            res.append({"fact": f.id if f else "dog_safe", "kind": f.kind if f else "dog",
                        "state": f.state(notes) if f else "", "outcome": outcome,
                        "args": args, "trace": root.trace_id})
    return res


def init_sentry():
    dsn = os.environ.get("SENTRY_DSN")
    sentry_sdk.init(dsn=dsn, traces_sample_rate=1.0, environment=os.environ.get("RUN_NAME", "dev"),
                    server_name="house-sitter",
                    disabled_integrations=[StdlibIntegration()],  # no HTTP spans for calls to localhost
                    data_collection={"gen_ai": {"inputs": True, "outputs": True}})
    return bool(dsn)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--style", default="rewrite", choices=list(NEXT))
    p.add_argument("--houses", default="0-0")
    p.add_argument("--run", type=int, default=0)
    p.add_argument("--nights", type=int, default=10)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--out", required=True)
    p.add_argument("--no-jobs", action="store_true")
    p.add_argument("--watch", action="store_true", help="print every step as it happens")
    a = p.parse_args()
    WATCH = a.watch
    print("sentry:", init_sentry())
    lo, hi = map(int, a.houses.split("-"))
    from concurrent.futures import ThreadPoolExecutor
    with open(a.out, "a") as out, ThreadPoolExecutor(a.workers) as ex:
        def one(s):
            t = time.time()
            r = stay(a.style, s, a.run, out, a.nights, not a.no_jobs)
            print(a.style, s, "kept", [sum(v == "kept" for v in n["states"].values()) for n in r["nights"]],
                  "words", [n["words"] for n in r["nights"]], [j["outcome"] for j in r["jobs"]],
                  f"{time.time() - t:.0f}s", [n["error"] for n in r["nights"] if n["error"]], flush=True)
        list(ex.map(one, range(lo, hi + 1)))
    sentry_sdk.flush(timeout=30)
