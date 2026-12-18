# Hardware records

Record the exact computer and drivers before any performance run. Check the
hardware first: it decides which local models are realistic.

## Development machine ("B" — server)

Recorded 2026-12-18.

| Item | Value |
|---|---|
| Role | Developer B's workstation; first benchmark machine candidate |
| Operating system | CachyOS Linux (Arch-based), kernel 7.3.7-2-cachyos |
| CPU | Intel Core i5-3570, 4 cores, 3.40 GHz (Ivy Bridge; AVX, no AVX2) |
| System RAM | 7.7 GiB total (~4.6 GiB available idle), 7.7 GiB swap |
| GPU | AMD Radeon RX 580 Series, 8 GB VRAM (Polaris, gfx803) |
| Graphics stack | Mesa 26.3.1, OpenGL 4.6 (radeonsi, polaris10) |
| Disk | ~252 GB used of 457 GB ext4 (~200 GB free) |
| Ollama | 0.40.21, bound to 0.0.0.0:11434 (ADR-0006) |
| Local chat model | hf.co/adriandj3/Liquid-Fusion-VL-2B:Q4_K_M, lfm3 1.73B, Q4_K_M, 1.5 GB, 128K max context |
| Chat model capabilities | tools, thinking, completion, vision (from `ollama show`) |
| Plan default context | 8192 tokens; compaction at 80% |
| Local embedding model | not installed yet (Day 2/4) |
| Test model | not chosen yet (small, e.g. llama3.2:1b) |

## Notes for this machine

- RX 580 is gfx803. Current ROCm releases do not officially support it, so
  Ollama may run on the CPU. Plan for CPU inference speeds, not GPU speeds.
- i5-3570 has no AVX2. Quantized 7B+ models will be slow; a 1.5–2B model is the
  right size for local chat here.
- RAM is 8 GB, below the plan's 16 GB minimum for local models. The product
  targets low-end devices deliberately; 16 GB stays the recommended figure for
  users who pick larger models.
- Ollama is reachable from the local network because `OLLAMA_HOST` is
  0.0.0.0:11434. See ADR-0006. Re-check with `ss -ltn | grep 11434` after every
  update.
