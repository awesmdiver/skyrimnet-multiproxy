![License](https://img.shields.io/badge/License-MIT-yellow.svg) ![Platform](https://img.shields.io/badge/Skyrim-SE%20%7C%20AE%20%7C%20VR-blue.svg)

# SkyrimNet MultiProxy

![SkyrimNet MultiProxy](assets/readme-banner.jpg)

> **More ways to run, route, and watch every AI behind SkyrimNet.**

[![Donate PayPal](https://img.shields.io/badge/Donate-PayPal-00457C?logo=paypal&logoColor=white)](https://paypal.me/awesmdiver)
[![Donate Venmo](https://img.shields.io/badge/Donate-Venmo-3D95CE?logo=venmo&logoColor=white)](https://www.venmo.com/u/awesmdiver)

---

## ⚡ Overview

[SkyrimNet](https://github.com/MinLL/SkyrimNet-GamePlugin) gives your NPCs AI dialogue, but running local models, local voices, spare PCs, and extra cloud providers alongside Skyrim quickly turns into a juggling act. **MultiProxy** sits between SkyrimNet and every AI you want to use, giving you one local hub in your browser so you only have to connect SkyrimNet once.

**Why use MultiProxy?**

- **Run your entire local AI stack without the headache:** Download and run local chat models (`llama.cpp`), quick-decision models, push-to-talk speech-to-text (`Qwen3-ASR`, `Moonshine`), and seven local voice engines (**Breeze**, **Higgs**, **Qwen3-TTS**, **Fish Audio**, **Chatterbox**, **VoxCPM2**, **MOSS-TTS Nano**) right from one dashboard—no separate server apps required. MultiProxy watches your graphics memory so Skyrim keeps room to run, stops local models before VRAM runs out, and lets you offload models or voices to **spare PCs on your home network** using **MultiProxy Courier**. Ollama, LM Studio, and your own existing model files work here too.
- **Use AI services SkyrimNet doesn't natively support:** Connect the subscriptions you already pay for—**Claude**, **ChatGPT**, **Google AI Pro**, or **SuperGrok** (no API key needed)—or plug in API keys for **GLM (z.ai)**, **Nano-GPT**, **OpenAI**, **DeepSeek**, **Gemini**, **xAI**, **Continuum**, **Kilo Gateway**, **TypeSafe**, **Qwen Cloud**, **Inworld** (chat, decisions, voice, and speech-to-text), and **Perplexity** (quick decisions), plus free allowances from **Cloudflare Workers AI**, **Mistral**, and **Groq**.
- **Switch, route, and protect your game in one place:** Mix and match local and cloud models freely. Use **Quick Switch** to change models for chat, decisions, voice, and speech-to-text in seconds, or open **Routing** to set automatic backups, load balancing, and custom per-character routes. Built-in tag fixing, retries, context trimming, **Quick test**, and live **Speeds** tracking keep NPCs talking without silent failures.

MultiProxy installs like a normal program, sits quietly by your clock, and is ready out of the box. It builds on [galanx's original Claude-SkyrimNet-Proxy](https://github.com/galanx/Claude-SkyrimNet-Proxy) with no extra patches required. See Credits below.

### 📋 At a Glance

| Feature | Details |
| :--- | :--- |
| **Requirements** | Windows (Linux downloads are also available) and SkyrimNet. Python is built into the installer. You need at least one AI: a subscription, an API key, or a graphics card for local models |
| **Performance Impact** | Direct calls after the first request, instead of starting a program for every reply |
| **Safety** | See the Terms of Service notice below before using this — read it in full |
| **Compatibility** | SkyrimNet (MinLL/SkyrimNet-GamePlugin), Windows |

---

## ✨ Key Features

### Run AI on your own hardware

* **Set me up:** New install? Press **Set me up**. MultiProxy checks your graphics card and your game, shows which models fit alongside Skyrim, and installs the ones you tick. If nothing fits on this PC, it points you to a spare PC or a cloud model.
* **Built-in local models:** Pick a model on the **Local device** tab and press Download. MultiProxy runs it directly on your graphics card. You need no separate program, no key, and no subscription. Downloads show the time remaining and can be paused. A built-in check tracks your graphics memory so the game always keeps enough room. In SkyrimNet, simply use it as `local/MODEL`.
* **Other devices and the Courier:** Press **Add a PC** and open the provided address on a spare PC or laptop. The small **MultiProxy Courier** pairs itself when you say yes. Use its models as `laptop/MODEL`. From your main gaming PC, you can watch the spare PC's graphics card, load and unload models, and download new ones. If a device drops offline, MultiProxy automatically hands off to your next choice.
* **The Courier updates itself:** When a new Courier comes with MultiProxy, an **Update Courier** button appears on the device and on the **Overview** page. If the new version fails to start, the device goes back to the old one by itself.
* **Quick decisions:** A small, free model answers the rapid background questions SkyrimNet asks constantly, like who speaks next. It runs on your gaming PC or a spare one. **Who answers decisions** is a list you can drag into your preferred order; it hands off to the next choice if the current one is slow or unsure. Low on graphics memory? Tick **Cloud only** and no PC will start a local decision model. Local choices now include d3-nano and d1-3B.
* **One list of every model:** The **Models** tab shows every model downloaded across all your PCs and where it is being used. You can start, stop, remove, or delete models from here. Removing a model can keep its files, so adding it back or copying it to another PC needs no new download.
* **Voices on your own hardware:** Make your NPCs speak out loud with a voice engine running right on your own PC (or a spare one). Choose **Higgs**, **Qwen3-TTS**, **Chatterbox**, **Breeze**, **VoxCPM2**, **MOSS-TTS Nano**, or **Fish Audio** — or use Inworld's voices with an Inworld key. Each voice is copied from a short sample, and you can even give any voice a clear clip of your own!
* **The Voice tab:** Pick a voice and how it should sound all on one card. Dial the emotion from **Subtle** to **Dramatic**, hear how it sounds with **Preview**, and try it out with **Test**.
* **New voices for NPCs:** Give a character a voice made just for them from their SkyrimNet profile, or describe one yourself. **Breeze**, **Fish Audio**, **VoxCPM2** or **Qwen3-TTS** can make them (Qwen3-TTS asks to download one extra file first).
* **Streaming voice:** With Breeze or Fish Audio (on this PC or another), a line starts playing while the rest is still being made, and NPC mouths follow along. Pick **Streaming** at the top of the **Voice** tab, then follow **How to connect SkyrimNet**.
* **Ready voices:** Your companions and followers (including SeverActions followers) are kept ready to speak. You can pin anyone else, or use **Make voice** for someone nearby who does not have a voice yet.
* **Fix this voice:** Not thrilled with how someone sounds? Pick a new voice from their own lines, and put the old one back any time. Each playthrough keeps its own voices.
* **Which voice?** Not sure which to pick? The **Which voice?** pop-up plays a man and a woman in every voice, side by side, so you can easily hear them before you decide.
* **Breeze:** A natural-sounding English voice (free for personal use). It gives you four sound choices, ranging from **Quickest** to **Most natural**. You'll see how big each one is, and MultiProxy times it on your PC. MultiProxy only downloads extra files if your choice needs them. Best of all, Breeze preps voices in the background so your characters start speaking sooner.
* **Speech to text:** Talk to your NPCs using SkyrimNet's push-to-talk key. MultiProxy can turn your voice into text right on your own PC with Qwen3-ASR or Moonshine, or send it to xAI or Inworld. It stays off until you turn it on.
* **Bring your own:** Do you already have a model file? Add it right where it sits. Ollama and LM Studio models show up too.

### Choose your AI

* **Quick Switch:** Pick your models for chat, decisions, voice, and speech to text all on one tab, and press **Undo** if you want to go back. Prefer the old way? Choose **Classic** during setup.
* **Subscription support:** Use the Claude, ChatGPT (Codex), Google AI Pro (Antigravity), or SuperGrok account you already pay for.
* **Key-based providers:** GLM, Nano-GPT, OpenAI, DeepSeek, Gemini, xAI, Continuum, Kilo Gateway, TypeSafe, Qwen Cloud, Inworld (one key for chat, decisions, voice, and speech to text, pay as you go), and Perplexity (decisions only), plus Cloudflare Workers AI, Mistral, and Groq for small free allowances. Type `provider/MODEL` in SkyrimNet (like `gemini/gemini-3.8-flash`). The dashboard lists the exact models your key allows, so you never have to guess a name.
* **Routing:** Choose which model answers Dialogue, Combat, Memory, and other jobs. Pick a job to see its route as a simple map: your first-choice model and its backups, joined by arrows, showing how many requests each has answered. Add, reorder, or remove models right on the map, pick **Primary, then backups**, **Take turns**, or **Fastest right now**, try it with **Test this flow**, and save the whole setup as a preset. When an AI is busy, talking goes first.
* **Custom routes:** Create a route of your own, like `companion`, with its own models and backups. In SkyrimNet, pick a character under **Characters**, open **Overrides** → **Dialogue Model**, set **Provider** to **MultiProxy**, and set **Model** to `job/companion`. The route even shows who uses it.
* **Model rotation:** Type several models separated by commas, and MultiProxy takes turns between them.

### See what is happening

* **A clean dashboard:** Open MultiProxy from the icon by your clock. The **Overview** shows what is running. **Quick test** checks every provider that can answer right now. The **Speeds** tab shows how fast each AI starts talking and how reliable it is.
* **Built-in Help:** Every tab explains itself in plain words, with the exact steps for SkyrimNet.
* **Check everything:** One button on **Overview** runs a short list of checks. It only shows what is wrong and tells you exactly what to do about it.
* **Share a setup:** Save your routes and choices to a small file, then load them on another MultiProxy. No keys or file paths are ever saved in it.
* **A guard for your game:** If graphics memory runs nearly full while Skyrim is running, MultiProxy stops its own local chat model before the game crashes.
* **Token counts in the log:** MultiProxy logs exactly how many tokens each NPC reply uses.

### Keeps NPCs talking

* **Streaming built in:** NPC replies flow onto your screen exactly the way SkyrimNet expects.
* **Tag fixer:** AIs sometimes mess up the tiny tags SkyrimNet needs. MultiProxy tidies these up automatically. Want to skip this? Turn off **Fix small mistakes in NPC names** in **Settings**.
* **Shrugs off hiccups:** Dropped connections are retried. If a chat gets too long for your AI, MultiProxy quietly trims the oldest parts and tries again, so your NPC never just goes silent.
* **A polite waiting line:** Set a limit on how many chats a provider handles at once under **Advanced: Requests at once** in **Settings**. Extra chats wait their turn so you do not hit rate limits.

---

### 💬 What you told us, and what we did

We listen to what you say when setting up local AI for SkyrimNet. Here is what is hard, and where MultiProxy stands today.

| What's hard | What 5.1 does | What we're looking at next |
| :--- | :--- | :--- |
| **Connecting a local model to SkyrimNet** (addresses, formats, keys, and models working everywhere except the game) | MultiProxy gives SkyrimNet one address, sets up the quick-decision model for you, and tells you plainly when something is wrong. | A test that sends many requests at once, just like SkyrimNet, and shows what to fix. |
| **Running models on a second PC** (ports and firewalls) | The **MultiProxy Courier**. You install it, type a pairing code, and it handles the rest. It also updates itself. | Simpler starting points for common hardware setups like one card, two cards, or two PCs. |
| **Fitting everything in graphics memory** | MultiProxy checks if each model fits, shows your memory use live, and sizes the voice and decision models for you. | Advice for specific graphics cards on what to run and where. |
| **Knowing how big the context should be** | MultiProxy sets the size for the models it runs. | A **Prompt size** view that shows how large SkyrimNet prompts really are, so you can choose based on facts. |
| **Small models that fumble actions** | MultiProxy repairs broken replies or asks the model again. The Speeds tab shows how often this happens. | Tested settings for each job and model that you can just switch on. |
| **Voice setup** | Seven voices that run on your own PC, plus Inworld, all set up on the **Voice** tab. Lines can stream, your companions' voices stay ready, NPCs can get voices of their own, and speech to text is a single switch. |  |
| **Installing and updating** | A single installer keeps your old settings. We included Linux downloads, and the MultiProxy Courier updates itself. One Skyrim mod file works on every Skyrim version, including VR. It does not need the Address Library. |  |

Missing something, or stuck? [Open an issue](https://github.com/awesmdiver/skyrimnet-multiproxy/issues). It helps us decide what comes next.

---

## 📦 Getting Started

1. **Run the MultiProxy installer.** Press Next on the first page (the two folders are fine as they are). If you used an older version, it asks "Bring your settings along?". Pick your old MultiProxy folder to carry over your keys and routes.
2. **Install the Skyrim mod.** On the second page, press **Open folder** and drag the mod file into Vortex or Mod Organizer 2. MultiProxy needs this mod: it tells MultiProxy who is talking and who your companions are, and MultiProxy will warn you if it is missing or out of date.
3. **Finish.** Leave **Open the dashboard now** ticked. MultiProxy is ready, with an icon by your clock. Green means it works, yellow means it is starting or has no models ready yet, and red means it stopped.
4. **Set up your AI in the dashboard.** Pick a provider, paste its key or sign in, and press **Quick test**.
5. **Connect SkyrimNet.** The dashboard's welcome can point SkyrimNet at MultiProxy for you, saving a backup of SkyrimNet's settings first. Prefer to do it by hand? Open SkyrimNet's settings, go to **AI > Providers**, and press **+ Add Custom Provider**:
   - **Name:** SkyrimNet MultiProxy
   - **API Endpoint:** `http://127.0.0.1:8000/v1/chat/completions` (**API Style:** Chat Completions)
   - **API Key:** leave blank
   - **Model:** `claude-sonnet-5-5` (the best balance of speed and smarts), or any model name from the dashboard.

> [!NOTE]
> **Linux:** You can also get MultiProxy and the Courier as a download with an `install.sh` script. So far we have only tested this in Ubuntu 24.04 containers. If you try it on a normal Linux PC and it works (or it does not), please open an issue and tell us.

> [!TIP]
> MultiProxy can start and stop with the game for you. Right-click the icon by your clock and tick **Start and stop with Skyrim** (install the Skyrim mod first). Tick **Start with Windows** to have it ready every time.

> [!TIP]
> Need to send a log? Press **Get log** at the top of the page. If there isn't one yet, turn on **Keep a log file** in **Settings**.

---

## ⚠️ Important Notes

> [!CAUTION]
> **This project operates in a gray area of Anthropic's Terms of Service.** It uses the Claude
> CLI's authenticated session to make direct API calls, rather than going through the standard
> Claude Code interface — a method that may not be explicitly authorized under Anthropic's
> [Terms of Service](https://www.anthropic.com/legal/consumer-terms) or
> [Acceptable Use Policy](https://www.anthropic.com/legal/aup). Read both in full before using
> this. This access method could be restricted or blocked at any time, and your account could
> potentially be affected. This software is provided as-is, with no guarantee of continued
> functionality — you take on this risk yourself by using it.

> [!NOTE]
> **Your other PCs talk over your home network, not the internet.** MultiProxy and its Courier send plain, unencrypted
> messages between your PCs, protected by the pairing code and open only to your home network. Anyone on that network
> could read them, including a Claude sign-in code you paste for another PC. Use it on a home network you trust.

---

## ❓ Frequently Asked Questions

* **Q: Does this cost anything beyond my Claude subscription?** **No**, as long as you stick to Claude models. It uses the subscription you already have. ChatGPT works the same way. If you use Z.ai/GLM, Nano-GPT, OpenAI, DeepSeek, Kilo Gateway, or Ollama Cloud, you need an API key from them and pay them directly. Running Ollama on your own PC is always free.

---

* **Q: Do I need an OpenAI API key?** **No.** SkyrimNet just needs to think it is talking to OpenAI. MultiProxy translates everything for you, so you never need an actual OpenAI account or key.

---

* **Q: MultiProxy says "Auth not ready" or fails to start — what do I check?** **Check that Claude works on its own first.** Open a command window and run `claude --version` to make sure your PC sees it, then run `claude` to ensure you are signed in. Also check that no other program is using port 9999.

---

* **Q: Do I need the Address Library for the Skyrim mod?** **No.** The mod works without it on Skyrim SE, AE and VR.

---

* **Q: My SkyrimNet NPCs are not responding — what do I check?** **Look at the MultiProxy window for errors first.** Next, check that SkyrimNet points exactly to `http://127.0.0.1:8000/v1/chat/completions`. Also make sure streaming is turned on in SkyrimNet.

---

* **Q: I get a "credential only authorized for Claude Code" error.** **Restart MultiProxy.** Your sign-in expired, and restarting gets a fresh one from Claude.

---

## 🛠️ Technical Details & Contributions

The full API reference, the startup/auth-capture sequence, and exactly what's changed from the
original upstream project all live in [`TECHNICAL.md`](TECHNICAL.md).

---

## 🤝 Credits

* **[Galanx](https://github.com/galanx/Claude-SkyrimNet-Proxy)** — creator of the original
  Claude-SkyrimNet-Proxy (MIT License) this entire project is based on. All of the core proxy/auth
  design is their work.
* **cleanestpoison** (Discord: `cleanestpoison_73104`) — original idea and merged `multiproxy.py` for
  GLM (z.ai) and Nano-GPT provider support.
* **[skyrimnet-codex-proxy](https://github.com/rhinos0608/skyrimnet-codex-proxy)** (rhinos0608,
  MIT License) — the idea and code behind the OpenAI, Kilo Gateway, Ollama, and ChatGPT/Codex
  provider support, and the template this project's test suite was adapted from.
* **Raydonn** (Discord: `r_raydonn`) — the tag fixer, connection retries, too-long-chat trimming,
  per-provider request limits, and full-reply logging, ported from their own customized proxy.
* **[SkyrimNet-GamePlugin](https://github.com/MinLL/SkyrimNet-GamePlugin)** (MinLL) — the Skyrim
  mod this proxy exists to serve.
* **[SKSE](https://skse.silverlock.org/)** (Ian Patterson, Stephen Abel, Paul Connelly, Adam Rippon and Brendan Borthwick) — the script extender the Skyrim mod plugs into. The mod only uses SKSE's public plugin interface.
* **[llama.cpp](https://github.com/ggml-org/llama.cpp)** (ggml-org, MIT License) — the engine behind the Local device tab: it
  runs local models, on your gaming PC and through the Courier.
* **[gputaskman](https://github.com/shanselman/gputaskman)** (Scott Hanselman, MIT License) — the idea of showing which programs are using the graphics card, and the engine's own memory numbers, in the Benchmarks tab. The way MultiProxy reads the graphics card's counters on Windows (`gpu_counters.py`) is ported from its `pdh.py`, and the list of graphics cards of every maker (`gpu_adapters.py`) from its `dxgi.py`, and the way the NVIDIA card is read through its driver library (`gpu_nvml.py`) follows its `nvml.py`, and the AMD card readings (`gpu_amd.py`, new and not fully tested) are ported from its `adl.py`, and the way the memory a model needs on the card is worked out from the model file's own tensor table (`gguf_tensors.py`) follows its `gguf.py`; the MIT notice is kept in that file and in `THIRD-PARTY-NOTICES.md`.
* **[Gemma 4](https://ai.google.dev/gemma)** (Google, Apache License 2.0) — the local models
  MultiProxy suggests, downloaded from
  **[lmstudio-community](https://huggingface.co/lmstudio-community)** on Hugging Face.
* **[Irrlicht 26B](https://huggingface.co/Nimbz/Gemma-4-Irrlicht-Untied-26B-A4B)** and
  **[Dark Orthia 31B](https://huggingface.co/Nimbz/Gemma-4-Dark-Orthia-Untied-31B)** (Nimbz, Apache License 2.0) — the
  roleplay models on the Local device list, merged from community finetunes of Gemma 4 (their authors are listed in
  `THIRD-PARTY-NOTICES.md`), downloaded from **[mradermacher](https://huggingface.co/mradermacher)**'s conversions.
* **[pystray](https://github.com/moses-palmer/pystray)** (Moses Palmer, LGPL-3.0) and
  **[Pillow](https://python-pillow.org)** (HPND License) — the MultiProxy Courier's tray icon.
* **[audio.cpp](https://github.com/0xShug0/audio.cpp)** (ShugoAI LLC, Apache License 2.0) — the engine
  Higgs voice runs on. For NVIDIA cards its download includes NVIDIA's CUDA runtime files.
* **Higgs TTS 3** (Boson AI) — the voice model. Built with Higgs TTS 3 licensed from Boson AI USA, Inc.
  Boson Higgs TTS 3 is licensed under the Boson Higgs TTS 3 Research and Non-Commercial License.
  MultiProxy downloads it for you, in the form the audio.cpp project publishes on Hugging Face, after
  you read and agree to that license.
* **cleanestpoison** ([higgs3-tts-skyrimnet](https://github.com/cleanestpoison/higgs3-tts-skyrimnet))
  and **Elbios** (higgs3-whisper) — for showing that Higgs could be used with SkyrimNet. MultiProxy's
  Higgs voice is its own code and uses none of theirs.
* **[Fish Audio S2 Pro](https://huggingface.co/fishaudio/s2-pro)** (39 AI, INC.) — the optional Fish Audio voice. **Built with Fish Audio.** Free for
  personal, non-commercial use under the Fish Audio Research License. MultiProxy never includes the model: it is downloaded when you choose it.
* **[Breeze TTS 2](https://huggingface.co/BreezeBlue/Breeze-TTS-2)** (BreezeBlue, Resonia, Inc.) — the optional Breeze voice. It is free for personal,
  non-commercial use under the BreezeBlue Research and Non-Commercial License. MultiProxy never includes
  the files: your PC downloads them, in the form audio.cpp publishes on Hugging Face, after you agree to
  that license.
* **[Qwen3-TTS](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base)** (the Qwen team, Alibaba, Apache License 2.0) — the optional Qwen3-TTS
  voice, and Qwen3-ASR, which works out the words of a voice clip. Its VoiceDesign model, an extra download, makes new NPC voices.
* **[VoxCPM2](https://huggingface.co/openbmb/VoxCPM2)** (OpenBMB, Apache License 2.0) — the optional VoxCPM2 voice, which copies a voice from a short clip.
* **[MOSS-TTS Nano](https://github.com/OpenMOSS/MOSS-TTS-Nano)** (the OpenMOSS team, Apache License 2.0) — the optional MOSS-TTS Nano voice, small.
* **[Qwen3-ASR](https://huggingface.co/Qwen/Qwen3-ASR-0.6B)** (the Qwen team, Alibaba, Apache License 2.0) — the optional speech to text on your own PC, in many languages.
* **[Moonshine](https://github.com/moonshine-ai/moonshine)** (Moonshine AI, MIT License) — the optional English speech to text on your own PC.
* **[Chatterbox](https://github.com/resemble-ai/chatterbox)** (Resemble AI, MIT License) — the optional Chatterbox voice.
* **[Google AI Studio Decisions API](https://aistudio.google.com/docs/decisions-api)** (Google) — the optional
  **Google Decisions** choice for SkyrimNet's quick decisions, using your own Gemini key.
* **[llama.cpp's decision models](https://huggingface.co/blog/ggml-org/decision-models-in-llamacpp)** (ggml-org) — what
  answers SkyrimNet's quick decisions locally: **Kev-4B** (Apache License 2.0, built on Qwen3.5 by the Qwen team at
  Alibaba Cloud) **Laya** (Apache License 2.0, built on ModernBERT by Answer.AI and LightOn), and **d3-nano** (Apache License 2.0, by the
  vLLM Semantic Router team), in the form llama.cpp uses; and Liquid AI's **d1-3B** (LFM Open License v1.0; MultiProxy only
  links to the download).
* **[Grok Build](https://x.ai/news/grok-build-cli)** and the **[xAI API](https://docs.x.ai)** (xAI) — the Grok app
  MultiProxy runs for a SuperGrok subscription, and the service behind an xAI key.
* **[Inworld](https://inworld.ai)** — the service MultiProxy reaches with an Inworld key, for chat, quick decisions, voice, and speech to text.
* **[Continuum](https://continuumcode.ai)** — the service MultiProxy reaches with a Continuum plan key.
* **[Gemini](https://ai.google.dev)** (Google) — the service behind a Google AI Studio key.
* **[DeepSeek](https://www.deepseek.com)** — the service behind a DeepSeek key.
* **[TypeSafe](https://typesafe.ai)** — the service behind a TypeSafe (Jev) key.
* **[Perplexity](https://www.perplexity.ai)** — the service behind a Perplexity key, used for quick decisions. Its Decisions API is documented at https://docs.perplexity.ai.
* **[LM Studio](https://lmstudio.ai)** (Element Labs) — the program MultiProxy can use to run models on your own PC.
* **[Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/)** (Cloudflare), **[Mistral](https://mistral.ai)** and **[Groq](https://groq.com)** — the services behind their free-allowance keys.
* **[SkyrimNet Example Plugin](https://github.com/FatelessAI/SkyrimNet-ExamplePlugin)** (Fateless.Ai and MinLL, MIT License) - the Skyrim mod's way of finding SkyrimNet and listening to its events comes from this example.
* **[SeverActions](https://github.com/Severause/SeverActions)** (Severause) — MultiProxy's Skyrim mod recognizes the followers SeverActions adds so their voices stay ready. No SeverActions code is used.
