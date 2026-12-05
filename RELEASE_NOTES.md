# v5.0.0 — A new look and a quick switch

![A painterly fantasy illustration of gloved hands placing glowing soul gems on a carved rack in a candlelit Nordic hall, with coloured swirls rising from a barrel marked MultiProxy 5.0.](https://raw.githubusercontent.com/awesmdiver/skyrimnet-multiproxy/master/assets/release-banner-v5-0-0.jpg)

## ✨ What's New

**Pick all your models together, hear lines sooner, and enjoy a fresh look.**

### Quick Switch
- **Quick Switch:** Pick models for chat, decisions, voice, and speech to text on a new tab right after **Overview**, and swap back anytime with **Undo**.
- **Classic mode:** Prefer the old way? Choose **Classic** during setup to keep things as they were.

### Routing
- **A map for every job:** Pick a job in **Routing** to see its first-choice model and backups linked by arrows, plus how often each answered today.
- **Edit on the map:** Add, reorder, or remove models right on the map, choose **Primary, then backups**, **Take turns**, or **Fastest right now**, and try it with **Test this flow**.
- **Presets:** Save your whole routing setup as a preset to switch between anytime, or copy a flow to other jobs.
- **Custom routes:** Create a named route in **Routing** (like "companion") with its own models and backups. Then in SkyrimNet, pick a character under **Characters**, open **Overrides** → **Dialogue Model**, set **Provider** to **MultiProxy** and **Model** to `job/companion`. The route shows who uses it.

### Voices
- **Streaming voice:** Hear lines start sooner while they are still being made (works only with Breeze, on this PC or another); pick **Streaming voice** on the **Voice** tab and follow the steps to set SkyrimNet to its Inworld voice engine.
- **New Voice tab:** Pick your voice and how it should sound on a clear card, adjust emotion from **Subtle** to **Dramatic** with **Preview**, and try it with **Test**.
- **Ready voices:** Your companions and followers (including SeverActions followers) stay ready to speak, and you can pin others or use **Make voice** for someone nearby without a voice.
- **Fix this voice:** Pick a new voice for someone from their own lines, and restore the old one anytime.
- **One set of voices per playthrough:** Each playthrough keeps its own characters' voices.
- **More voice options:** VoxCPM2 and MOSS-TTS Nano join Higgs, Qwen3-TTS, and Breeze.
- **Speech to text at home:** Talk to NPCs using Qwen3-ASR or Moonshine on your own PC, or use xAI or Inworld.
- **Better lip sync:** Character mouths now follow streamed lines too.
- **Talking goes first:** Dialogue and voices go ahead of background work when an AI is busy, so conversations keep flowing.

### Inworld
- **Shared Inworld key:** Use your Inworld key for chat, decisions, voice, and speech to text.

### Decisions
- **More local decision models:** Run d3-nano and d1-3B on your own PC to handle NPC decisions.

### A fresh look
- **Cleaner layout:** Every tab now uses clear cards, with a **Status key** on **Overview**, a **Jump to** row on long pages, and a **Glossary** you can filter.
- **Quick Test:** Try a reply and hear it spoken sentence by sentence, and pick a voice for each character in back-and-forth scenes.
- **Speeds:** Track AI usage by job and by service.

### Good to know
- **Back up first:** Before you install, read `BACKUP-INSTALL-AND-GO-BACK.txt` in the downloads below. It shows how to back up, install, and go back if you need to. MultiProxy also backs up your settings before the update starts.
- **Install the new Skyrim mod too:** The new SkyrimNet MultiProxy mod shares speaker and companion info with MultiProxy; setup guides you through installing it, and MultiProxy warns you if it is missing or older than MultiProxy.
- **Courier:** Press **Update Courier** on your other PCs to update them.

Smaller fixes and polish: runs with no AI service set up (voices or decisions only), clearer messages on AMD and Intel graphics cards, a notice when a new version is out, calmer buttons, and other small fixes.
