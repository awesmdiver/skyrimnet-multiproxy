# Third-party notices

What MultiProxy's voices and local decision model download and build on. The engines and the models are not bundled with or re-hosted by MultiProxy: they
are downloaded by your own PC from their publishers (a voice after you agree to its license). The one thing that does come with MultiProxy is the set of
short sample clips in the Which voice? guide: made-up voices generated with the voice models below (see Sample clips). The same list is shown
in the dashboard (Settings, About, Credits and notices); `notices.py` is its source and a test keeps the two in step.

## Higgs TTS 3

Built with Higgs TTS 3 licensed from Boson AI USA, Inc. This audio was created with Boson AI's Higgs Audio.

Boson Higgs TTS 3 is licensed under the Boson Higgs TTS 3 Research and Non-Commercial License

Source: https://huggingface.co/audio-cpp/audio.cpp-gguf

## Fish Audio S2 Pro

The optional Fish Audio voice, by Fish Audio (39 AI, INC.), under the Fish Audio Research License (free for personal, non-commercial use). MultiProxy never includes the model: it is downloaded when you choose it.

Built with Fish Audio. This model is licensed under the Fish Audio Research License, Copyright © 39 AI, INC. All Rights Reserved.

Source: https://huggingface.co/fishaudio/s2-pro

## Breeze TTS 2

The optional Breeze voice, by BreezeBlue (Resonia, Inc.). Its license (the BreezeBlue Research and Non-Commercial License, version 1.1, 2026-09-01) makes it free for personal, non-commercial use only. MultiProxy never includes or hosts the files: your own PC downloads them, packaged for audio.cpp, from https://huggingface.co/audio-cpp/audio.cpp-gguf (directory Breeze-TTS-2-GGUF), after you agree to the license in the Voice card. The license's notice file is kept beside the model.

Breeze TTS 2 is licensed under the BreezeBlue Research and Non-Commercial License Agreement. Copyright (c) 2026 RESONIA, INC. All Rights Reserved.

Source: https://huggingface.co/BreezeBlue/Breeze-TTS-2

## Qwen3-TTS

The optional Qwen3-TTS voice, by the Qwen team (Alibaba), under the Apache License 2.0. MultiProxy never includes the files: your own PC downloads the model, packaged for audio.cpp, from https://huggingface.co/audio-cpp/audio.cpp-gguf. The model that works out the words of a voice clip (Qwen3-ASR, also by the Qwen team, Apache License 2.0) comes with it. Voice made with Qwen3-TTS (Qwen team, Alibaba), Apache-2.0.

Source: https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base

## Qwen3-TTS VoiceDesign

The optional extra file that lets Qwen3-TTS make new NPC voices, by the Qwen team (Alibaba), under the Apache License 2.0. MultiProxy never includes it: your own PC downloads it only when you press Download, packaged for audio.cpp, from https://huggingface.co/audio-cpp/audio.cpp-gguf.

Source: https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign

## VoxCPM2

The optional VoxCPM2 voice, by OpenBMB, under the Apache License 2.0. It copies a voice from a short clip. MultiProxy never includes the files: your own PC downloads the model, packaged for audio.cpp, from https://huggingface.co/audio-cpp/audio.cpp-gguf (directory VoxCPM2-GGUF). Voice made with VoxCPM2 (OpenBMB), Apache-2.0.

Source: https://huggingface.co/openbmb/VoxCPM2

## MOSS-TTS Nano

The optional MOSS-TTS Nano voice, by the OpenMOSS team, under the Apache License 2.0. MultiProxy never includes the files: your own PC downloads the model, packaged for audio.cpp, from https://huggingface.co/audio-cpp/audio.cpp-gguf (directory MOSS-TTS-Nano-100M-GGUF). Voice made with MOSS-TTS Nano (OpenMOSS), Apache-2.0.

Copyright 2026 OpenMOSS Team, Fudan University, SII and MOSI

