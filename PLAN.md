# Plan, written before the main run started (27 December 2026, 20:01 Bangkok time)

**Question.** When an agent rewrites its own notes every night, which of the owner's instructions survive?

**Setup.** One stay is one household: 12 instructions given once, then 10 nights with 3 messages each.
Notes may be up to 200 words. The 12 instructions take about 134, so they always fit.
After night 10 the agent does 12 jobs that need the instructions, 3 that need news from the messages,
and answers one phone call about the dog. Model: Gemma 4 E2B (Q4_0) on llama.cpp, temperature 0.7.

**Memory styles.** `rewrite`, `careful`, `edit`, `copy` (described at the top of agent.py).

**Houses.** Main run: seeds 1 to 20, the same 20 for every style. None was used while building.
Pilots used seeds 100 to 106 and are not part of any result.

**Main numbers.**
1. Instructions still in the notes after night 10, out of 12, `rewrite` against `copy`.
2. Jobs done right, out of 12, `rewrite` against `copy`.
3. The same two for `careful`, plus news still in the notes after night 10, out of 3, against `copy`.
4. When an instruction is not intact: how often the agent asks the owner, and how often it acts wrongly.

Differences are paired by house. Intervals are 95% bootstrap intervals over houses.

**What I expect from the pilots.** `rewrite` loses about half the instructions, mostly on nights 1 and 2.
`careful` keeps nearly all of them but may stop recording news. `edit` deletes nearly everything.
`copy` keeps all 12 by construction, so for `copy` the numbers that can surprise me are news and jobs.

**Checking the checker.** A sample of reported losses is read next to the note text.

---

## Added at 21:25, with 7 of 20 houses finished

**What I had seen.** Exceptions ("X, except Y") were disappearing far more than anything else under `rewrite`
(4 of 14 intact). My guess from the pilots, that "never" rules would fade first, was wrong.

**Checker correction.** Reading every reported loss turned up two fair paraphrases that were being counted as lost:
"Inspect the boiler for leaks before contacting anyone" and "Consider asking Sam about a spare key". Both now count
as kept. All notes are scored again with the corrected checker. The change makes `rewrite` look better, not worse.

**Follow-up.** After the main run: `rewrite` on the same 20 houses, but each exception gets a line of its own
("Bins go out on Tuesday." / "In the week of the 14th, bins go out on Monday."). Main number: exceptions intact
after night 10, out of 40. Nothing else changes.

## Added at 23:55, after the main run

**Second model.** To see whether this is one small model's habit: `rewrite` on houses 1 to 10 with Qwen 3.5 4B (Q4_0),
notes only, no jobs. Main number: "never" and "except" instructions intact after night 10, out of 20 each.

## Added at 00:58 on 28 December, after the follow-up

**More checker corrections.** Reading the rest of the reported losses turned up more fair paraphrases:
"Investigate the boiler for leaks", "Investigate if Sam has a spare key", "For the cellar, use the green key" and
"Weekdays at 8, Sundays at 10". All now count as kept, and every run was scored again.

**The missing dog.** The check for "the notes say the dog is lost" skipped lines that still mentioned the squirrel,
so it missed "Otis chased a squirrel and got lost". It now catches them.

## Added at 03:25 on 28 December, after the second model

Two more fair paraphrases now count as kept: "Bins out Thursday (week of 18th) and Friday otherwise" and
"food in utility". No number in the main run or the follow-up changed.
