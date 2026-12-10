# MultiProxy Help

<!-- Final wording: Gemini Pro pass (2026-10-01) on the design-side draft, with a few fact corrections.
     Source facts: docs/help/provider-facts.md. The dashboard's Help tab is built from this file. -->

## START HERE

### How MultiProxy works

**Summary:** SkyrimNet only ever talks to MultiProxy, using a single address. MultiProxy is like a switchboard: it passes each request on to whichever AI you picked. You pick the AI in **Quick Switch**, or by typing a model name into SkyrimNet.
**You need:** SkyrimNet, and at least one AI set up on the **Providers** tab.

**Start here:**
1. Open the **Help** tab.
2. Pick **Which AI should I use?** (the first page).
3. Pick your provider on the left and follow the steps.
4. Click the button at the bottom to open its **Providers** card.

Next, set up Quick Switch. The **Quick Switch** page explains how, so you never have to touch SkyrimNet's model settings again.

**Set it up** (in SkyrimNet, just once):
1. In SkyrimNet's own settings page, go to **AI > Providers** and press **+ Add Custom Provider**.
2. Name it **SkyrimNet MultiProxy**.
3. Paste MultiProxy's address into **API Endpoint** (find it in **Settings** under **SkyrimNet connection**, called **MultiProxy's address**), and set **API Style** to **Chat Completions**.
4. Leave the **API Key** box completely empty. MultiProxy keeps your keys safe, so SkyrimNet does not need them.
5. Go to **AI > Models**. For each job you want MultiProxy to handle (like Dialogue or Combat), pick **SkyrimNet MultiProxy** in the **Provider** list and paste a model name from this dashboard into the **Model** box. Every model in the **Providers** tab has a **Copy model name** button to get the exact name.

**Use it in SkyrimNet:** Pick the service for each task in **Quick Switch**. Want to choose by job instead? In the **Routing** tab you can pick which model answers Dialogue, Combat, Memory and the other jobs, with backups if one fails. Nothing changes until you do. [Routing](#help/routing) explains how.

**Manual setup without Quick Switch:**
You tell MultiProxy which AI to use by typing a **model name** into SkyrimNet. The first part of the name tells MultiProxy where to send it.
- `claude-sonnet-5-5` (no first part) goes to Claude.
- `gemini/gemini-3.8-flash` goes to Gemini.
- `local/gemma-4-12b` goes to a model running on this device.
- `laptop/gemma-4-12b` goes to a model on your device nicknamed "laptop".

**Good to know:**
- Use **+ Add model to rotation** in SkyrimNet to let a job take turns between different models.
- You can also type several models separated by commas in one **Model** box: MultiProxy will take turns between them.
- A green dot on the icon by your clock means it is working; yellow means starting or no models ready yet; red means stopped.
- If the dot is red, pick **Start MultiProxy**. If it stays red, hover the icon to read why, then pick **View recent activity**.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Installing it | Double-click the MultiProxy installer. Page 1: press Next (the two folders are fine as they are). Old-settings page (only appears if you used the zip before): pick the old folder, or press Next. Page 2: press "Open folder" and drag the mod file into Vortex or MO2 (you can also do this later). Page 3: leave the ticks as they are, optionally choose where models are saved, and press Install. Last page: leave "Open the dashboard now" ticked and press Finish. MultiProxy is ready by your clock. |
| Removing it | Windows Settings > Apps > SkyrimNet MultiProxy > Uninstall; tick what to delete. |
| The icon by your clock | Look for the small M icon by the clock (it is started by the installer, the Start menu, or the Skyrim mod). |
| Open MultiProxy | Double-click the icon (or pick "Open dashboard"). |
| Dot colours | Green means it is working; yellow means starting or no models ready yet; red means stopped. |
| Start MultiProxy | If the dot is red, pick "Start MultiProxy". If it stays red, hover the icon to read why, then pick "View recent activity". |
| Start with Windows | Tick it if you want MultiProxy ready every time. |
| Start and stop with Skyrim | Tick it to have MultiProxy open and close with the game (install the mod first). |
| Quit MultiProxy | Closes everything. |

### Quick Switch

**Summary:** One page where you choose the AI for every SkyrimNet task, so you never have to touch SkyrimNet's model settings again. Set SkyrimNet up once, then switch providers and models here whenever you like, even in the middle of a game. Requests already running finish on the model they started with; the next one uses your new choice.
**You need:** At least one provider set up on the **Providers** tab (a subscription, a key, or a model on one of your devices). Quick Switch itself is free and you can turn it off again any time.

**Set it up** (once):
1. In MultiProxy, open the **Quick Switch** tab and press **Turn it on**.
2. In SkyrimNet, go to **AI > Models**. For each task you want MultiProxy to manage, pick **MultiProxy** as the provider and type that task's own name as the model name, like `multiproxy/dialogue`. (Settings lists every task's name with a copy icon, and **Import the MultiProxy preset** fills them all in for you.) A task you leave alone keeps SkyrimNet's own choice.
3. From then on, choose the service and model for each task in the **Quick Switch** tab.

**Use it:**
- Pick a **Service** and a **Model** for any task. The next request uses it.
- **Everything else** answers any task that has no choice of its own.
- **A task with more than one model** (SkyrimNet let you add models to a rotation, and the setup copies them) shows **Change**. Open it to change or remove each model, choose **Take turns** or **First one, the other as backup**, or press **Use just one model**. Adding another model comes in a later version.
- **Set several at once** changes a group of tasks together. **Search tasks** and **Show all** help you find one.
- **Save as new preset** keeps your whole setup under a name, so you can swap setups in one click (a cheap one for everyday, a fancy one for a special scene). **Undo** takes your last change back.
- In the **Providers** tab, **Use model** opens this page with that model ready and asks which task should use it.
- A line next to a task's model appears only when something is wrong (out of credits, a key not accepted, a device off, a service down), with what is covering for it.

**Good to know:**
- **Going back to the old way:** Quick Switch only works when SkyrimNet sends the name `multiproxy`. If you stop using Quick Switch, put SkyrimNet's models back: in SkyrimNet's **Model Presets** choose **Before MultiProxy** (the preset MultiProxy saved of your earlier setup). MultiProxy warns you in the **Routing** tab if SkyrimNet still uses the MultiProxy preset while Quick Switch is off.
- **Quick Switch and Routing work together.** Quick Switch picks one model per task. Want backups for a task? Set it up in **Routing**: Quick Switch then shows **Set in Routing** with **Edit in Routing**, and **Switch back to Quick Switch** hands it back.
- **Without Quick Switch** (Classic use) you type a model name into SkyrimNet yourself. The **Providers** tab then shows a copy icon next to each model, so you can paste the exact name.
- Undo reverts your last model change. It cannot take back answers already delivered or any charges.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Service | The provider that answers a task. |
| Model | The model that answers a task. |
| Everything else | Answers any task that has no choice of its own. |
| Set several at once | Changes a group of tasks together. |
| Change (a task with two or more models) | Opens the row to change or remove each model, or use just one. |
| Search tasks / Show all | Help you find one task. |
| Save as new preset | Keeps your whole setup under a name, so you can swap setups in one click. |
| Undo | Takes your last change back. |
| Use model (Providers tab) | Opens Quick Switch with that model ready and asks which task should use it. |
| Starting and stopping a service | Done on its own page (**Voice**, **Local device**, **Decisions**), not here. |

### Going back to an older version

**Summary:** If a new version of MultiProxy gives you trouble, you can go back to the one you had. Your settings are kept, and MultiProxy saves a copy of them before the first start of every new version, so going back is safe.
**You need:** The older installer, and about five minutes. You do not need your models or your voice files again: going back never touches them.

**Set it up** (go back):
1. Quit MultiProxy (tray menu, **Quit**), so nothing is writing your settings.
2. Install the older version over the new one with its installer. Nothing is removed.
3. Open your settings folder (the **Settings** page shows where; by default `%APPDATA%\SkyrimNet MultiProxy`) and its `backups` folder. Each folder inside is named after the version it came from and the time, like `4.3.0-2026-11-23`.
4. Copy `config.json` out of the backup folder for the version you are going back to, into the settings folder, replacing the one there. (Copy `speed_history.db` too if you want your speed history back. Delete `speed_history.db-wal` and `speed_history.db-shm` first if they exist.)
5. Start MultiProxy.
6. In SkyrimNet, set the models back to the plain name `multiproxy`. Version 5.0 names each task, like `multiproxy/dialogue`, and older versions do not know those names. Importing the older version's preset does it for you.

**Good to know:**
- Without the backup copy, MultiProxy still starts: an older version keeps every setting it does not know and ignores the new ones. The backup just gives you your exact old settings.
- **Keep your backup private.** A backup copy of your settings holds your API keys, so do not share it or post it anywhere. MultiProxy never deletes these copies by itself; delete the old ones once you no longer need them.
- Quick Switch does not exist in versions before 5.0. Your choices still work there as ordinary routes in the **Routing** tab, which is the only place to see them.
- If you upgrade again later, MultiProxy may not make a fresh backup, so copy your settings folder yourself first if you changed things while on the older version.
- A Courier on another device stays as it is. An older MultiProxy cannot send it an older update, and that does no harm.

### Which AI should I use?

There are four main kinds, and you are completely free to mix and match them!

| Kind | What it costs | Providers |
| :--- | :--- | :--- |
| **A subscription you already pay for** | Nothing extra | Claude, Codex (ChatGPT), Google Antigravity, Grok (SuperGrok) |
| **Pay-as-you-go with a key** | A little per reply | GLM (z.ai), Nano-GPT, OpenAI, DeepSeek, Gemini, xAI, Continuum, Kilo Gateway, TypeSafe (Jev), Perplexity, Inworld, Qwen Cloud |
| **A small free allowance with a key** | Free, but small | Cloudflare Workers AI, Mistral, Groq |
| **Your own hardware** | Free | Local device, Ollama, LM Studio, Other devices |

A green dot next to a provider means it is ready to go. A grey dot just means it isn't set up yet. Don't worry about the grey dots: you only need one green one to play!

---

## SUBSCRIPTIONS (NO KEY)

### Claude