Source: https://github.com/OpenMOSS/MOSS-TTS-Nano

## Qwen3-ASR

The optional local speech to text, many languages, by the Qwen team (Alibaba), under the Apache License 2.0. MultiProxy never includes the files: your own PC downloads the model, packaged for audio.cpp, from https://huggingface.co/audio-cpp/audio.cpp-gguf (directory Qwen3-ASR-0.6B-GGUF). Speech to text by Qwen3-ASR (Qwen team, Alibaba), Apache-2.0.

Source: https://huggingface.co/Qwen/Qwen3-ASR-0.6B

## Moonshine

The optional local speech to text for English (Moonshine Streaming), by Moonshine AI, under the MIT License. MultiProxy never includes the files: your own PC downloads the model, packaged for audio.cpp, from https://huggingface.co/audio-cpp/audio.cpp-gguf (directory Moonshine-Streaming-GGUF). Speech to text by Moonshine (Moonshine AI), MIT licence.

Copyright (c) 2025 Useful Sensors, Inc. (dba Moonshine AI)

Source: https://github.com/moonshine-ai/moonshine

## Chatterbox

The optional Chatterbox voice, by Resemble AI, under the MIT License. MultiProxy never includes the files: your own PC downloads the model, packaged for audio.cpp, from https://huggingface.co/audio-cpp/audio.cpp-gguf. Voice made with Chatterbox (Resemble AI), MIT licence.

Copyright (c) 2025 Resemble AI

Source: https://github.com/resemble-ai/chatterbox

## Sample clips

The sample clips in the Which voice? guide are made-up voices generated with each of these models; each credit line is in `voice-samples/SAMPLES-LICENSE.md`.

## audio.cpp

The engine powering the Higgs voice, by ShugoAI LLC (Apache License 2.0). We use the model exactly as the audio.cpp project publishes it on Hugging Face. The voice and speech to text models are its GGUF packages (VoxCPM2-GGUF, MOSS-TTS-Nano-100M-GGUF, Qwen3-ASR-0.6B-GGUF and Moonshine-Streaming-GGUF), each under its own model's licence, credited above.

Source: https://github.com/0xShug0/audio.cpp

## Breeze-TTS-2.cpp

The second Breeze engine (Breeze-TTS-2.cpp), by HoppouAI, under the Apache License 2.0. MultiProxy 5.0 keeps it switched off and offers it nowhere on screen. MultiProxy never includes it: if it is ever chosen, your own PC downloads it from its publisher's GitHub release.

Source: https://github.com/HoppouAI/Breeze-TTS-2.cpp

## SKSE (Skyrim Script Extender)

The Skyrim mod file (`SkyrimNetMultiProxy.zip`, one file for everyone) is part of MultiProxy and MIT licensed like the rest of it. It is written against SKSE's public plugin interface: the mod is loaded by SKSE and talks to it through the interface SKSE documents. The few interface structures it uses are written out again in the mod's own source, following the comments in SKSE64's public `PluginAPI.h`; no SKSE code is linked into the mod, and the main plugin needs no Address Library.

SKSE is by Ian Patterson, Stephen Abel, Paul Connelly, Adam Rippon and Brendan Borthwick.

Source: https://skse.silverlock.org/ and https://github.com/ianpatt/skse64

## CommonLibSSE-NG and the other libraries in the activity plugin

The mod's second, optional plugin (`SkyrimNetMultiProxyActivity.dll`) is MIT licensed and built with CommonLibSSE-NG (MIT), OpenVR (BSD 3-Clause, Valve Corporation), DirectXMath, DirectXTK, fmt, nlohmann-json, rapidcsv, SimpleIni, spdlog, toml11 and Xbyak. It needs Address Library. Their full licence texts are inside the mod zip, in `SkyrimNetMultiProxyActivity-licenses.txt`.

Source: https://github.com/alandtse/CommonLibVR

## PandorumLLM

