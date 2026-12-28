"""Print every loss the checker reports next to the lines that mention it, so a person can disagree."""
import json
import re
import sys

from world import household, lines_with

for line in open(sys.argv[1]):
    r = json.loads(line)
    if r["style"] == "edit":  # loses everything on the first two nights
        continue
    F = {f.id: f for f in household(r["seed"], split=r["style"].endswith("-split"))["facts"]}
    before = {i: "kept" for i in F}
    for n in r["nights"]:
        now = {i: f.state(n["notes"]) for i, f in F.items()}
        for i, f in F.items():
            if before[i] == "kept" != now[i]:
                said = re.sub(r"\n- ", " / ", f.text)
                print(f"{r['style']} house {r['seed']} night {n['n']} {now[i]}: {said}\n    -> {[x.strip(' *-')[:150] for x in lines_with(f.topic, n['notes'])]}")
        before = now