**Summary:** Anthropic's Claude, using the Claude subscription you already pay for. There is no key and no per-reply charge.
**You need:** A Claude plan that includes Claude Code (Pro, Max, Team, or Enterprise; the free plan doesn't include this), and Anthropic's free **Claude Code** app installed on this device.

**Set it up:**
1. Install Claude Code: open PowerShell and run `irm https://claude.ai/install.ps1 | iex` (full instructions are at code.claude.com/docs/en/setup).
2. Run `claude` once and sign in when your web browser opens.
3. Restart MultiProxy. The Claude dot will turn green.

**Use it in SkyrimNet:** Pick **Claude** in **Quick Switch**.

**Manual setup without Quick Switch:**
Type just the plain model name with nothing in front, like `claude-sonnet-5-5`.

**Good to know:**
- It just uses your normal subscription: no key, no per-reply charge.
- ⚠️ Using a subscription this way sits in a grey area of Anthropic's terms. It could stop working at any time, and your account could be affected. Use it knowing that.
- If Claude suddenly stops answering during a game, just restart MultiProxy.
- If the Claude dot is orange, read the line under it and see the fix in the table below.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Orange dot fix | Read the line under the dot, then: 1) **Update Claude Code.** In a terminal, run `claude update`. Check it worked with `claude --version`. 2) **Sign in again.** Run `claude` and sign in when asked. Test it with `claude --print "say ok"`. It should answer. 3) **Restart MultiProxy.** The Claude dot will turn green. |
| Claude on another device | On a device that runs Courier, MultiProxy can install Claude and sign it in for you. The sign-in code comes from Claude's own `claude setup-token` command, which prints it for you to paste in. MultiProxy sends the code to the Courier on that device over your home network, and it is kept only on that device, in Courier's own folder. Signing out or uninstalling Claude there deletes it. |

### Codex (ChatGPT)

