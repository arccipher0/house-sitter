#!/bin/sh
# Any OpenAI-compatible server works. This is the one the measurements used.
# The notes are mostly retyped text, so n-gram speculation makes the runs faster without changing what gets sampled.
exec "${LLAMA_SERVER:-llama-server}" -m "${1:-gemma-4-E2B-it-Q4_0.gguf}" --port 8081 -t 2 -c 6144 -np 1 --cache-ram 512 \
  --spec-type ngram-simple --spec-ngram-simple-size-n 5 --spec-ngram-simple-size-m 16 --jinja --chat-template-kwargs '{"enable_thinking":false}'
