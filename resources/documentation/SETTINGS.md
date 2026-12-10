# Settings

The settings ADA runs with on the reference machine, by component, and why each one is set.

Machine: Intel Core i7-8809G (4 cores), 31 GB memory, no swap, Radeon RX Vega M GH with 4 GB, Ollama on Vulkan.
Model: `qwen3.6:35b-a3b-coding` (Q4_K_M), a mixture of experts with about 3B active parameters, built as `ada`.

## Ollama service

`/etc/systemd/system/ollama.service.d/ollama-override.conf`, written by `utility-llm-gpu` from the terminal repository.

| Setting                     | Value                       | Purpose                                                  |
| --------------------------- | --------------------------- | -------------------------------------------------------- |
| Version                     | 0.40.19                     | llama.cpp runner with Vulkan                             |
| `OLLAMA_VULKAN`             | 1                           | use the graphics card through Vulkan                     |
| `GGML_VK_VISIBLE_DEVICES`   | 0                           | the RX Vega M                                            |
| `OLLAMA_HOST`               | 127.0.0.1:11434             | local only                                               |
| `OLLAMA_MODELS`, `HOME`     | `<ollama models directory>` | models and client settings in one place                  |
| `OLLAMA_NO_CLOUD`           | true                        | no cloud models                                          |
| `OLLAMA_KEEP_ALIVE`         | -1                          | the model stays loaded                                   |
| `OLLAMA_KV_CACHE_TYPE`      | q8_0                        | context cache at half size                               |
| `LLAMA_ARG_FIT_TARGET`      | 512                         | card memory llama.cpp keeps free, in MiB (default 1024)  |
| `GGML_OP_OFFLOAD_MIN_BATCH` | 500                         | weights copied to the card only for reads of 500+ tokens |
| `LLAMA_ARG_LOAD_MODE`       | mmap+mlock                  | weights locked in memory while loaded (`-l`, 32 GB)      |
| `LimitMEMLOCK`              | infinity                    | lets the service lock that much memory                   |

The memory lock is on by default and needs 32 GB installed (30 GiB or more reported); `utility-llm-gpu -l off` leaves it out. Without it, file reads by other programs (`rclone bisync --compare checksum`, the file indexer) pushed the experts out of the page cache after hours of uptime: the live benchmark went from 455 to 2,244 seconds and writing from 19.9 to about 5 tokens per second (TESTING.md, December 10). Locked, the weights take about 20.3 GiB that nothing else can reclaim; with no swap, other programs share the remaining 11 GB. This Ollama runner reads `LLAMA_ARG_LOAD_MODE`; it ignores the older `LLAMA_ARG_MLOCK` and the API's `use_mlock`.

## Graphics card power

`/etc/udev/rules.d/80-ollama-power.rules`, written by `utility-llm-gpu`.

| Setting         | Value | Purpose                                                                                       |
| --------------- | ----- | --------------------------------------------------------------------------------------------- |
| `power/control` | on    | no runtime suspend: after 5 seconds idle it moved the model into system memory until reloaded |

## Model build `ada`

`/home/<user>/.local/share/ada/modelfile-ada`, built by `install --model` from the downloaded model, text only; `utility-llm-gpu` sets up Ollama and no longer builds it. The model's own settings are kept, and the build adds only the batch. The context window comes from ADA's `"context"` setting (32768 here). Threads stay at llama.cpp's default, one per physical core (4 here): 8 threads share the cores and wrote at 0.5 tokens per second.

| Setting                              | Value       | Purpose                                         |
| ------------------------------------ | ----------- | ----------------------------------------------- |
| Renderer, parser                     | qwen3.5     | the model's own chat format and tool calls      |
| `draft_num_predict`                  | 2           | built-in draft heads write up to 2 tokens ahead |
| `num_batch`                          | 1024        | tokens read per step                            |
| `temperature`                        | 0.6         | ADA's own temperature overrides it              |
| `top_k`, `top_p`, `min_p`            | 20, 0.95, 0 | the model's recommended sampling                |
| `repeat_penalty`, `presence_penalty` | 1, 0        | off                                             |

## llama.cpp runner

Started by Ollama for the loaded model.

| Setting            | Value                              |
| ------------------ | ---------------------------------- |
| Layers on the card | 42 of 42, experts in system memory |
| Context, slots     | 32768, 1                           |
| Cache              | q8_0 for keys and values           |
| Batch, micro-batch | 1024, 1024                         |
| Threads            | 4                                  |
| Draft              | built-in heads, 2 tokens ahead     |
| Flash attention    | auto                               |
| Template           | chatml, no jinja                   |

## ADA

`/home/<user>/.config/ada/configuration.json`.

| Setting                | Value                                             | Set by  |
| ---------------------- | ------------------------------------------------- | ------- |
| `model`                | ada                                               | user    |
| `think`                | false                                             | user    |
| `context`              | 32768                                             | user    |
| `approvals`            | general                                           | user    |
| `output`               | 4096                                              | default |
| `temperature`          | 0.1                                               | default |
| `threads`              | 0 (the model's 4)                                 | default |
| `keep_alive`           | -1                                                | default |
| `preload_seconds`      | 1                                                 | default |
| `request_timeout`      | 600                                               | default |
| `mode`                 | strict                                            | default |
| `verbosity`            | 2                                                 | default |
| `prune_at`, `prune_to` | 0.80, 0.55                                        | default |
| Login preload          | `ada-preload.service`, newest session's directory | install |

## Measured effect

Prompt reading with llama.cpp started directly, one load at a time (2026-12-09).

| Test                           | Default       | `--no-op-offload` | Threshold 500 (set) |
| ------------------------------ | ------------- | ----------------- | ------------------- |
| Read 50 tokens                 | 3.26 s        | 1.50 s            | 1.45 s              |
| Read 500 tokens                | 6.48 s        | 8.08 s            | 6.62 s              |
| Read 1,600 tokens              | 15.90 s       | 24.03 s           | 15.80 s             |
| Read 3,000 tokens (load)       | 30.03 s       | 49.06 s           | 29.20 s             |
| Cached + 130 new (tool result) | 4.97 s        | 3.17 s            | 2.92 s              |
| Cached + 510 new               | 10.36 s       | 9.01 s            | 8.16 s              |
| Writing                        | 10.9 tokens/s | 13.6 tokens/s     | 13.1 tokens/s       |

`LLAMA_ARG_NO_OP_OFFLOAD` is not read by this llama.cpp build, and Ollama cannot pass `--no-op-offload`; the threshold is an environment setting, so Ollama passes it through.

Draft heads and threads are compared in `TESTING.md` (December 9, 2026): draft 3 is within noise of draft 2, and 8 threads write at 0.5 tokens per second against 9.5 on 4.