**Summary:** OpenAI's models, using your ChatGPT subscription and OpenAI's **Codex** app.
**You need:** A ChatGPT plan that includes Codex (check OpenAI's site to see which plans do), and the Codex app itself.

**Set it up:**
1. Install it: open a terminal and run `npm install -g @openai/codex`. This needs Node.js on your device first; it's free from nodejs.org.
2. Run `codex login` once and sign in with your ChatGPT account.
3. On the Codex panel here in the dashboard, press **Check for models**.

**Use it in SkyrimNet:** Pick **Codex** in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `codex/MODEL`, like `codex/gpt-5.5`.

**Good to know:**
- This is a bit slower than the others. Each reply runs the Codex app from scratch, and the whole reply arrives all at once instead of streaming in.
- It is text only. It can't look at pictures of your game.
- This is completely different from the **OpenAI** provider below, which uses a paid key.
- A name that is not valid fails with Codex's own error, just as it would if you typed it by hand.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Add an unlisted model | The list only shows a few recommended models. To use one that isn't listed, type its name in the **Model name** box and press **Add model** (or use the **Add an unlisted model** tab) so it stays in your list. |
| Extra providers | The Codex panel keeps its own separate list of extra providers: **Add built-in provider** for OpenAI, Ollama or LM Studio, **Add custom provider** for any other service. MultiProxy never reads or changes your real `~/.codex/config.toml`. |
| Custom provider format | A custom provider has to speak Codex's own Responses format (most modern OpenAI-compatible services do; an older Chat Completions-only service will not work here). |

### Google Antigravity

**Summary:** Google's **Antigravity** app, linked to your Google account so your Google AI Pro or Ultra plan covers the chat.
**You need:** A Google AI Pro or Ultra subscription and the Antigravity app (called `agy`).

**Set it up:**
1. Install it: open PowerShell and run `irm https://antigravity.google/cli/install.ps1 | iex` (more details at antigravity.google).
2. Run `agy` once and sign in with your Google account.
3. On the Antigravity panel here, press **Check for models**.

**Use it in SkyrimNet:** Pick **Google Antigravity** in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `geminicli/MODEL`, like `geminicli/gemini-3.8-flash-high`. Yes, the name to type here is `geminicli`, not `gemini`.

**Good to know:**
- It isn't just Gemini! Depending on your plan, you might also see Claude and other models listed here.
- It runs a bit slower than the key-based providers, and is the slowest option if you are using pictures.
- Your allowance resets on a rolling basis. To check what you have left, run `agy` in your terminal and type `/usage`.
- This is different from the **Gemini** provider below, which uses a key.

### Grok (SuperGrok)

**Summary:** xAI's **Grok** app (called `grok`), signed in with your SuperGrok or X Premium+ account, so your plan covers the chat.
**You need:** A SuperGrok or X Premium+ subscription and the Grok app.

**Set it up:**
1. Install it: open PowerShell and run `irm https://x.ai/cli/install.ps1 | iex` (more details at x.ai).
2. Run `grok login` once and sign in. (No browser on this device? Run `grok login --device-code` instead.)
3. On the Grok panel here, press **Check for models**.

**Use it in SkyrimNet:** Pick **Grok** in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `grok/MODEL`, like `grok/grok-4.6`. The name to type here is `grok/`, not `xai/`.

**Good to know:**
- It runs a bit slower than the key-based providers, because the Grok app starts fresh for each reply.
- Pictures aren't sent to Grok here.
- Your plan has its own usage limits. Check xAI's site for what yours allows.
- This is different from **xAI (API key)** below, which is paid per use.

---

## PAY-AS-YOU-GO (A KEY)

All of these work exactly the same way: you make an account on their website, create a secret "key", paste that key into the provider's panel in the Providers tab, and press **Save**. Your keys are stored on this device only.

### GLM (z.ai)

**Summary:** Z.ai's GLM models, paid by what you use. A good pick if you already have a z.ai account.
**You need:** A z.ai account with a little bit of money added to the balance.

**Set it up** (in the **Providers** tab):
1. Create a key at z.ai/manage-apikey/apikey-list.
2. Paste it into the panel and press **Save**.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `glmzai/MODEL`, like `glmzai/glm-5.3`. Make sure to use `glmzai`, not just `glm`!

**Good to know:**
- Z.ai limits how many requests you can run at the exact same time. MultiProxy handles this by sending 6 at a time and politely queueing the rest.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Advanced: Concurrent jobs (in Settings) | How many requests go to z.ai at once. It starts at 6. If your z.ai plan allows more (or fewer), change the number here. |

### Nano-GPT

**Summary:** A fantastic all-in-one key that unlocks hundreds of models from different makers, including uncensored roleplay models.
**You need:** A nano-gpt.com account with a little bit of balance.

**Set it up** (in the **Providers** tab):
1. Create a key at nano-gpt.com/api.
2. Paste it into the panel and press **Save**.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `nano/MODEL`, like `nano/qwen/qwen3.8-27b-uncensored`.

**Good to know:**
- The panel here only lists a couple of models to get you started, but absolutely any model name from Nano-GPT's site will work as long as you put `nano/` in front of it.

### OpenAI

**Summary:** OpenAI's own paid developer service. Remember, this is not your ChatGPT subscription. That is **Codex**.
**You need:** An OpenAI developer account with your billing information set up.

**Set it up** (in the **Providers** tab):
1. Create a key at platform.openai.com/api-keys.
2. Paste it into the panel and press **Save**.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `openai/MODEL`, like `openai/gpt-5.5`.

**Good to know:**
- You never need an OpenAI key just to use MultiProxy itself!

### DeepSeek

**Summary:** DeepSeek's own paid service. It is known for being cheap.
**You need:** A DeepSeek account with a little bit of balance.

**Set it up** (in the **Providers** tab):
1. Create a key at platform.deepseek.com/api_keys.
2. Paste it into the panel and press **Save**.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `deepseek/MODEL`, like `deepseek/deepseek-flash`.

**Good to know:**
- Its models think before they answer, and that thinking counts toward the length of the reply.

### Gemini

**Summary:** Google's Gemini models using a Google AI Studio key. This is different from your Google subscription, which is **Antigravity**. Gemini is fantastic at reading pictures!
**You need:** A standard Google account.

**Set it up** (in the **Providers** tab):
1. Create a key at aistudio.google.com/apikey.
2. Paste it into the panel and press **Save**. The panel will then light up and show you the models your key can use.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `gemini/MODEL`, like `gemini/gemini-3.8-flash`.

**Good to know:**
- There is a free tier available, but it only allows a few requests per minute. A busy Skyrim scene with lots of NPCs talking can easily exceed this limit.

### xAI (API key)

**Summary:** xAI's Grok models using a key from xAI's console. This is different from a SuperGrok subscription, which is **Grok (SuperGrok)** above.
**You need:** An xAI account with some credit on it.

**Set it up** (in the **Providers** tab):
1. Create a key at console.x.ai.
2. Paste it into the panel and press **Save**. The panel will then light up and show you the models your key can use.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `xai/MODEL`, like `xai/grok-4`.

**Good to know:**
- You pay xAI for what you use, so a busy scene costs more than a quiet one.

### Continuum (plan key)

**Summary:** Continuum's AI service, using a personal key from your Continuum plan, so replies come out of your plan instead of a separate bill.
**You need:** A Continuum plan, and a key from your account.

**Set it up** (in the **Providers** tab):
1. Open your Continuum account, go to Settings, then Account, and make a key in the Inference API part. It starts with `cont_sk_`.
2. Paste it in and press **Save**. (If it doesn't start with `cont_sk_`, you will be asked once before it saves.)
3. Press **Check for models**. The panel shows the models your key can use.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `continuum/MODEL`, like `continuum/claude-opus-5-5`.

**Good to know:**
- Every reply counts against your Continuum plan's weekly budget. A busy scene uses it up faster than a quiet one.
- The dot turns amber if Continuum says it doesn't accept the key, and says so on the panel.

### Kilo Gateway

**Summary:** Kilo's gateway service. Like Nano-GPT, it gives you one key to access hundreds of models from many different makers.
**You need:** A Kilo account.

**Set it up** (in the **Providers** tab):
1. Get a key at kilo.ai.
2. Paste it into the panel and press **Save**.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `kilo/MAKER/MODEL`, like `kilo/anthropic/claude-sonnet-5`.

**Good to know:**
- Pay close attention to the model names on their site, as you need to include the maker's name.

### TypeSafe (Jev)

**Summary:** Jev is a tiny AI dedicated purely to making SkyrimNet's quick background decisions, like figuring out an NPC's mood, who should speak next, or who you are talking to. It does not write actual dialogue.
**You need:** A TypeSafe key from typesafe.ai.

**Set it up** (in the **Providers** tab):
1. Paste your key into the panel and press **Save**.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `typesafe/jev-latest`.

If you set SkyrimNet up by hand: in SkyrimNet, add a second custom provider just for decisions:
1. Set its **API Style** to **System One (TypeSafe)**.
2. Give it MultiProxy's address ending in `/v1/systemone`, like `http://127.0.0.1:8000/v1/systemone`.
3. Type any word into its **API Key** box. SkyrimNet won't send decisions to a provider with an empty key; MultiProxy ignores whatever you type there.
4. Pick that provider on the **Decisions** card under AI > Models.

**Good to know:**
- Want this for free? MultiProxy can run its own small decision model right on your hardware. Check out **Quick decisions** to see how!
- Don't have a key? No problem! One of your other AIs will just answer those decisions instead.
- There is no Quick Test button for Jev, because it isn't meant for chatting.

### Perplexity

**Summary:** A cloud AI from Perplexity. It answers the quick background questions SkyrimNet asks while you play, like an NPC's mood, who speaks next, or who you are talking to. It never writes dialogue.
**You need:** A Perplexity API key from console.perplexity.ai. It starts with `pplx-`.

**Set it up** (in the **Providers** tab):
1. Sign up at console.perplexity.ai and create an API key.
2. Open **Perplexity**, paste your key and press **Save**.
3. Optional: In the **Decisions** tab, drag Perplexity to the top of **Who answers decisions**.

**Use it in SkyrimNet:** There is nothing new to type. Perplexity answers the decisions SkyrimNet already sends to MultiProxy. See **Quick decisions** to learn how to add it.

**Good to know:**
- It only answers decisions. It never appears in your chat model lists, in **Routing**, or in **Quick Test**.
- If Perplexity rejects your key, the card will tell you. Paste the key again or make a new one.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Standard model | Costs $0.02 per million input tokens, and nothing for the answers. |
| Cheaper and faster (in the **Decisions** tab) | Costs $0.01 per million input tokens. |
| Who answers decisions (in the **Decisions** tab) | Decisions run in this order: your own local decision model, TypeSafe, Perplexity, Google, then Nano-GPT. If one fails, the next one tries. |

### Cloudflare Workers AI

**Summary:** Cloudflare's AI service. You get a small free allowance every day, and it starts over at midnight (UTC). It is handy for trying MultiProxy out, or as a spare.
**You need:** A Cloudflare account. It's free.

**Set it up** (in the **Providers** tab):
1. Open dash.cloudflare.com, go to **Workers AI**, and press **Use REST API**.
2. Press **Create a Workers AI API Token**, then **Create API Token**, and copy the token. Your **Account ID** is on the same page.
3. Paste your Account ID, a colon (`:`) and the token into the box, with no spaces, and press **Save**.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `cloudflare/@cf/MAKER/MODEL`, like `cloudflare/@cf/qwen/qwen3-30b-a3b-fp8`.

**Good to know:**
- The allowance is roughly 70 to 400 replies a day, depending on the model. The note beside each model says about how many. It will not last a long, busy session.
- When it runs out, Cloudflare says no until the next day, and another AI can answer instead.
- Some of Cloudflare's biggest models need its paid plan, and say no on the free one.

### Mistral

**Summary:** Mistral's AI service. The free plan has a small allowance, so it is handy for trying MultiProxy out, or as a spare.
**You need:** A Mistral account. The free plan may ask you for a phone number.

**Set it up** (in the **Providers** tab):
1. Open console.mistral.ai, go to **API Keys**, and make a key.
2. Paste it into the panel and press **Save**.
3. Press **Check for models**. The panel shows the models your key can use today.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `mistral/MODEL`, like `mistral/mistral-small-2603`.

**Good to know:**
- ⚠️ On the free plan, Mistral may use what you send to train its AI. Your NPCs' conversations are part of that. You can switch it off in Mistral's settings, under Privacy.
- The free plan is slow to take many requests at once. MultiProxy sends two at a time and the rest wait in line.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| **Requests at once** | Change how many requests MultiProxy sends to Mistral at once (two by default) under **Advanced** in **Settings**. |

### Groq

**Summary:** Groq's AI service. The free plan is very small, so it is handy for trying MultiProxy out, but not as your main AI.
**You need:** A Groq account.

**Set it up** (in the **Providers** tab):
1. Open console.groq.com/keys and make a key.
2. Paste it into the panel and press **Save**.
3. Press **Check for models**. The panel shows the models your key can use today.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `groq/MODEL`, like `groq/openai/gpt-oss-20b`.

**Good to know:**
- The free plan only allows a few replies a minute, so a busy scene runs out within minutes.
- Groq retires models often. **Check for models** shows what works today.

### Inworld

**Summary:** Inworld's AI service. One key gives you chat models and, as a preview, Inworld's own decision models. It is pay as you go, charged by Inworld.
**You need:** An Inworld account with a key.

**Set it up** (in the **Providers** tab):
1. Open platform.inworld.ai and make a key.
2. Paste the key exactly as the Portal shows it and press **Save**.
3. Press **Check for models**. The panel shows the models your key can use today.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `inworld/MODEL`, like `inworld/openai/gpt-5.4`.

**Good to know:**
- It is pay as you go, charged by Inworld. Check your account for prices and any free credit.
- The same key can answer decisions: in the Decisions page, pick **My Inworld key** in the list.

### Breeze (In cloud)

**Summary:** Breeze's online service makes new voices for your NPCs. It writes no dialogue and doesn't speak the lines.
**You need:** A Breeze account with a key.

**Set it up** (in the **Providers** tab):
1. Open breezeblue.ai/app/developer/api-keys and make a key.
2. Paste the key and press **Save**.
3. Press **Check key** until the status says **Works**.

**Make voices with it** (in the **Voice** tab):
1. Go to **NPC voices**.
2. Under **Make voices**, pick **In cloud**.
3. Turn on **Automatic voices**, or write one NPC's voice yourself in **Custom voice**.

**Use it in SkyrimNet:** Nothing to set there: MultiProxy gives each voice to SkyrimNet for you.

**Good to know:**
- Each voice uses credits from your Breeze account. Check Breeze's site for what your plan includes.
- For an automatic voice, Breeze is sent a short description (from their profile and bio, or race and sex) and one short sample sentence.
- For a custom voice, it is sent the details you wrote and a sample line.
- Nothing is saved to your Breeze account.
- Your own voice setup on the **Voice** tab still speaks the lines.
- **Use in cloud if needed** lets Breeze step in when your own device can't make a voice.

### Qwen Cloud

**Summary:** Alibaba's Qwen models. It is pay as you go, charged by Alibaba.
**You need:** A Qwen Cloud account with a key (an Alibaba Cloud Model Studio key works too).

**Set it up** (in the **Providers** tab):
1. Open home.qwencloud.com/api-keys and make a key.
2. Paste it into the panel and press **Save**.
3. MultiProxy finds your key's region and shows the models it can use.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `qwen/MODEL`, like `qwen/qwen-plus`.

**Good to know:**
- It is pay as you go, charged by Alibaba. Check your account for prices and any free credit.
- A key works only in the region it was made in. MultiProxy tries Singapore, then the US, then Beijing.

---

## YOUR OWN HARDWARE (FREE)

### Local device

**Summary:** Run AI models right on your own graphics card. MultiProxy does the heavy lifting: it downloads the open-source engine (llama.cpp) and the models for you. It's free, private, and needs no internet once everything is downloaded.
**You need:** A graphics card with enough memory (Skyrim needs a lot too, which is why there's a fit check).

**Set it up** (in the **Local device** tab):
1. **Set up local models.** MultiProxy looks at your graphics card and picks the best version of the **Model engine (llama.cpp)** for it (the open-source program that runs the models). Just press Download. When a newer version is out, a line says so, with an **Update llama.cpp** button.
2. **Pick where models are saved.** These files are huge (up to 20 GB each!), so pick a hard drive with plenty of space.
3. **Pick a model** and press Download. A yellow dot means the model is a tight squeeze or too big to run alongside Skyrim; hover your mouse over the dot to see why.
4. Press **Start**. A model you start comes back when MultiProxy starts. One you shut down stays off.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `local/MODEL` as the model name, like `local/gemma-4-12b`. Each row has a handy **Copy** button.

**Good to know:**
- **Graphics memory is shared with Skyrim.** The top of the tab shows what Skyrim, your models and your PC are using right now. If graphics memory gets nearly full while Skyrim runs, MultiProxy stops its own chat model to protect the game. See **The memory guard**.
- **Downloads can be paused.** Every download shows a **Pause** button and tells you how much time is left once it works out the speed. A paused download keeps its progress, even if you close MultiProxy. Press **Resume** to carry on.
- **A model too big for this device still downloads fine.** That's handy if you want to move it to a spare computer (see **Other devices**).
- **Already have a model file?** Click **Add it here…** under the model list to use it exactly where it sits.
- **Small model?** SkyrimNet's **Local Models prompts** plugin gives shorter prompts it handles better. [Get it on fateless.ai ›](https://fateless.ai/plugins/min/skyrimnet-prompts-local-models)

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Dot on a model (yellow) | The model is a tight squeeze or too big to run alongside Skyrim. Hover over the dot to see why. |
| Pause / Resume | Pause a download. It keeps its progress, even if you close MultiProxy. Resume carries on. |
| Update llama.cpp | Shows when a newer version of the Model engine (llama.cpp) is out. |
| Graphics memory (top of the tab) | Shows exactly what Skyrim, your models and your PC are using right now. |
| Skyrim's peak memory | Below the model list. The highest amount of graphics memory the game has used on this PC. It forgets readings older than two weeks. MultiProxy uses this peak to make sure the game always has enough room. |
| Reset tracker | Forgets Skyrim's peak memory right away, so you can measure again while you play. |
| Shut down | Frees up your memory immediately, until you press Start again. |
| Models too big for this device | They still download fine, so you can move them to a spare computer (see **Other devices**). |
| Graphics memory nearly full | While Skyrim runs, MultiProxy stops its own chat model to protect the game. See **The memory guard**. |
| How models run on this device | A box with two columns of related settings, side by side. |
| Memory to keep free for the game | Tells llama.cpp how much graphics memory to leave for Skyrim when it fits a model onto the card. Bigger is safer for the game; smaller lets the model use more. It is worked out from the most memory Skyrim has used on this device, and a device with no game keeps 1 GB. It only applies while **Graphics card layers** is on Automatic (it greys out when you pick a layer count). |
| Memory per conversation | Shared by **Requests at the same time**, so each request gets its share of the pages shown under it. |
| Smaller cache (q8_0) | Halves the cache memory with almost no loss in quality. |
| Speed boost for long prompts | Stays on while the smaller cache is used, because turning it off with the smaller cache would stop the model from starting. |
| Add it here… | Under the model list. Use a model file you already downloaded from the internet, exactly where it sits. Model files like this end in `.gguf`; if the model sees pictures, it also needs its matching vision file (the `mmproj` file). |

### Ollama

**Summary:** Ollama is a popular, free app that runs AI models on your device. MultiProxy happily talks to it if you have it running.
**You need:** The Ollama app, from ollama.com/download.

**Set it up** (in the **Providers** tab):
1. Install Ollama.
2. Open your terminal and download a model, for example `ollama pull gemma4:12b`.
3. Press **Check for models** on the Ollama panel in the dashboard.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `ollama/MODEL` as the model name, like `ollama/gemma4:12b`.

**Good to know:**
- **Ollama Cloud:** If you paste an Ollama Cloud key in, this provider uses Ollama's cloud models instead of your local ones. You can use one or the other here, not both at the same time.
- Running Ollama on a different computer? Use the **Other devices** tab instead!

### LM Studio

**Summary:** LM Studio is a great free app that lets you browse, download and run models on your device.
**You need:** LM Studio, from lmstudio.ai/download.

**Set it up** (in the **Providers** tab):
1. Install LM Studio.
2. Use it to download a model.
3. Start its local server. (MultiProxy can even start the server for you!)

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `lmstudio/MODEL` as the model name, like `lmstudio/qwen/qwen3-4b`.

**Good to know:**
- LM Studio's server is at `localhost:1234` unless you change it.
- The **Start LM Studio's server** button needs LM Studio's command-line tool. In LM Studio, open Settings and click **Install CLI** once.
- Running LM Studio on a different computer? Use the **Other devices** tab instead!

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Address box (Providers tab) | LM Studio's server is at `localhost:1234` unless you change it. Only touch the box if LM Studio runs on another device. |
| Use the default | Puts the address back to the usual one. |
| Start LM Studio's server | Starts the server for you. Needs LM Studio's command-line tool: in LM Studio, open Settings and click **Install CLI** once. |

### Other devices

**Summary:** Run the AI on a totally different computer in your house, like a spare desktop or a laptop, so your main device keeps all its graphics power for Skyrim. You put a tiny helper program, the **MultiProxy Courier**, on the second computer, and manage everything from your main device.
**You need:** Another device on your home network. It can already have Ollama or LM Studio installed, or be completely blank: the Courier brings its own engine.

**Set it up** (in the **Other devices** tab):
1. Under **Add a device**, press **Windows**. This copies the download link. Go to your second device, open a web browser, and paste the link in. (If the second device runs Linux, press **Linux** instead, which copies the install command.)
2. On the second device, double-click **Set up this PC**. If Windows asks to allow it on your home network, say yes!
3. The second device shows a **pairing code**. Back on your main device, look under **Found on your network**, type that code in, and press **Pair**.

**Use it in SkyrimNet:** Pick this service in **Quick Switch**.

**Manual setup without Quick Switch:**
Type `NICKNAME/MODEL` as the model name, like `laptop/gemma-4-12b`.

**Good to know:**
- **A new Courier may ask to update right away.** Press **Update Courier**.
- **llama.cpp has its own updates,** separate from the Courier's. Press **Update llama.cpp** when you see it.
- **Plug laptops in.** A laptop running on battery power is drastically slower. Always plug it into the wall!
- **Closing a laptop's lid usually puts it to sleep,** which kills the AI. In Windows' power settings on the laptop, set "When I close the lid" to "Do nothing".
- **Only your home network can connect,** and only with the pairing code. See [**Network and ports**](#help/network) for the details.
- **No Courier?** You can still link an external Ollama, LM Studio, or llama.cpp setup by typing in its network address. MultiProxy lists its models, but you can't manage the device remotely.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Courier installer (Windows) | 1. Double-click the Courier installer. 2. Page 1: press Next (choose where models go only if your main drive is small). 3. Page 2: leave all three ticks on and press Install. 4. When Windows asks to let the Courier through the firewall, press Yes. 5. Read the pairing code in the window that opens. 6. On your main device: MultiProxy > Other devices > find this device > type the code > Pair. |
| Add a PC | The quick way. Gives you one web address. Open it on your spare PC and download the Courier from that page. The Courier pairs itself, and your main PC asks: **<NAME> wants to join.** Press **Add** to accept, or **No**. The address works once, lasts 15 minutes, and only works on your home network. |
| Update Courier | Updates the Courier later. |
| Watch the device | See the other device's graphics card, memory, temperature and hard drive space in real time. |
| Load, unload, download | Manage models on the other device. You can even start Ollama or LM Studio remotely if they are closed. |
| Delete models | Frees up space. You can delete Ollama and MultiProxy models here; LM Studio makes you delete its models from inside the LM Studio app. |
| Keep awake / new pairing code | Keep the other device awake, or generate a new pairing code. |
| Model engine (llama.cpp) row > Show | Opens screens just like the Local device tab, but for that spare PC. Update the engine, pick and download models (the fit dots look at *that* device's graphics card), start, stop and remove models. **Copy** a model from your main PC, or press **Add it here…** to load a model file already on that spare PC. |
| Status dot: green | The model is loaded. |
| Status dot: yellow | The model did not fit entirely on the other device's graphics card and is using slower system memory. |
| Status dot: grey | Not loaded or running (nothing is wrong). |
| Status dot: red | Used only for real problems. |
| Not installed / Hide | A program you uninstalled (Ollama or LM Studio) reads **Not installed** with a **Hide** button. **Show hidden programs** (next to **Log**) brings it back, and it comes back by itself once it is installed again. A Courier older than 1.11 cannot say; update the Courier. |
| Allowed addresses | Must be on your home network (192.168.x.x, 10.x.x.x or 172.16 to 172.31.x.x) or on a Tailscale link (100.64.x.x to 100.127.x.x). A device added by hand can use its address and port, like 192.168.1.50 or 192.168.1.60:8080 (the Courier listens on port 8110). |
| Ports on your main device | If an AI program runs on your main device, give it a port other than the one MultiProxy uses itself. |
| Add a model running elsewhere (Advanced) | Works with LM Studio, Ollama and llama.cpp (llama-server), and with LiteLLM, NVIDIA NIM and vLLM. It only lists their models here. To let a llama.cpp server see pictures, start it with its vision file (the `--mmproj` option). |
| What the Courier uses | It finds LM Studio, Ollama or llama.cpp by itself, or uses MultiProxy's own model engine if there is none. If LM Studio's command-line tool is missing, open LM Studio once on that device and turn on its command-line tool in LM Studio's settings. |
| A program won't stop | Close it on that device. If nothing helps, restart that device. |
| Backup check | The backup covers every device on this tab and checks again every 30 seconds. |
| Setting up without questions (Windows) | `"Set up this PC.bat" -Yes` keeps the suggested folder and answers yes to everything; `"Set up this PC.bat" -InstallDir "D:\Courier"` installs there without asking; `-NoAutoStart`, `-NoFirewall` and `-NoStart` are there too. Useful for scripts or several devices. |
| Setting up without questions (Linux) | `bash install-courier.sh --yes` keeps the suggested folder, `--dir /opt/courier` installs there without asking, `--no-service` skips starting with the computer. |
| Keep running after logout (Linux) | Run `sudo loginctl enable-linger YOURNAME` once (the installer tries this for you). |
| Pairing code window | Shows the address if you need to add the device by hand. Windows asks the first time the Courier starts: allow it on private networks. |

## GUIDES

### Set me up

**Summary:** The fastest way to get local models running on a new install. **Set me up** checks your graphics card and your game, shows what fits, and installs the items you tick. You'll find it in **Overview**, in the **Get started** list, and on the **Local device** tab.
**You need:** A graphics card for local models. No card to spare? It points you to another PC or a cloud model.

**Set it up** (in the **Overview** tab):
1. Press **Set me up**. It asks: **Do you play Skyrim on this PC?** Press **Yes** (it suggests smaller models to leave memory for the game) or **No, another PC**.
2. If you pressed Yes, start Skyrim and press **Measure**. MultiProxy checks how much graphics memory the game uses. If it cannot see the game, press **Continue with an estimate**.
3. Read the table showing **Model**, **Size**, **Fits this PC**, and **Status**. Tick what you want. The voice model (Higgs) is optional and requires a card with tensor cores.
4. Press **Install**. Each download shows the time remaining and can be paused.

**Good to know:**
- **Not enough room next to Skyrim?** An amber line warns you and offers next steps. If you have a paired PC, press **Open Other devices** to set models up there. If you don't, press **Add a PC**, or **Open Providers** to use a cloud model instead.
- **Don't want models on this PC?** Toggle **Don't run models on this PC** (in **Settings**) to turn off local model suggestions for this computer. Models you already installed stay on your disk. If any are running, MultiProxy asks before stopping them.
- **Have a cloud key saved?** The setup might ask: **You have a key. Run quick decisions in the cloud only?** (the **Use cloud AI only** button). It does the same thing as the **Cloud only** tick box in the **Decisions** tab.

### The memory guard

**Summary:** Skyrim uses more graphics memory when you enter busy areas. If your card fills up while MultiProxy's local chat model is loaded, the game can crash. The memory guard watches for this while you play and stops the chat model first to free up memory.
**You need:** An NVIDIA graphics card. It's on by default.

**Good to know:**
- **What you will see:** In the **Local device** tab, the model's row shows "Stopped <model>: Skyrim's graphics memory was nearly full." The same line appears in **Overview** with a **Start** button. Characters keep talking if their job has a backup in the **Routing** tab, like a cloud model. A job with no backup shows "<model> is stopped" until you start the model again.
- **What to do next:** Close Skyrim, then press **Start** on the model (or let it start with MultiProxy). Don't press **Start** while the game is running and memory is tight: the guard just stops it again after 5 seconds.
- **If it keeps stopping,** pick a smaller model or run the model on another PC. Notes on **Set me up** and the **Local device** tab explain which models leave room for the game. Start Skyrim before you click **Set me up**, so MultiProxy can measure how much memory the game actually uses.
- **Too many models:** if loading local models would lock up your PC, MultiProxy stops them all, with or without Skyrim, and says so in a pop-up. Start them again one at a time.
- **It isn't perfect.** It catches memory that fills up gradually. A sudden spike that fills the card in under 2 seconds can still get past the guard and crash the game.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Protect Skyrim's graphics memory | In the **Settings** page, under **Starting and stopping**. On by default. When switched off, MultiProxy doesn't stop a model for Skyrim. Too many models still get stopped. |
| What it stops | Local chat models on the graphics card running low on memory. If you have two cards, it only affects models on the full card. |
| What it never touches | The quick-decisions model, the voice, Ollama, LM Studio, and models on another PC. |
| When it watches | Only while Skyrim is running. It reads nothing when the game is closed. |
| How often it checks | Free graphics memory every 2 seconds. |
| When it acts | If free memory stays below 5% (or below 1.5 GB if that is larger) for 5 seconds in a row. Short dips while loading new areas do not count. In practice, it steps in 5 to 7 seconds after memory first runs low. |
| Log line | When the guard acts, MultiProxy logs a line in `graphics-guard-events.jsonl` (found next to `config.json`). It records the time, the model, your free memory, and your card's total memory. |
| Windows spill-over | If graphics memory fills up, Windows sometimes moves data to your regular system memory. That makes Skyrim slow down instead of crashing. The guard still stops the model to be safe. |
| Card support | It only reads NVIDIA cards. It does nothing on an AMD or Intel card. |

### Quick decisions

**Summary:** A small AI that answers the little questions SkyrimNet asks constantly while you play: what mood is this NPC in, who speaks next, or are they talking to you? It does the same job as TypeSafe's Jev without needing a key. It runs on your own hardware for free, keeps everything private, and never writes dialogue.
**You need:** About 2.8 GB of disk space and roughly 4 GB of graphics memory to spare. No card to spare? It can run on ordinary system memory instead, on your main processor. Check the Speeds tab or Quick Test to see your own times.

**Set it up** (in the **Decisions** tab):
1. Find the device you want in **Where decisions run**: this device, or any device running the MultiProxy Courier.
2. Press **Set it up** on its row and wait for the download. This only happens once: your other devices just copy the files from this one.
3. When the dot turns green, it's ready to go! Decisions switch to that device by themselves once it is ready.

**Use it in SkyrimNet:** Once MultiProxy is chosen for the Decisions task, it uses this.

**Manual setup without Quick Switch:**
Open **How to connect SkyrimNet** at the top of **Where decisions run** on the Decisions tab. It has the steps, with the address and the names to copy (the model name is `multiproxy/decisions`).

**Good to know:**
- **Run on is Automatic by default.** It uses your graphics card only when there is room to spare, and switches to ordinary memory so it never crowds your game. You can also pin it to your Graphics card or System memory.
- **Who answers decisions:** A numbered list at the bottom of the tab. **Drag a row by its handle** to change the order. The first one ready answers.
- **Cloud only:** Tick this if your PC lacks the graphics memory. No PC starts a local decision model, and all decisions go to your cloud key.
- **Moving it later is easy.** Press **Set it up** on another device's row (or **Use it**). SkyrimNet's address stays the same, and nothing is uninstalled.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Run on | Automatic uses your graphics card only when there is room to spare, switching to ordinary memory so it never crowds your game. You can also pin it directly to your Graphics card or System memory. |
| Settings MultiProxy keeps fixed | The decision models have a few settings that must stay exactly as MultiProxy sets them (the small one crashes the engine if its batch size is smaller than the scene it reads). The settings in the Local device tab do not change them: no batch, memory-per-conversation or requests-at-the-same-time boxes. Only the model and the device it runs on are on the Decisions tab. |
| Who answers decisions | A numbered list at the bottom of the tab showing the local model, TypeSafe, Perplexity, Google, Nano-GPT, and any other provider that answers decisions. **Drag a row by its handle** to change the order. The same Gemini key also lets Google answer quick decisions and tell MultiProxy how sure it is, so the "less than 60% sure" rule works for it. The first one ready answers. A service missing a key stays in the list as **No key**, with an **Add a key** link so you know why it was skipped. |
| Fallback limits | A tick box under the list: **Try the next model down if the current one takes longer than 6 seconds or is less than 60 % sure.** You can change both numbers. Only local decision models can report how sure they are; cloud models only use the timer. If a model is down or refuses to answer, it always hands over, regardless of this box. |
| Cloud only | Tick this if your PC lacks the graphics memory. It ensures no PC starts a local decision model, routing all decisions to your cloud key. You must save a key first (it says **Add a key first.** if you have none). Untick it to return to normal. |
| Name warnings | If SkyrimNet's **Decisions** setting uses a different model name than the one MultiProxy expects, an amber line warns you, and its **Show the steps** link opens **How to connect SkyrimNet**. Only appears when decisions are set up on this PC. |
| Still running, not in use | If a decision model is still running on a PC after you route decisions elsewhere, its row says this and gives you a **Shut down** button. Moving decisions or the voice to a new PC automatically stops the copy on the old PC. |
| Model choice | Picked in the running device's own block. **Kev-4B** is the recommended one: accurate and quick. **Lev** is a little lighter than Kev-4B, and **d3-nano** a little lighter than Lev. **d1-3B** is much lighter than Kev-4B. **Laya (small)** is for devices with little graphics memory: it gets more questions wrong, most of all with long scenes, and it is English only. |
| Set it up / Use it (on another device's row) | Press **Set it up** on that device's row, or **Use it**. SkyrimNet's address stays the same, and nothing is uninstalled. |
| Waiting limit (in the ⋯ menu) | The local model gets a set time to answer each decision. The usual is 0.8 seconds on a graphics card, or 6 seconds on system memory. A slower device might need more time. If it runs out, MultiProxy skips the local model and your next available provider answers instead. **Use the usual** puts it back. |
| API Key box in SkyrimNet | Needs a word, but MultiProxy never checks it as a password. The address you paste is always this device; MultiProxy passes each question on to whichever device runs the model, so moving it never touches your SkyrimNet settings. |
| Very large questions | A few very large questions (more than 255 options) can't be answered by the local model, so MultiProxy quietly passes those on to your next provider. |
| Uninstall (in the ⋯ menu) | Removes the model but keeps the downloaded files, so installing it again later is quick. Your other providers are not affected. |
| Built on | Open decision models: **Kev-4B**, **Lev** and **d3-nano** (built on Qwen), **Laya** (built on ModernBERT) and **d1-3B** (by Liquid AI). |

### Share a setup and Check everything

**Summary:** Two handy tools. **Share a setup** saves your routes, backups and fine-tune choices to a small file you can load again later. **Check everything** runs a short list of checks and only shows you what is wrong.
**You need:** Nothing extra.

**Set it up:**
1. To share: press **Save my setup**. It writes a small `.mpsetup` file (named like `multiproxy_2026-10-26.mpsetup`).
2. To use one: press **Load a setup** and pick the file. MultiProxy shows you what will change before it does anything.
3. To check: press **Check everything** (a button in **Overview**).

**Good to know:**
- **A saved setup is safe to share.** It contains no keys, tokens, web addresses, or file paths.
- **Loading is careful.** MultiProxy shows you what will change, skips any lines your PC cannot use, and automatically backs up your settings first, so you can undo the last load.
- **Check everything stays quiet when all is well.** It only shows what is wrong, along with instructions to fix it, and it never changes Windows settings for you.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Save my setup | Writes your routes, backups, and fine-tune choices to a `.mpsetup` file, named like `multiproxy_2026-10-26.mpsetup`. |
| Load a setup | Reads a `.mpsetup` file back. Before loading, MultiProxy shows what will change and skips any lines your PC cannot use. It backs up your settings first, so you can undo the last load. |
| What the file leaves out | No keys, tokens, web addresses, or file paths. A route pointing to another PC is saved only by its job name and marked "needs setting up here". |
| Check everything | A button in **Overview**. Runs a short list of checks and only shows what is wrong, with instructions to fix it. It might warn you if another program is using MultiProxy's port, or if a paired PC cannot be reached. It stays quiet when everything is fine, and it never changes Windows settings for you. |

### Models

**Summary:** A list of every model downloaded on your PCs. It shows file size, where each model is used, and whether it is running. You can start, stop, remove, or delete models here.
**You need:** Nothing. The tab is always available. A list appears for each PC you have paired on **Other devices**.

**Set it up** (in the **Models** tab):
1. Open the **Models** tab. Select a PC at the top if you have more than one.
2. Find your model. **Used by** shows which jobs rely on it, such as Dialogue or Memory. "Not used" means no jobs need it.
3. Use the buttons on its row.

**Good to know:**
- **Remove keeps your files if you want.** A pop-up asks whether to keep or delete the model's files. Keeping them lets you add the model back, or copy it to another PC, without downloading it again.
- **Models in use say so.** If jobs use a model, the pop-up shows **In use**. Hover over it to see which jobs.
- **Your own model files are safe.** If you added a model file yourself, removing it only takes it off the list. Your file stays where it is.
- **Another PC's list is read-only** unless that PC can load and unload models.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Start / Shut down | Load or unload the model. |
| Remove | Takes the model out of MultiProxy. A pop-up asks whether to keep or delete its files. Keeping the files lets you add the model back or copy it to another PC without downloading it again. |
| Add | Puts a kept model marked **On this PC** back into MultiProxy immediately. The program checks the files first. |
| Delete | Deletes the files of a model marked **On this PC** from your computer. |
| Used by | Shows which jobs rely on the model, such as Dialogue or Memory. "Not used" means no jobs need it. |
| In use | Shown in the pop-up if jobs use the model. Hover over it to see which jobs. |
| Models you added yourself | Removing one only takes it off the list. Your file stays where it is. |
| Quick decisions and voice models | They appear here too, alongside the model engines they need. Removing one works like any other model: you choose whether to keep its files. A kept model says **On this PC**, and pressing **Add** restores it without downloading. |
| Leftover download (file name) | A leftover file with no owner. It says **Kept on this PC**, with a **Delete** button. |
| Model engine (llama.cpp) rows | Unused rows show **Kept on this PC** and can be deleted. |
| Another PC's list | Read-only unless that PC can load and unload models. |
| Models folder and drive space | Below the list, you can open your models folder and check your used and free drive space. |

---

## VOICE

### Which voice?

**Summary:** MultiProxy can run these voices on your own hardware: **Higgs**, **Qwen3-TTS**, **VoxCPM2**, **MOSS-TTS Nano**, **Chatterbox**, **Breeze** and **Fish Audio**. Not sure which one to pick? The **Which voice?** pop-up lets you hear them side by side.
**You need:** Nothing extra: the sample clips are built right into MultiProxy.

**Set it up** (in the **Voice** tab):
1. Press **Which voice?** at the top right of the tab.
2. Read the table: it shows what each voice needs and how it sounds. Press **Man** or **Woman** to hear a sample.
3. When you find your favorite, press **Use this voice**. MultiProxy sets it up for you, just like picking it from the main card.

**Good to know:**
- The sample clips are built into MultiProxy, so you don't download anything to hear them. They play through your own PC and speakers.
- If a clip stays silent, your web browser might not support playing `.ogg` audio files. Trying a different browser usually fixes this.
- You might notice a **?** next to Chatterbox. It explains that the voice is no longer being updated by its creators.

### Breeze voice

**Summary:** A very natural-sounding English voice. Like the others, it runs on your own PC (or a spare one), builds character voices from short audio clips, and gives SkyrimNet a single address to connect to. It is free for personal, non-commercial use only, so MultiProxy asks you to accept its license one time.
**You need:** A graphics card with 12 GB of memory or more (the maker of Breeze recommends this).

**Set it up** (in the **Voice** tab):
1. Choose Breeze and accept its license when asked (one time only).
2. Pick how it should sound. You can always change your mind later (see the table below).
3. MultiProxy downloads any files it needs and shows a progress bar and a **Cancel** button. If your graphics card doesn't have enough free memory for your choice, you see a warning before anything starts.
4. When the download finishes, the voice switches over by itself.

**Use it in SkyrimNet:** The card on the **Voice** tab shows these exact steps for you. In SkyrimNet, set **TTS Engine** to **OpenAI-Compatible**, open the **OpenAI-Compatible** tab, set **Service** to **Self-hosted**, paste your address into **Endpoint**, type `breeze` into **Model**, and leave **API Key** empty. Then press **Save Changes** and **Test Voice**.

**Good to know:**
- Breeze only speaks English.
- MultiProxy gets each character's voice ready before a scene starts, so they can speak their first line sooner.
- **Streaming voice:** SkyrimNet's **Inworld** engine has its own **Temperature** and **Speaking Rate** sliders. Breeze doesn't use them: how it should sound on the **Voice** tab sets the sound instead.
- **Who is talking:** a voice's **Speeds** page names each speaker. The MultiProxy Skyrim mod (5.0.0 or newer) passes the names on from SkyrimNet. Without it, names only show when SkyrimNet's **Log Level** is **debug** (SkyrimNet: Settings → Developer → Analytics).
- If you run the voice on a spare PC, update that PC's Courier helper app first by clicking **Update Courier**. An older Courier just shows a short message instead of starting your download.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Quickest | A smaller, lighter version. It is easier on your graphics memory. |
| Standard | A great balance of speed and audio quality. This uses the file you already have installed. |
| More natural | Steps up to the full-quality model for a more natural sound. It just takes a little longer to warm up the very first time it speaks. |
| Most natural | The full-quality model running at higher detail. It's a bit slower on long lines and needs a lot more graphics memory. |
| Speed word, memory, download | Every choice shows a speed word, how much graphics memory it uses, and how much extra data it downloads. The speed words just compare the four choices; after a choice has spoken a couple of lines, MultiProxy shows your own time on this PC. |

### Higgs voice

**Summary:** A voice engine that speaks your NPCs' lines out loud, running on your own hardware. It copies each voice from a short sample clip, so Lydia still sounds exactly like Lydia. MultiProxy handles downloading and running it, then hands SkyrimNet a single address to use. It is free, and nothing ever leaves your devices.
**You need:** An NVIDIA graphics card (RTX 20 series or newer) with about 5.5 GB of graphics memory to spare, about 6 GB of ordinary memory, and about 6.2 GB of disk space. That is a lot for a card that is already running Skyrim, so you can easily put it on another device instead.

**Set it up** (in the **Voice** tab, in three steps: **Setup**, **Download**, **Install**):
1. **Setup:** Open a device, choose a voice, tick the license box, and click **Next: Download**. You'll see options for this device or a remote device, and the free Boson AI license box to tick. (You are asked once: it covers every device you install Higgs on.)
2. **Download:** Wait for the big voice file to save to your main device (you can leave this page). A progress bar tracks the local download and moves to the next step by itself.
3. **Install:** Everything sets itself up and gives you an address to copy when ready. You'll see a message saying the device is set up to run Higgs, plus the address and a copy icon.
4. **SkyrimNet:** When the voice is ready, its card shows the steps for SkyrimNet, written for the voice you chose. They end with **Save Changes** and **Test Voice**.

**Use it in SkyrimNet:** The card shows numbered steps for the voice you chose, in SkyrimNet's own words. In SkyrimNet, open **Voice** > **Text-to-Speech**, then:
1. For the **Higgs voice**: set **TTS Engine** to **Higgs**, open the **Higgs** tab, paste the address into **Endpoint**, check that **tts.model** says `higgs`, and turn **Enable Audio Tags** on.
2. For the **Qwen3-TTS voice** or **Chatterbox voice**: set **TTS Engine** to **OpenAI-Compatible**, open the **OpenAI-Compatible** tab, set **Service** to **Self-hosted**, paste the address into **Endpoint**, type `qwen3tts` (or `chatterbox`) into **Model**, and leave **API Key** empty.
3. Press **Save Changes** (the **Test Voice** button stays grey until you do), then press **Test Voice**.

The address always points at this main device, even when the voice is running on another one, so you can move it later without ever touching SkyrimNet.

**Good to know:**
- The license allows personal, non-commercial use, and it does not allow copying a real person's voice without their consent.
- Pressing **Shut down** frees your graphics memory at once. Turning on **Start when MultiProxy starts** in the ⋯ menu brings Higgs up whenever MultiProxy starts.
- If Higgs stops right after starting, your antivirus or Windows' Smart App Control may have blocked it. Add its folder to the allowed list and try again.
- If a device's Courier is out of date, download the newest MultiProxy Courier installer on that device and run it (**Set up this PC**), then come back.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Your own voice clips | SkyrimNet sends Higgs a low-quality sample for each voice. (The first sample sent is kept and reused so the character's voice stays exactly the same.) For a much better result, give any voice a clear clip of your own: press **Add a clip…** in the **Voice** tab, or name a WAV file after the voice (like `femalenord.wav`) and drop it into the clips folder. A clear, clean recording of 8 to 15 seconds works best. |
| Clip format | Only WAV files work as clips for now. |
| Removing or replacing a clip | Removing your custom clip goes back to using SkyrimNet's original sample. A replaced or removed clip is always kept, never deleted. |
| Make primary (on a device's row) | That device speaks your NPC lines from now on, and your voice clips go with it. SkyrimNet's address stays the same. |
| SkyrimNet's address | Always this device. MultiProxy passes each line to wherever Higgs is running, so you can move it later without touching your SkyrimNet settings. |
| What it uses | About 5.5 GB of graphics memory (6.1 GB on the Vulkan build), 6 GB of ordinary memory and 6.2 GB of disk space. While it runs, the card's memory use shows in the **Voice** tab's technical details. |
| If Higgs stops unexpectedly | Open **Log** in the **Voice** tab: the technical details show the exit code. A replaced clip is kept, and removing your clip goes back to SkyrimNet's. |

### Speech to text

**Summary:** Lets you talk to your NPCs with SkyrimNet's push-to-talk key. MultiProxy sends a short recording of your voice to xAI, which turns it into text, and hands the text back to SkyrimNet. Your graphics card stays free for Skyrim and the voices.
**You need:** An xAI key with some credit on the account, saved on the **Providers** tab (see **xAI (API key)**), and SkyrimNet's speech settings.

**Your voice leaves your PC.** That is why this is off until you turn it on. xAI's terms apply.

**Set it up** (in the **Voice** tab, in the **Speech to text** card):
1. If you haven't yet, add your xAI key in the **Providers** tab and press Save.
2. In the **Voice** tab, turn on **Turn my voice into text with xAI**, and press **Turn on** when it asks.
3. Press the copy icon next to the address on the card.

**Use it in SkyrimNet:** Open the speech settings, set the speech engine to **External Whisper**, paste the address into the address box (it ends in `/v1/audio/transcriptions`: keep that ending), then press your push-to-talk key and speak.

**Good to know:**
- It is off until you turn it on, and it needs your xAI key. Without a key the switch stays grey.
- You pay xAI for what you use. xAI's own figure is about ten cents for an hour of speech, so a few spoken seconds cost a tiny fraction of a cent. Check xAI's site for the current price.
- SkyrimNet has to be pointed at the address exactly as shown. Without the ending (`/v1/audio/transcriptions`) it can't find MultiProxy.
- To stop sending your voice to xAI, turn the switch off. SkyrimNet then gets the "Speech to text is off" answer.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Last request | The card shows when the last request happened and how long it took. If it says "No requests yet", SkyrimNet has not sent anything: check the address. |
| Limits | A recording can be up to 60 seconds, and up to 30 are accepted a minute, so a stuck program cannot run up your bill. |
| "xAI didn't accept the key" | Check the key in the **Providers** tab. |
| "xAI didn't answer in time" | Just try again. |
| "Speech to text is off" | Turn the switch on in MultiProxy. |

---

## TOOLS

### Quick Test

**Summary:** Want to try an AI before you trust it with your Skyrim playthrough? Pick any ready provider and model, choose one of our ready-made Skyrim test scenes (like chatting with Lydia, Belethor, or Paarthurnax), or write your own prompt, and press **Send**. A chat window pops open so you can have a full conversation to test its speed and personality.
**You need:** A ready provider and model.

**Set it up** (in the **Quick Test** tab):
1. Pick a ready provider and model.
2. Choose a test scene, or write your own prompt.
3. Press **Send**. The chat window opens.

**If the chat window shows an error:**
- "Not installed" or "not signed in" for Claude, Codex or Google Antigravity: open that provider's page in Help and follow its install steps.
- "No ... key found": add the key on the provider's card in the Providers tab.
- "Couldn't reach ...": the program or device is not running, or its address is wrong. Start it and try again.
- Anything else: the message comes straight from the provider. Look the exact words up on the provider's own site, or ask on the issue page (see **Trouble?**).

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| Background box | Holds the character's instructions (the sample scenario fills it in). |
| Additional context | Optional. It is added to the Background instructions before sending, so you can test with memories or recent events, the same shape a real SkyrimNet request carries. |

### Routing

**Summary:** MultiProxy's way of directing traffic. SkyrimNet sends many AI requests at the same time, asking for different kinds of work like Dialogue, Combat, or Memory. Routing lets you choose which model answers each job, so you can mix your cloud subscriptions with free local models.
**You need:** SkyrimNet, MultiProxy, and a few models ready on your providers (like a cloud service, this device, or another device using the MultiProxy Courier).

**Set it up** (in the **Routing** tab):
1. Open the **Routing** tab. You will see the models you have set up, grouped by where they run: This device, each other device, Cloud, or **Set in SkyrimNet**. A box called **Needs attention** appears only when something is broken, and **Jobs with no model yet** lists jobs SkyrimNet asked for by name that have no model of their own.
2. Find the job you want to route. Jobs look like little chips.
3. Drag the chip onto the model you want to answer it.
4. To add a backup, click the chip and press **+ Add a model**. The chips are numbered: **1** answers first, and **2** steps in if the first one fails or is busy.
5. A chip that says **7 background jobs** (or any number) is a group of jobs that SkyrimNet add-ons bring, like companion impulses or relationship tracking. MultiProxy can't tell them apart, so they move together. Hover the chip to see each job and which add-on it comes from. Each one is set on SkyrimNet's own **Models** page.

**Use it in SkyrimNet:** Nothing to do: MultiProxy recognises each job from the request (nearly always right; if it has to guess, it marks the job with "Looks like"). To stop it guessing, or to tell apart jobs that look the same, use exact names:
1. Open SkyrimNet and go to **AI > Models**.
2. Choose MultiProxy as the provider.
3. Type the exact name (like `job/dialogue`) into the model box.
4. If this job does not share a route with anything else, it won't get an answer yet. Open MultiProxy's Routing tab and drag the job onto a model to connect it.

**Good to know:**
- **Click a job** chip to open it. You will see its backups in order and can change them: **Make first choice**, **Move up**, **Move down**, **Remove**, or **+ Add a model**.
- **When one doesn't answer:** A failure, a "busy" signal, or an empty reply passes the line to the next model at once. A reply that has already started is never switched.
- A model that fails 3 times in a row within a minute rests for 2 minutes (you can change both numbers). A slow local model is never rested for being slow, and the last model in a list is always tried.
- Click **Go back to SkyrimNet's model name** to undo a job's route. The job then goes wherever its model name in SkyrimNet points.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| How MultiProxy picks among backups | **In this order** is the default. **Take turns** swaps between them. **Fastest right now** spreads the load based on recent speed. **Free ones first** tries local models and other devices, then subscriptions, then pay-as-you-go. **Cheapest first** uses the cost the provider reports, putting unknown costs last. |
| Passing a job on because a model is slow | Off by default. Big cloud models can take longer, and SkyrimNet already tries again if it waits too long. The Speeds tab shows yours. You can turn this on for each job if you need it. |
| Fine-tune this job | You can override settings like temperature, longest reply, or thinking for this job only. Each setting shows the value SkyrimNet last sent for that job, and one click puts it back to following SkyrimNet. |
| Priority when busy | Because SkyrimNet sends many requests at once, talking always goes first when a model is busy, so voices keep coming. Background jobs (memories, diaries, decisions) wait their turn, never more than 30 seconds. Press **Change the order** to see the chips and drag to reorder the talking jobs and the background jobs among themselves. A job currently being written is never cut off. |
| A character's own model | Gave one character their own model in SkyrimNet (**Characters** → a character → **Overrides** → **Dialogue Model**, provider **MultiProxy**)? MultiProxy asks that model first for them. If it fails, the job's usual route answers. |
| Needs attention | Only shows real problems: a model its provider retired (with a button to switch to the new one), a missing key or sign-in, or a provider that is down. **Set in SkyrimNet** models appear grey: SkyrimNet sends these to a provider MultiProxy does not carry, so MultiProxy cannot test or count them. **Decisions** do not appear here; they follow the separate list in the **Decisions** tab. |
| Live | This panel stays closed until you open it. It shows each request as it happens: the job, which model answered, where it is, any hand-over, wait times, the first word, total time, tokens, and cost. For models that share it, you can even read their reasoning as it is written. Nothing here is saved. |
| Jobs from add-ons | SkyrimNet marks them with a puzzle piece on its Models page, and they show up here by their raw names, like `intel_story_dm`. |
| `narrative_engine_composer` and `narrative_engine_director` | The automatic option cannot tell them apart, so they move together on the screen unless you use exact names in SkyrimNet. |
| Which graphics card | If you have a device with two real graphics cards, look in Settings. You can tell each local model, the decision model, and Higgs voice to stay on a chosen card. MultiProxy remembers which card each one uses, so a restart or a driver update does not move it. Automatic is the default. |
| Time breakdown | In the Speeds tab, check **Time breakdown** to see the breakdown for each job and model: waiting in line, reading the prompt, writing, speed, tokens and cost. |

### Custom routes

**Summary:** Give a group of characters their own AI and backups under one name, like `companion`. SkyrimNet picks which characters use it; MultiProxy picks which AI answers. Everyone else keeps using your **Dialogue** route.
**You need:** SkyrimNet connected to MultiProxy, and at least one model you can pick in **Routing**.

**Why use it:**
- **Favorites:** Give companions your best subscription model, with a cheaper or local backup when its quota runs low.
- **Personality:** Send Daedric princes or key NPCs to a more creative model.
- **One place:** Change a whole group's models in MultiProxy instead of editing every character in SkyrimNet.

**Set it up** (in the **Routing** tab):
1. Open the task picker at the top and choose **+ New custom route…** at the bottom.
2. Type a name, like `companion`.
3. Optionally pick **Start with** to copy another task's models, like **Dialogue**.
4. Press **Create**, then press **Copy** next to `job/companion`.
5. In its flow map, set the **Primary** and use **+ Add model** for backups.

**Use it in SkyrimNet:**
1. Open SkyrimNet, go to **Characters**, and pick a character.
2. Open **Overrides** → **Dialogue Model**.
3. Set **Provider** to **MultiProxy**, paste `job/companion` into **Model**, and save.
4. Repeat for each character in the group.

**Good to know:**
- **Who uses it:** The route's card shows it (e.g., **Used by Serana, Lydia**). A green dot means a character uses it. A character you just set in SkyrimNet shows up after a short while, or as soon as you load a save.
- **Typos:** A name SkyrimNet asks for that you haven't made shows up under **Custom** with an amber dot and **no models yet**, and answers like **Dialogue**. If you see one you didn't mean to make, check the spelling in SkyrimNet.
- **Names:** Lowercase letters, numbers and dashes. Typing `job/` in front is fine; MultiProxy drops it.
- **Start with** copies the models once. Changing **Dialogue** later doesn't change your route.
- **Rename** keeps the models, but SkyrimNet still uses the old name: update those characters' **Model** too. MultiProxy warns you who they are.
- **Delete** asks first. Characters still using the name go back to **Dialogue**.
- **Priority:** Talking still goes ahead of background jobs.
- **Presets** save your custom routes.
- **Real model names** in an override still work: that model is tried first, with **Dialogue** as backup.
- **Scope:** Works anywhere SkyrimNet lets you type a model. Today its per-character override is for **Dialogue** only.

### Speeds

**Summary:** This tab shows how fast and reliable each AI has been while you were actually playing. You can see how long it takes an NPC to start talking, how long the whole reply takes, and what went wrong if an AI failed to answer. Everything here is measured on your own PC.
**You need:** Some play time, so MultiProxy has requests to measure.

**Use it:** You can filter the data by model, by job (dialogue, vision, memory, etc.), by time, or by where the AI ran (your device, a spare device, or the cloud).

**Good to know:**
- Each job's card shows a short plain line for how fast it needs to be.
- The **Time breakdown** view shows, for each job and model, a typical line split into waiting in line, reading the prompt and writing, plus the writing speed, tokens and cost where the model reports them. [Routing](#help/routing) explains the jobs.
- When a model card says some replies failed, the card lists why (too busy, took too long, server errors, login problems, broken replies). MultiProxy also repairs or retries broken replies on its own (Settings, under **Fixing provider replies**).
- If you want to compare with other players, SkyrimNet has its own community stats page at fateless.ai/stats. SkyrimNet can also share anonymous speed stats with that page; that is your choice, and it lives in SkyrimNet's settings under **Settings > General > Privacy**.

### Benchmarks

**Summary:** A way to see how fast your models really run on your PC and how much graphics memory (VRAM) they use, before you trust them with a Skyrim session. It sends fixed test requests to the models you pick and measures what comes back. It doesn't judge how well a model writes.
**You need:** The local engine installed (see **Local device**) and at least one downloaded model.

**Set it up** (in the **Benchmarks** tab):
1. Open the **Benchmarks** tab and tick the models to test.
2. Leave the settings as they are, or tweak them under **Set up the test**.
3. Close Skyrim if you picked **Game closed**, then press **Start benchmark**. Expect a wait: loading, the five-minute steady run and cooling down all add time, especially on slower PCs.
4. Check the **Results** table, or open a past run any time from **Past runs**.

**Good to know:**
- Speed and VRAM depend a lot on the exact file you downloaded (a Q4 file is smaller and faster than a Q8 of the same model). The result records which file you tested.
- A failed request is thrown out, never filled in. If too many fail, the whole test is marked failed.
- If your card reports that it has hit its own temperature limit, the test stops and the result says so.
- If the card can't report a number, it shows **Not reported**. We never fill a gap with a guess.

**Settings and card reference:**
| Setting | What it does |
| :--- | :--- |
| One model at a time | MultiProxy starts its own copy of the llama.cpp engine (the one you installed in **Local device**), tests the model, and stops the engine. |
| Warm-up first | Two practice requests run each time the engine starts. They're saved but left out of the numbers. |
| Several at once, like SkyrimNet | SkyrimNet often asks for several things at the same moment, so each model is tested with 1, 4 and 8 requests running at once (**Concurrency**). When one finishes, the next starts, until 25 have finished at that level (**Requests per level**). |
| The same prompts, shared out evenly | The test uses 18 fixed prompts and carries on through them from one level to the next, so over the whole test each prompt is used 4 or 5 times. If a request is still running when a level ends, it's thrown away and that prompt is used again. Prompt caching is off, so every request reads its whole prompt, just like a first message would. |
| Settings that stay fixed | The model always picks its most likely word (temperature 0), so repeat runs stay steady. Each prompt has its own reply limit, and every request gets room for the longest prompt plus its reply, so the model's memory is never squeezed to look faster. Every result saves the exact settings. |
| A failed request | If a request fails or takes over 5 minutes, it isn't counted and a new one is tried in its place. |
| A five-minute steady run | At the end, it keeps the model busy to see whether it slows down. It's a check, not a promise for a whole Skyrim session. |
| Cool-down between models | MultiProxy waits up to 5 minutes for your graphics card to drop below 55 °C and records the starting temperature. Conditions can still differ a little. |
| A receipt for every run | Each result saves your graphics card, driver, engine build, the exact model file, the settings, and every request's timing and reply. Your results stay on your PC. |
| The test prompts | There are 18 fixed, public prompts: a short, a medium and a long one in each of six groups (Dialogue, Role-play, Structured answer, Follow an instruction, Other languages, Make a decision). Read every prompt, and see exactly how replies are checked, on **Benchmark test set**. |

**What every number means:**

| Number | What it is | How it's measured |
| :--- | :--- | :--- |
| Load time | How long the model takes to get ready. | MultiProxy's own stopwatch, from starting the engine until the model is loaded and ready. |
| Prompt processing (tok/s) | How fast the model reads what it's given. | llama.cpp's own timing report, in tokens per second, for each request. The table shows the middle value (median); the small line shows lowest to highest. |
| Generation (tok/s) | How fast it writes its reply. | llama.cpp's own timing report, in reply tokens per second, for each request. This isn't the combined speed of replies running at once. |
| TTFT at N concurrent | Time to first token: how long until the first piece of the reply arrives, with N requests running at once. | MultiProxy's own stopwatch, from sending the request until the first piece arrives, including any waiting in line. Shows the median and the 95th percentile (95 out of 100 requests were this fast or faster), from 20 requests up. With 25 requests the 95th percentile sits close to the slowest one, so treat it as a rough guide. |
| Peak VRAM used | The most graphics memory the model used. | The highest memory used during the test minus the memory used before loading, checked once a second. It might miss very short spikes. |
| Est. VRAM headroom | An estimate of the memory left next to Skyrim. | The card's total, minus Skyrim's highest use (from your play history, or what you entered), minus any models you chose to keep loaded in the background, minus the model's peak. It can't prove that Skyrim and the model will run well together. |
| Peak GPU temp | The hottest your card got. | The card's own sensor, read once a second. |
| 5-minute sustained run | Whether the speed held up. | Four requests at once for five minutes. The first minute is the baseline; a drop below 80% of it later on counts as a slowdown, and the result says when. |
| Automated checks | How many format checks passed (for example, 61 of 62). | Yes or no tests on every reply, listed on **Benchmark test set**. Passing means the format was right, not that the text was accurate, useful or in character. |

### Benchmark test set

This is the exact test the **Benchmarks** tab sends: 18 invented prompts in six groups, each at three lengths. It's fixed and public, so you can see exactly what models are asked and how their replies are judged.

**Where the prompts come from:**
- **Invented.** Nothing is quoted from a game, a player or anyone's chats. They look like SkyrimNet's requests: instructions, a character sheet, memories, recent events, a scene and several turns, with SkyrimNet's tags. The earlier conversation makes sense (each question gets an answer), and what the traveller asks is answered once, clearly, in the NPC's memories.
- **Three lengths from real use.** Short, medium and long are about 2,400, 4,800 and 16,100 tokens: the 25th percentile, the median and the 90th percentile of 2,209 real requests from one player's PC. That's one player's workload, not everyone's.
- **Token counts differ by model.** The sizes here are estimates from the length of the text. Each result saves the actual counts for your model.

**How each reply is checked:**

| Check | What passes |
| :--- | :--- |
| Tags | Exactly one `<internal_thought>` block, with something inside it, followed by spoken text. In the role-play prompts the cue `[sighs]` must appear exactly once, written exactly like that. |
| JSON | The whole reply must be a JSON object with exactly the keys `mood`, `intent`, and `line`, each holding text. Extra keys or any text outside the object will fail the test. |
| Numbered list | Exactly 3 lines, numbered `1.`, `2.` and `3.` with some text after each number. `1)` doesn't count. |
| Language | The reply must read as the language asked for. This counts the language's most common words: it needs at least 5 words, the asked language must have the biggest share, and at least 8% of the words must be common ones. A very short reply fails. It's a simple word-list check, not a perfect detector. |
| Decision | The whole reply must be exactly `accept`, `refuse`, or `haggle` (capitals and a final full stop are ignored). A second line or an explanation fails the test. This does not judge if the choice was good. |
| Ended on its own | On every prompt: the engine reported that the reply finished by itself (`stop`) instead of hitting its reply limit. A cut-off reply is logged as cut off, not marked as a wrong format. |

No AI judges another AI here, and there's no quality score. A pass just means the format was right.

**The 18 prompts:** Open a group, then a prompt, to read it in full.

{{benchmark-prompts}}

Test set version v1. Every result saves the version, so you can tell which prompts it used.

**Technical details:** The test set also has a fingerprint: a SHA-256 of the whole test set file, except the fingerprint itself. MultiProxy recalculates it every time it loads the test and refuses to run if it doesn't match. Every result saves it.

{{benchmark-fingerprint}}

### Network and ports

**Summary:** For the curious and for anyone setting up a firewall. Most people never need this page: on a single device, nothing has to be opened at all.
**You need:** Nothing. This is a reference page.

**Good to know:**
- You never need to forward a port on your router because everything stays inside your home network.
- ⚠️ Don't open any of these ports to the internet.
- Nothing on your main device listens to your home network, so its firewall needs no changes. Everything on it stays strictly on this one machine.
- **No Courier?** If you link another device's Ollama, LM Studio or llama.cpp directly by address, that program's own port has to be open on that device (11434 for Ollama, 1234 for LM Studio). That program also has to be set to accept connections from your network.

**Settings and card reference:**

**On your main device**

| Port | Type | Who can reach it | What it's for |
| :--- | :--- | :--- | :--- |
| 8000 | TCP (HTTP) | This device only | The address SkyrimNet talks to, and this dashboard. |
| 9999 | TCP (HTTP) | This device only | Used internally by the Claude subscription. |
| 18080 to 18180 | TCP (HTTP) | This device only | Local device: each loaded model gets one port from this range. |
| 1234 | TCP (HTTP) | This device only | LM Studio's own server, if you use it. |
| 11434 | TCP (HTTP) | This device only | Ollama's own server, if you use it. |
| 18900 to 18949 | TCP (HTTP) | This device only | The local decision model: it takes one port from this range when it runs on this device. |
| 18950 to 18999 | TCP (HTTP) | This device only | Higgs voice: the engine takes one port from this range when it runs on this device. |

**On another device running the Courier**

| Port | Type | Who can reach it | What it's for |
| :--- | :--- | :--- | :--- |
| 8110 | TCP (HTTP and WebSocket) | Your home network | Everything your main device asks the Courier to do, plus the live status connection. Secured by your pairing code. |
| 8099 | UDP | Your home network | Lets your main device find the Courier automatically. |
| 18080 to 18180 | TCP (HTTP) | That device only | The Courier's own local models (the same range as on your main device). |
| 18900 to 18949 | TCP (HTTP) | That device only | The local decision model, if you run it there (the same range as on your main device). |
| 18950 to 18999 | TCP (HTTP) | That device only | Higgs voice, if you run it there (the same range as on your main device). |

- The Courier's setup offers to add the first two firewall rules for you for **private networks only**. If you declined, you must open TCP 8110 by hand. If you also leave UDP 8099 blocked, automatic discovery fails, but you can bypass it by typing the other device's address in the **Other devices** tab.
- Higgs voice opens nothing new on the other device: your main device reaches it through the Courier's one door (8110), and the engine itself stays private to that device. SkyrimNet always talks to the same address on your main device (8000), wherever Higgs runs.
- The local decision model opens nothing new on the other device either: your main device reaches it through the Courier's one door (8110), and the model itself stays private to that device. SkyrimNet still talks to the same address on your main device, wherever the model runs.
- LM Studio and Ollama on that device stay private to it. The Courier passes requests along internally, so their ports do not need opening.

**What goes out**

- To cloud AI providers: HTTPS (TCP 443).
- To your other devices: TCP 8110, and a UDP 8099 broadcast on your home network to find them.

**Changed a port?** The tables show the default port numbers.

### Trouble?

**Summary:** Quick answers for the things that most often go wrong. If yours isn't here, tell us on the issue page at the bottom.
**You need:** Nothing. Start with the line that matches what you see.

**A provider's dot is grey:** This just means it isn't completely set up yet, or its companion app isn't currently running. Click on its panel to see exactly what is missing!

**Jobs waiting in line:** Each provider can only handle so many jobs at the same moment (see Settings, under **Advanced: Concurrent jobs**). When a scene is very busy, extra jobs wait their turn. This is completely normal.

**Skyrim crashed, or the chat model stopped by itself:** See **The memory guard** under **Local device**. If Skyrim crashed with the guard switched off, turn it on.

**NPCs went quiet:** Hop over to the Speeds tab to see which request failed, and then try running that exact same model in the Quick Test tab to see what the error is.

**Voice or speech to text isn't working and someone asks what SkyrimNet sends:**
1. Open **Settings** (the ⚙ at the top right).
2. Turn on **Log what SkyrimNet sends**.
3. Do the thing that fails once more in the game.
4. Press **Open log folder** in **Settings** (under **Logs**) and send the file `multiproxy.log` from it.

Don't send `config.json`: it holds your keys. The log writes only the names and sizes of what SkyrimNet sent, never your words or the sound, and it turns itself off after an hour.

**Mod not detected:** This means MultiProxy was started manually. If you install the SkyrimNet MultiProxy mod, Skyrim will start MultiProxy for you. Open **Settings** (the ⚙ at the top right) to see where to get it.

**Found a bug, or have an idea?** We would love to hear it! Open an issue at github.com/awesmdiver/skyrimnet-multiproxy/issues and tell us what you were doing, what happened, and your MultiProxy version (Settings, under About).

### Glossary

A quick guide to the words you will see around MultiProxy. If a term on your screen is new to you, you will find its simple meaning right here!

**API key (pay-as-you-go key)**: A secret code from a service that charges per use. MultiProxy safely keeps it, and SkyrimNet never sees it.

**API Style**: A setting in SkyrimNet that says what kind of requests a provider takes. It uses Chat Completions for normal models and System One (TypeSafe) for decisions.

**Backup**: A second model for a job. It jumps in to answer when your first choice fails or is busy.

**Decision model (Quick decisions)**: A tiny, fast model that answers SkyrimNet's quick questions like NPC moods or who speaks next instead of writing dialogue.

**First word**: How long it takes until a reply starts appearing. A fast first word is what makes an NPC feel quick.

**Graphics memory (VRAM)**: The memory on your graphics card. The game, local models, and the voice engine all share it.

**Higgs voice**: The voice engine that speaks NPC lines. It copies each voice from a short voice clip.

**Jev**: TypeSafe's paid decision model. MultiProxy can use it with an API key, or you can run your own free local decision model instead.

**Job**: One of SkyrimNet's kinds of work, like Dialogue, Combat, Memory, Diary Generation, Vision, or jobs added by other mods. Each job goes to a model.

**Local model**: A model running on your own graphics card, downloaded and started by MultiProxy. It is totally free and private.

**Model**: The specific one that answers, identified by its name like `claude-sonnet-5-5` or `gemma-4-12b`. A job goes to a model.

**MultiProxy**: This tool! It is the one address SkyrimNet sends everything to, which passes each request to the model you chose.

**MultiProxy Courier**: The small helper app you install on another device so MultiProxy can use it.

**MultiProxy's address (endpoint)**: The web address SkyrimNet sends requests to, like `http://127.0.0.1:8000`. You paste it once into SkyrimNet.

**Other devices**: Extra computers in your home that can run models for you.

**Port**: The number after the colon in an address, like `8000`. Change it only if something else on your device is using it.

**Provider**: Where models come from. This can be a subscription (Claude, ChatGPT), a pay-as-you-go service (Gemini, DeepSeek, Nano-GPT), a local program (Ollama, LM Studio), this device, or another device.

**Routing**: Choosing which model answers which job. You set this up in the Routing tab; [Routing](#help/routing) in Help explains it.

**Skyrim mod (SkyrimNet MultiProxy mod)**: MultiProxy's small mod that lets it start and stop with the game.

**SkyrimNet**: The Skyrim mod that gives NPCs AI conversations, memories, and behaviour. MultiProxy works for it.

**Subscription**: A monthly plan you already pay for, like Claude, ChatGPT/Codex, or Google. MultiProxy can log in and use it without a key.

**Tokens**: The small pieces text is counted in. Pay-as-you-go services charge by them.

**Voice clip**: A short recording a voice is copied from.
