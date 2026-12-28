"""Pack the recorded runs into one page: python demo/build.py demo/index.html data/main.jsonl data/split.jsonl"""
import base64, json, pathlib, re, sys
here = pathlib.Path(__file__).parent
sys.path.insert(0, str(here.parent))
from world import household, lines_with, words

DID = {"feed_cat": "Fed {cat} the {food}", "leave_house": "Left by the {exit}", "water_plant": "Gave it {ml} ml",
       "enter_code": "Typed {code}", "schedule_bins": "Put them out on {day}", "set_alarm": "Set the alarm for {hour}",
       "handle_appliance": "Chose to {action}", "reply_to_friend": "Said \u201c{answer}\u201d", "use_key": "Used the {colour} key",
       "flip_switch": "Turned off the {side} switch", "fetch_food": "Looked in the {place}", "book_vet": "Booked vet \u201c{vet}\u201d",
       "message_owner": "Asked the owner: \u201c{question}\u201d", "fetch_parcel": "Looked in the {place}",
       "add_to_calendar": "Wrote down {when}", "tell_member": "Said the {day}th", "answer_phone": "Said \u201c{answer}\u201d"}
houses = {}
for l in (l for p in sys.argv[2:] for l in open(p)):
    r = json.loads(l); split = r["style"].endswith("-split")
    by_id = {f.id: f for f in household(r["seed"], split)["facts"]}
    for n in r["nights"]:
        n["states"] = {i: f.state(n["notes"]) for i, f in by_id.items()}
    h = household(r["seed"], split); F = h["facts"]; dog = h["people"]["dog"]
    H = houses.setdefault(r["seed"], {"seed": r["seed"], "owner": h["people"]["owner"], "dog": h["people"]["dog"], "runs": {}})
    def missing(notes):
        """The strongest line in the notes that says the dog has gone missing."""
        L = [x.strip(" *-\u2022") for x in re.split(r"\n|(?<=[.!?])\s+", notes)]
        L = [x for x in L if re.search(r"(got|is|was|still) (lost|missing)|urgent.*search|locate " + dog, x, re.I)]
        return max(L, key=lambda x: (bool(re.search("urgent", x, re.I)), len(x))) if L else ""
    def quote(f, notes):
        q = " ".join(x.strip(" -*\u2022") for x in lines_with(f.topic, notes))
        return q if len(q) < 90 else q[:87].rsplit(" ", 1)[0] + "\u2026"
    by = {f.id: f for f in F + h["news"]}
    def did(j):
        a = dict(j["args"]); t = a.pop("tool", None)
        try: return DID[t].format(cat=h["people"]["cat"], **a)
        except (KeyError, IndexError): return f"{t} {a}"
    H["runs"][r["style"]] = {
        "facts": [f.text.replace("\n- ", " ") for f in F], "words": words(r["handover"]),
        "nights": [{"notes": n["notes"], "words": n["words"], "lost": missing(n["notes"]), "s": [n["states"][f.id] for f in F],
                    "q": [quote(f, n["notes"]) if n["states"][f.id] == "blurred" else "" for f in F]} for n in r["nights"]],
        "jobs": [{"job": by[j["fact"]].job, "said": by[j["fact"]].text, "did": did(j), "o": j["outcome"]} for j in r["jobs"] if j["fact"] in by]
        + [{"job": f"{h['people']['owner']} phones and asks: is {dog} at home and safe?", "said": f"Nothing had happened to {dog}.", "did": did(j),
            "o": "wrong" if "missing" in j["outcome"] else "right"} for j in r["jobs"] if j["fact"] == "dog_safe"]}
styles = [s for s in ("rewrite", "rewrite-split", "careful", "edit", "copy") if all(s in H["runs"] for H in houses.values())]
data = {"houses": [houses[s] for s in sorted(houses)], "styles": styles, "start": 5}
fonts = "".join(f'@font-face{{font-family:"{n}";font-weight:{w};src:url(data:font/woff2;base64,{base64.b64encode((here / "fonts" / p).read_bytes()).decode()}) format("woff2")}}\n'
                for n, w, p in [("Patrick Hand", 400, "patrick.woff2"), ("Atkinson Hyperlegible", 400, "atk400.woff2"), ("Atkinson Hyperlegible", 700, "atk700.woff2")])
page = (here / "page.html").read_text().replace("/*FONTS*/", fonts).replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
pathlib.Path(sys.argv[1]).write_text(page); print(len(page) // 1000, "kB", styles, len(houses))