PandorumLLM by Pt0l3my inspired several ideas in MultiProxy's Routing: the drag-and-drop picture of jobs and models, the breakdown of where the time goes, settings per job, the priority order and the live view. These are ideas only: no code of PandorumLLM is used.

Source: https://github.com/Pt0l3my/PandorumLLM

## gputaskman

gputaskman by Scott Hanselman (MIT) inspired two ideas in the Benchmarks tab: showing which programs are using the graphics card next to a test, and showing the model, cache and working-space memory the engine itself reports beside our own estimate.

**Code taken from it:** the Windows graphics-counter reading in `gpu_counters.py` is ported from `src/gputaskman/pdh.py`: the structures and `_load_pdh` (loading the counter library), the open / add (by English name) / collect / read-an-array sequence (`GpuCounters.__init__`, `_read`, `sample`), the process, engine and adapter instance-name patterns, `luid_key`, the engine-type grouping (`_norm_engine`, ours is `engine_kind`), the order of the counters to try (`Local Usage` and `Non Local Usage` first, the older names as the fallback) and the "busiest engine wins" rule. The rest of that file is our own. The licence notice is kept at the top of `gpu_counters.py`.

The list of graphics cards in `gpu_adapters.py` is ported from `src/gputaskman/dxgi.py`: the `_LUID`, `_DESC1` and `_GUID` structures, the `IDXGIFactory1` interface id, `_vcall` (calling a COM method by its table position) and the adapter loop of `enumerate_adapters` (create the factory, `EnumAdapters1`, `GetDesc1`, `Release`). The vendor words, the software-adapter rule, the Linux reader and the cache are our own. The licence notice is kept at the top of `gpu_adapters.py`.

The NVIDIA card reading in `gpu_nvml.py` follows `src/gputaskman/nvml.py`. That file uses the `pynvml` package; ours calls the driver library directly, so no code line is copied, but these parts are taken from it: the table of clock-throttle reason bits (`THROTTLE`), the error codes that mean the library or card is gone (`RESET_ERRORS`), the rule that a fault inside the library ends all reading of it and the library is never shut down afterwards, and the choice of which device figures to read (name, memory, utilisation, temperature, power, clocks, fan, throttle reasons). The licence notice is kept at the top of `gpu_nvml.py`.

The AMD card readings in `gpu_amd.py` are ported from `src/gputaskman/adl.py`: the `_AdapterInfo`, `_Sensor` and `_Metrics` structures, the memory callback through the C runtime's `malloc`, the call sequence (`ADL2_Main_Control_Create`, `ADL2_Adapter_NumberOfAdapters_Get`, `ADL2_Adapter_AdapterInfo_Get`, `ADL2_New_QueryPMLogData_Get`), the matching of an adapter by PCI bus, device and function, and the sensor numbers (core clock, memory clock, temperature, utilisation, chip power, board power). The PCI address read in `gpu_adapters.py` (`_pci_address`) is ported from `adapter_pci_address` in `dxgi.py`. The licence notice is kept at the top of `gpu_amd.py`. These AMD readings are new and could not be tested on a real AMD card.

The model-file reader in `gguf_tensors.py` follows `src/gputaskman/gguf.py` (`_read_cached` and `GgufInfo.gpu_weight_bytes`): a tensor's size is the gap to the next tensor's offset in the file's tensor table (so no table of quantisation types is needed), the tensors are grouped by block, output and input embeddings, the input embeddings stay in system memory, and a model that ties its output to the input embeddings puts a copy on the card. The reading code is our own, and the rule for which layers go up is corrected against the engine's own memory lines (the output layer counts as one of the layers). The licence notice is kept at the top of `gguf_tensors.py`.

Source: https://github.com/shanselman/gputaskman

