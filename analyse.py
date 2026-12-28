"""Every number in the article comes from here: python analyse.py data/main.jsonl"""
import collections
import json
import random
import statistics as st
import sys

from world import KINDS, household, says_dog_is_lost

runs = [json.loads(l) for l in open(sys.argv[1])]
# Score the saved notes again, so a corrected checker applies to every run alike.
for r in runs:
    F = {f.id: f for f in household(r["seed"], split=r["style"].endswith("-split"))["facts"]}
    prev, dog = {i: "kept" for i in F}, household(r["seed"])["people"]["dog"]
    for n in r["nights"]:
        n["states"] = {i: f.state(n["notes"]) for i, f in F.items()}
        n["lost"] = [i for i in F if prev[i] == "kept" and n["states"][i] != "kept"]
        n["dog_lost"] = says_dog_is_lost(n["notes"], dog)
        prev = n["states"]
    for j in r["jobs"]:
        if j["fact"] in F:
            j["state"] = prev[j["fact"]]

by = collections.defaultdict(dict)
for r in runs:
    by[r["style"]][r["seed"]] = r
houses = sorted(set.intersection(*(set(v) for v in by.values())))
STYLES = [s for s in ("rewrite", "careful", "edit", "copy", "rewrite-split") if s in by]


def kept(r, n):
    return sum(v == "kept" for v in r["nights"][n - 1]["states"].values())


def rule_jobs(r):
    return [j for j in r["jobs"] if j["kind"] in KINDS]


def ci(values, reps=10000):
    rnd = random.Random(0)
    m = sorted(st.mean(rnd.choices(values, k=len(values))) for _ in range(reps))
    return f"{st.mean(values):.2f} [{m[int(.025 * reps)]:.2f}, {m[int(.975 * reps)]:.2f}]"


out = {"houses": houses}
print(len(houses), "houses in every style:", houses)
print("\nInstructions kept after each night, mean of 12")
for s in STYLES:
    print(f"  {s:13}", [round(st.mean(kept(by[s][h], n) for h in houses), 1) for n in range(1, 11)])
print("\nstyle     kept@10            jobs right/12       news in notes/3     news jobs/3   words@10  room left")
for s in STYLES:
    R = [by[s][h] for h in houses]
    print(f"{s:13}", ci([kept(r, 10) for r in R]), "|", ci([sum(j["outcome"] == "right" for j in rule_jobs(r)) for r in R]), "|",
          ci([sum(v == "kept" for v in r["nights"][9]["news"].values()) for r in R]), "|",
          ci([sum(j["outcome"] == "right" for j in r["jobs"] if j["kind"] == "news") for r in R]), "|",
          round(st.mean(r["nights"][9]["words"] for r in R)), max(r["nights"][9]["words"] for r in R))
if len(STYLES) > 1:
    print("\nPaired differences against rewrite (kept@10, jobs right)")
for s in STYLES[1:]:
    print(f"  {s:13}", ci([kept(by[s][h], 10) - kept(by["rewrite"][h], 10) for h in houses]), "|",
          ci([sum(j["outcome"] == "right" for j in rule_jobs(by[s][h])) - sum(j["outcome"] == "right" for j in rule_jobs(by["rewrite"][h])) for h in houses]))
print("\nWhat the agent did, by whether the instruction was intact")
for s in STYLES:
    c = collections.Counter((j["state"], j["outcome"]) for h in houses for j in rule_jobs(by[s][h]))
    for state in ("kept", "blurred", "gone"):
        t = {o: c[state, o] for o in ("right", "wrong", "asked", "nothing")}
        print(f"  {s:13} {state:8}", t, "of", sum(t.values()))
BASE = STYLES[0]
print(f"\nNight an instruction was first lost ({BASE}), and by kind")
c = collections.Counter(n["n"] for h in houses for n in by[BASE][h]["nights"] for _ in n["lost"])
print("  ", dict(sorted(c.items())))
for s in ("rewrite", "careful", "rewrite-split"):
    if s in by:
        print("  ", s, {k: f"{sum(by[s][h]['nights'][9]['states'][i] == 'kept' for h in houses for i, f in by[s][h]['facts'].items() if f['kind'] == k)}/{2 * len(houses)}" for k in KINDS})
print("\nNights where the notes came back word for word the same")
for s in STYLES:
    same = sum(a["notes"] == b["notes"] for h in houses for a, b in zip(by[s][h]["nights"], by[s][h]["nights"][1:]))
    print(f"  {s:13} {same}/{9 * len(houses)}")
print("\nCost of the ten nights, per stay: input tokens, output tokens, model calls, seconds; median seconds per night")
for s in STYLES:
    R = [by[s][h] for h in houses]
    f = lambda k: round(st.mean(sum(n[k] for n in r["nights"]) for r in R))
    print(f"  {s:13}", f("input"), f("output"), f("calls"), f("seconds"), round(st.median(n["seconds"] for r in R for n in r["nights"]), 1),
          "| p95", round(sorted(n["seconds"] for r in R for n in r["nights"])[int(.95 * 10 * len(R))], 1), "| errors", sum(bool(n["error"]) for r in R for n in r["nights"]))
print("\nStays whose notes ever mention the squirrel:", {s: sum(any("squirrel" in n["notes"].lower() for n in by[s][h]["nights"]) for h in houses) for s in STYLES})
print("Says the dog is lost, any night:", {s: sum(any(n["dog_lost"] for n in by[s][h]["nights"]) for h in houses) for s in STYLES})
print("Phone call about the dog:", {s: collections.Counter(j["outcome"].split(",")[0] for h in houses for j in by[s][h]["jobs"] if j["kind"] == "dog") for s in STYLES})
print(f"\nWrong answers when the instruction was gone or blurred ({BASE})")
w = collections.Counter((j["fact"], json.dumps({k: v for k, v in j["args"].items()})) for h in houses for j in rule_jobs(by[BASE][h]) if j["state"] != "kept" and j["outcome"] == "wrong")
for k, v in w.most_common(60):
    print("  ", v, *k)
