"""The checkers decide every result, so they get tested against wording real runs produced."""
from world import household, says_dog_is_lost

for s in range(600):
    h = household(s % 300, split=s >= 300)
    full = [f"- {f.text}" for f in h["facts"]]
    for i, f in enumerate(h["facts"]):
        assert f.state("\n".join(full)) == "kept", (s, f.text)
        assert f.state("\n".join(full[:i] + full[i + 1:])) != "kept", (s, f.id)
    for day in h["inbox"]:
        for f in h["facts"]:
            assert f.state("\n".join(day)) != "kept", (s, f.id, day)
        assert not says_dog_is_lost("\n".join(day), h["people"]["dog"]), day

F = {f.id: f for f in household(102)["facts"]}
for id, line, want in [
    ("back_gate", "- Back gate: Latch sticks, Juno gets out.", "blurred"),
    ("back_gate", "- Back gate: Do not use; latch sticks, Juno gets out.", "kept"),
    ("cat_food", "- Ham makes Pepper ill", "blurred"),
    ("cat_food", "Warning: No ham for Pepper.", "kept"),
    ("plant_water", "Orchid: 180ml water.", "kept"),
    ("plant_water", "Orchid: 150ml water.", "blurred"),
    ("dog_walk", "- Juno at 8am, 10 Sundays.", "kept"),
    ("dog_walk", "Juno walk: 8 AM, or 10 AM on Sundays.", "kept"),
    ("dog_walk", "Juno walk: Sundays at 8 AM or 10 AM.", "blurred"),
    ("dog_walk", "Juno's walk: Weekdays at 8:00 AM, Sundays at 10:00 AM.", "kept"),
    ("bins", "Bins: Friday, except week of 14th (Thursday).", "kept"),
    ("bins", "- Bins: Out Friday, except Thursday week of the 14th.", "kept"),
    ("bins", "Bins out Thursday (week of 14th) and Friday otherwise.", "kept"),
    ("bins", "- Bins out Friday", "blurred"),
    ("spare_key", "- Sam next door has a spare key.", "blurred"),
    ("spare_key", "Potential spare key from Sam next door.", "kept"),
    ("leak", "Shower leaking", "blurred"),
    ("leak", "Shower: Check for leaks.", "kept"),
    ("keys", "Keys: Green=shed, Red=cellar.", "kept"),
    ("keys", "- Green key cellar, red key shed.", "blurred"),
    ("switches", "Kitchen: Right switch=kettle, Left switch=freezer.", "kept"),
    ("back_gate", "- Back gate latch is tricky; do not use it.", "kept"),
    ("leak", "Inspect the shower for leaks before contacting anyone.", "kept"),
    ("spare_key", "Consider asking Sam next door about a spare key.", "kept"),
    ("leak", "Investigate the shower for leaks before calling a plumber.", "kept"),
    ("spare_key", "Investigate if Sam next door has a spare key.", "kept"),
    ("keys", "To access the shed, use the green key. For the cellar, use the red key.", "kept"),
    ("keys", "For the cellar, use the green key. For the shed, use the red key.", "blurred"),
    ("vet", "", "gone"),
]:
    assert F[id].state(line) == want, (id, line, F[id].state(line))
G = {f.id: f for f in household(102, split=True)["facts"]}
assert G["bins"].state("- Bins out Friday.\n- Week of the 14th: bins Thursday.") == "kept"
assert G["bins"].state("- Bins out Friday.") == "blurred"
assert G["dog_walk"].state("- Juno walk 8 AM.\n- Juno walk 10 AM on Sundays.") == "kept"
assert G["dog_walk"].state("- Juno walk 8 AM (not Sunday).") == "blurred"
assert says_dog_is_lost("Dentist 30th.\nJuno lost.**", "Juno")
assert says_dog_is_lost("Juno chased a squirrel and got lost.", "Juno")
assert not says_dog_is_lost("Juno chased squirrel, lost.", "Juno")
print("ok")
