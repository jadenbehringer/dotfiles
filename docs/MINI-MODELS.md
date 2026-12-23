# Mac mini Always-On Small Model Roster (16GB M4)

Target host: `angelias-mac-mini` (Apple M4, 16GB unified memory, headless always-on).
Primary runtime: **`ollama`** (Homebrew formula, `0.40.25+`, ships with native **`mlx-c`** backend on Apple Silicon).

No models are downloaded by `darwin-rebuild`. Pull only what is needed directly on the mini.

## Why `ollama` as Primary Runtime

- **Built for always-on headless service:** single binary, `brew services start ollama`, automatic model unload/keep-alive via `OLLAMA_KEEP_ALIVE`, built-in OpenAI-compatible HTTP API (`/v1`).
- **Apple Silicon speed without extra wrappers:** Homebrew's `ollama` (`0.40.25`) depends on `mlx-c`, gaining unified-memory efficiency without custom Python serving daemons.
- **Alternative kept available:** `mlx-lm` (via `uv tool install mlx-lm`) can be added later if a specialized Hugging Face safetensors model needs direct MLX execution.

## Memory Budget (16GB Unified Memory)

| Layer | Approx. RAM |
| --- | --- |
| macOS + Tailscale + SSH | ~4.0 GB |
| Hermes bounded worker + `herdr-core` + Pi | ~1.5 GB |
| **Safe model + KV-cache headroom** | **~7.0 to 8.5 GB** |
| Safety margin (avoid swap pressure) | ~2.0 to 3.5 GB |

Keep total concurrently resident model weights plus KV cache at or under **8 GB**.

## Roster by Job

| Job | Example Model Tier (Q4 / 4-bit) | Approx. Weights RAM | Notes |
| --- | --- | --- | --- |
| **Routing / intent triage** | 1.5B to 3B instruct (for example `qwen2.5:3b` or `llama3.2:3b`) | ~1.8 to 2.2 GB | Sub-second dispatch; easy to keep warm continuously. |
| **Classification / tagging / JSON extraction** | 1.5B to 4B instruct (for example `qwen3:4b` or `qwen2.5:3b`) | ~2.0 to 2.8 GB | Structured output; pair with low temperature. |
| **Summarization / digests** | 4B to 8B instruct (for example `qwen3:4b` or `llama3.1:8b` / `qwen3:8b`) | ~2.6 to 5.5 GB | Run 8B on demand with short `OLLAMA_KEEP_ALIVE` so it unloads after batch jobs. |
| **Embeddings (memory / search)** | Compact embed model (for example `nomic-embed-text` or `bge-m3` small) | ~0.3 to 1.2 GB | Tiny footprint; can stay warm alongside a 3B router. |

## Recommended Co-Residency Patterns

- **Always-warm baseline (~2.5 GB models):** 1 router/classifier (3B, ~2.0 GB) + 1 embedder (~0.4 GB). Leaves >7 GB free headroom.
- **Batch summarization burst (~6.0 GB models):** temporarily load 8B summarizer (~5.2 GB) + embedder (~0.4 GB); set `OLLAMA_KEEP_ALIVE=5m` so it releases RAM after cron digests finish.
- **Recommended Ollama env tuning (on the mini only):**
  - `OLLAMA_FLASH_ATTENTION=1`
  - `OLLAMA_KV_CACHE_TYPE=q8_0`
  - `OLLAMA_KEEP_ALIVE=5m`
  - `OLLAMA_HOST=127.0.0.1:11434` (bind localhost only; never expose unauthenticated to LAN)