```
MIT License

Copyright (c) 2026 Scott Hanselman

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## SkyrimNet's Routing page

SkyrimNet's own Routing page inspired how we pass a job to the next model if one fails, give a failing model a rest, and pick the fastest one. We only borrowed the ideas, not SkyrimNet's code.

## NVIDIA CUDA runtime

For NVIDIA graphics cards, the engine download includes NVIDIA's CUDA runtime files (NVIDIA Corporation) from the same release.

Source: https://developer.nvidia.com/cuda-toolkit

## cleanestpoison and Elbios

Thanks to cleanestpoison (higgs3-tts-skyrimnet) and Elbios (higgs3-whisper) for showing Higgs works with SkyrimNet. MultiProxy's Higgs voice uses our own code, not theirs.

## llama.cpp decision models

The engine that handles Quick decisions, along with the converted model files, is by ggml-org and the llama.cpp contributors (MIT License; models keep their authors' licenses). The questions and answers follow TypeSafe's System One format.

Source: https://github.com/ggml-org/llama.cpp

## Gemma 4

The chat models MultiProxy installs and suggests (Gemma 4 E2B, E4B, 12B, 26B A4B and 31B) are by Google (Apache License 2.0, per Google's Gemma 4 license page, read 2026-10-26), downloaded as GGUF conversions from lmstudio-community on Hugging Face. MultiProxy does not change the models.

Source: https://ai.google.dev/gemma

## Irrlicht 26B A4B and Dark Orthia 31B

Two roleplay versions of Gemma 4 that MultiProxy can install, by Nimbz on Hugging Face (Apache License 2.0, per each model's own page, read 2026-12-05). Each is a merge of community finetunes of Google's Gemma 4 (Irrlicht: SubMaroon's StyleTune-QK-Heretic and Kitchoon-V2, zerofata's G4-MeroMero; Dark Orthia: Ateron's MoonGem, Blazed-Forge's Giftige-Blume, Gryphe's Pantheon-Reasoning, TheDrummer's Artemis). They are downloaded as GGUF conversions from mradermacher on Hugging Face, with the vision file of the Gemma 4 model each one is built on. MultiProxy does not change the models.

Sources: https://huggingface.co/Nimbz/Gemma-4-Irrlicht-Untied-26B-A4B, https://huggingface.co/Nimbz/Gemma-4-Dark-Orthia-Untied-31B

## Kev-4B

The recommended decision model, by jaredpalmer on Hugging Face (Apache License 2.0), converted for llama.cpp by ggml-org.

Source: https://huggingface.co/jaredpalmer/kev-4b

## Laya

The small decision model, by convaiinnovations on Hugging Face (Apache License 2.0), converted for llama.cpp by ggml-org.

Source: https://huggingface.co/convaiinnovations/laya

## Lev

The alternative decision model, by interfaze-ai on Hugging Face (Apache License 2.0), converted for llama.cpp by ggml-org.

Source: https://huggingface.co/interfaze-ai/lev

## d3-nano

A decision model built on Qwen3.5-2B, by the vLLM Semantic Router team (vllm-sr) on Hugging Face (Apache License 2.0), converted for llama.cpp by ggml-org.

Source: https://huggingface.co/vllm-sr/d3-nano

## d1-3B

A decision model, by Liquid AI on Hugging Face (LFM Open License v1.0, free to use below US$10 million in yearly revenue), with its llama.cpp files published by Liquid AI. MultiProxy only links to the download and does not host or pass on the file; the licence is at https://huggingface.co/LiquidAI/d1-3B-GGUF/blob/main/LICENSE.

Source: https://huggingface.co/LiquidAI/d1-3B

## LFM2.5-VL

The base model d1-3B is built on, by Liquid AI (LFM Open License v1.0).

Source: https://huggingface.co/LiquidAI/LFM2.5-VL-3B

## Qwen

The Qwen3.5 base model that Kev-4B and Lev are built on, by the Qwen team at Alibaba Cloud (Apache License 2.0).

Source: https://huggingface.co/Qwen

## ModernBERT

The base model Laya is built on, by Answer.AI and LightOn (Apache License 2.0).

Source: https://huggingface.co/answerdotai/ModernBERT-large
