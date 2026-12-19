# Ollama runbook

Ollama runs on this machine at `127.0.0.1:11434` (see ADR-0006: it currently
also listens on the network). Ollama has no login, so never expose it to the
internet.

## Installed models (confirmed 2026-12-18)

| Model | Digest | Size | Role |
|---|---|---|---|
| `hf.co/adriandj3/Liquid-Fusion-VL-2B:Q4_K_M` | `f3a61edac0d9` | 1.5 GB | chat (lfm3 1.73B, tools + vision + thinking) |
| `nomic-embed-text:v1.5` | `0a109f422b47` | 274 MB | embeddings (768 dimensions) |

The other models on this machine (`liquid-fusion-48k:latest`,
`gemma2-2b-local:latest`, `Nanbeige4.3-3B`) are not used by Gnosis.

## Check it is running

```sh
curl -s http://127.0.0.1:11434/api/version
# {"version":"0.40.21"}
ss -ltn | grep 11434
# LISTEN 0 4096 *:11434 *:*   (ADR-0006; packaged builds must show 127.0.0.1)
```

## Chat request (confirmed working)

```sh
curl -s http://127.0.0.1:11434/api/chat -d '{
  "model": "hf.co/adriandj3/Liquid-Fusion-VL-2B:Q4_K_M",
  "messages": [{"role": "user", "content": "Reply with exactly: ready"}],
  "stream": false,
  "options": {"num_ctx": 8192}
}'
```

Result on 2026-12-18: reply `ready`, done_reason `stop`, 15 prompt tokens,
47 output tokens, about 9.5 s total including the cold model load. Response
fields include `total_duration`, `load_duration`, `eval_duration`,
`prompt_eval_count`, `eval_count` and `done_reason`. Durations are in
nanoseconds; store them in the trace (PRV-07).

## Embedding request (confirmed working)

```sh
curl -s http://127.0.0.1:11434/api/embed -d '{
  "model": "nomic-embed-text:v1.5",
  "input": "Gnosis keeps your data on your computer."
}'
```

Result: `embeddings[0]` has 768 values (first three: 0.0649, 0.0573, -0.1466).
The memory store must record `nomic-embed-text:v1.5` and dimension 768
(PRV-06).

## Check model capabilities

```sh
ollama show hf.co/adriandj3/Liquid-Fusion-VL-2B:Q4_K_M
# capabilities: tools, thinking, completion, vision; context length 128000
```

## Restart Ollama

```sh
systemctl restart ollama
systemctl status ollama --no-pager
```

The service is defined in `/etc/systemd/system/ollama.service` with the
drop-in `ollama.service.d/10-listen.conf` setting `OLLAMA_HOST=0.0.0.0:11434`.
Keep `num_ctx` at 8192 for this machine: 128K will not fit in 8 GB of RAM.
