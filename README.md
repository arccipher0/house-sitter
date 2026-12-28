# house-sitter

A small AI agent that rewrites its own notes every night, and a way to see which of its instructions survive.

The owner of a house leaves twelve instructions. The agent's only memory from one night to the next is its notes.
Sentry traces every night, and plain code checks after each one which instructions are still intact.

- **Article:** entry for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02) on DEV
- **Replay the runs:** [the fridge door](https://arccipher0.github.io/house-sitter/demo/), or [try the interactive demo](https://arccipher0.github.io/house-sitter/demo/) or open `demo/index.html`. No login, no server.
- **Video:** [`demo/demo.mp4`](demo/demo.mp4), 104 seconds, captions, no sound
- **Model:** Gemma 4 E2B (Q4_0) on llama.cpp, two CPU cores, no API bill. `data/second.jsonl` repeats ten houses with Qwen 3.5 4B

## Run it

```bash
pip install -r requirements.txt

# 1. A model. Any OpenAI-compatible server with tool calling works; these are the settings used for the results.
#    Get gemma-4-E2B-it-Q4_0.gguf from https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF
LLAMA_SERVER=/path/to/llama-server sh serve.sh /path/to/gemma-4-E2B-it-Q4_0.gguf

# 2. One stay, printed as it happens. Without SENTRY_DSN nothing is sent anywhere.
export SENTRY_DSN=...
SPLIT=1 python agent.py --style rewrite --houses 5-5 --workers 1 --watch --out data/mine.jsonl
```

That is the stay where the dog goes missing. Seeds are fixed, and a second run on the same machine and the same build
of llama.cpp gave the same ten nights word for word. A different build or CPU may not.

`--style` is how the agent keeps its notes:

| Style | Who writes the notes |
|---|---|
| `rewrite` | The model writes all of them again every night |
| `careful` | The same, but told to keep every detail |
| `edit` | The model adds and removes lines |
| `copy` | The model only chooses lines. Code copies them and never touches the owner's instructions |

`SPLIT=1` writes each exception as a line of its own. `LLM_MODEL` sets the name shown in Sentry.

## Check the numbers

Every stay is saved in `data/` with all its notes, tool calls and trace IDs.

```bash
python analyse.py data/main.jsonl        # every number in the article
python analyse.py data/split.jsonl       # follow-up: each exception in its own sentence
python analyse.py data/second.jsonl      # the second model
python audit_losses.py data/main.jsonl   # every reported loss, next to the note text
python test_world.py                     # the checkers, tested on wording from real runs
```

`PLAN.md` was written before the main run. Later changes are added at the bottom with the time they were made.

## Files

| File | What it does |
|---|---|
| `agent.py` | The agent, its four memory styles and the Sentry spans |
| `world.py` | The houses, the jobs, and the code that decides whether an instruction is intact |
| `ceiling.py` | Control: can the agent do the jobs with the original instructions in front of it? |
| `demo/` | The fridge-door replay page and the script that builds it |

## Credits

[Sentry Python SDK](https://github.com/getsentry/sentry-python), [llama.cpp](https://github.com/ggml-org/llama.cpp),
[Gemma](https://ai.google.dev/gemma), [Qwen](https://huggingface.co/Qwen), and the fonts Patrick Hand and Atkinson
Hyperlegible (SIL Open Font License). Built with Claude. Code is under the MIT License.
