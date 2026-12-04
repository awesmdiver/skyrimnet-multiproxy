# Releasing SkyrimNet MultiProxy

Two repos build one release, and they must not bleed into each other. This doc is the authority on
which one owns what, exactly which files cross the line, and which files must never cross it.

- **`skyrimnet-multiproxy-dev`** (private) — the proxy itself: `multiproxy.py`, its tests, its own
  `TECHNICAL.md`, and the working notes. Never published as a repo.
- **`skyrimnet-multiproxy`** (public) — what the world sees: the SKSE plugin (`src/`, the built
  `.dll`), the release zip, the public `README.md` / `TECHNICAL.md` / `RELEASE_NOTES.md`, and the
  GitHub releases.

The public repo does **not** contain `multiproxy.py` in its own tree. It arrives at release time through
`release-staging\` (gitignored), which is why a hand-copy step has always existed here — and why that
step is the one place a private file can leak into a published zip.

---

## What crosses from dev to public

Exactly these files, into `release-staging\`. Nothing else, ever. **When the dev repo adds a new
program file that `multiproxy.py` imports, it joins this list** (and `sync-release-staging.ps1` /
`build-release.ps1` in the same change), or the release zip ships a proxy that can't start. First
case: `local_models.py` and `local_models_ui.py` (Local models, 2026-09-30).

| Staged file | Comes from | Notes |
| :--- | :--- | :--- |
| `multiproxy.py` | dev repo root | The main program |
| `local_models.py` | dev repo root | Built-in local models (llama.cpp). Imported by `multiproxy.py` |
| `local_models_ui.py` | dev repo root | The Local models card. Imported by `multiproxy.py` |
| `requirements.txt` | dev repo root | Runtime deps only — **not** `requirements-dev.txt` |
| `config.example.json` | dev repo root | The template, with placeholder keys |
| `multiproxy.ini.example` | dev repo root | The template |
| `start-proxy.bat` | dev repo root | |
| `LICENSE-proxy.txt` | dev repo's `LICENSE` | Renamed on copy. MIT requires galanx's and rhinos0608's notices to travel with the bundled code |

## What must never cross

Each of these has a real reason, not a tidiness reason:

| Never publish | Why |
| :--- | :--- |
| **`config.json`** | Live API keys in plaintext — OpenRouter, GLM, Nano-GPT, Gemini. It sits one character away from `config.example.json` in the same folder, so a careless glob or a tab-completion slip publishes real credentials. This is the single highest-risk file in either repo. |
| `multiproxy.ini` (and an old `proxy.ini`) | Personal SkyrimWatcher paths. `multiproxy.ini.example` is the template that ships. |
| `proxy.log` | Request history from real play sessions. |
| `prompts/` | Queue, handoffs, board state — the working record, not a product. |
| `tests/`, `pytest.ini`, `requirements-dev.txt` | Development-only. A user running the release never needs them. |
| `design/`, `docs/`, dev's `CLAUDE.md` | Internal design material. |
| dev's `TECHNICAL.md` and `README.md` | The public repo has its **own** versions of both, written in a different voice for a different reader. Copying dev's over them is a real, easy mistake — they have identical filenames. |

**The rule that catches all of it:** stage by an explicit six-name manifest, never by copying a folder
or a wildcard. `build-release.ps1` refuses to build if a forbidden file is sitting in
`release-staging\`.

---

## Releasing

1. **Confirm what actually changed.** In the dev repo, read the commits since the last release tag.
   If only `multiproxy.py` changed, this is a proxy-only release — the SKSE plugin's own **code** doesn't
   need touching, but see the next step: its **version** still needs bumping and rebuilding, every
   time, with no exception.
2. **The plugin's version ALWAYS moves to match the release, every release — no exceptions, even
   when `src/` didn't change at all.** This used to be optional ("knowingly ship the plugin at its
   existing version" was a valid choice, noted in the release notes if it might confuse anyone) —
   **it no longer is.** The dashboard (`multiproxy.py`, since the v3.0.0 version-display feature) now
   actively shows the proxy's version next to the plugin's own reported version and flags it as a
   visible warning if they disagree. A "proxy-only" release that skips the plugin's version bump
   doesn't just risk *looking* stale — it now makes every single player's dashboard show a false
   "these don't match, something might be wrong" warning that was never actually a real problem.
   Bumping-and-rebuilding a functionally-unchanged plugin, purely so its reported version stays
   current, is now a mandatory step of every release, not a judgment call.

   **Three numbers must move together and must always agree with each other, every time** — two for the
   plugin, one for the proxy:
   - **The proxy's own version: `PROXY_VERSION` in `multiproxy.py` in the dev repo** (`skyrimnet-multiproxy-dev`,
     near the top of the file). The dashboard shows it next to the plugin's version and warns players
     *"Proxy and plugin versions don't match"* whenever they differ. **This one was missed in the v3.1.0
     release** — the plugin said 3.1.0, `proxy.py` still said 3.0.0, and every player saw that false warning
     until the zip was rebuilt. Bump it in the dev repo and commit it **before** staging, so the staged
     `multiproxy.py` carries the new number. After staging, open `release-staging\proxy.py` and check the number
     yourself.
   - `skse-project.json`'s `Version` — names the plugin and drives the release zip's own filename.
   - `CMakeLists.txt`'s `project(SkyrimNetMultiProxy VERSION X.Y.Z ...)` — the thing that actually
     feeds the *compiled* version string (`SKYRIMNET_MULTIPROXY_VERSION_STRING`, what
     `SkyrimNetMultiProxy.log` reports and what the new dashboard check reads). **These two
     genuinely drifted apart for real in the v3.0.0 release** — `skse-project.json` got bumped,
     `CMakeLists.txt` didn't, and the compiled plugin kept reporting the old version despite the zip
     being named correctly. Check both, every release, not just one.
   - After bumping `CMakeLists.txt`, a real reconfigure + rebuild is required (`project()`'s
     `VERSION` only takes effect after `cmake -B build -S ...` regenerates — `cmake --build` alone
     against a stale cache won't pick it up). Confirm the rebuilt `.dll` actually reports the new
     version (via `SkyrimNetMultiProxy.log` or the `tools/launch-proxy-test` harness) before moving
     on — don't trust the version number in a file alone.
   - **Build the DLL with `.\build-mod-package.ps1 -OutDir <scratch> -AppVersion X.Y.Z`**, the plain
     release version. A quick test build passes MultiProxy's full test version instead
     (`-AppVersion 5.0.0-test38`): the mod then reports `5.0.0-test38`, so MultiProxy warns when a
     test build's mod is older than its own. `build-release.ps1` refuses a DLL built with a test suffix.
3. **Stage the six files** — `sync-release-staging.ps1`, which copies exactly the manifest above and
   refuses anything else.
4. **Build the zip** — `.\build-release.ps1`. It reads the version from `skse-project.json` and writes
   `github-releases\SkyrimNetMultiProxy-vX.Y.Z.zip`. In the same run it writes the mod-only package
   `github-releases\SkyrimNetMultiProxy.zip` (just `SKSE\Plugins\SkyrimNetMultiProxy.dll`,
   laid out for mod managers); the Windows installer picks that one up. After any change to the mod's
   code, confirm `dumpbin /imports build\Release\SkyrimNetMultiProxy.dll` still lists `MSWSOCK.dll`
   (see TECHNICAL.md, "The exit notice"): losing it silently stops the "Skyrim closed" message.
5. **Check the zip before it goes anywhere.** First, the versions: the zip's `multiproxy.py` `PROXY_VERSION`,
   the plugin's reported version, and the zip's filename must all say the same X.Y.Z. Then list its
   contents and confirm: no `config.json`, no
   `proxy.ini`/`multiproxy.ini`, no `.log`, no `tests`, no `prompts`, one top-level `SkyrimNet MultiProxy\` folder, and
   `LICENSE-proxy.txt` present. A published zip can't be unpublished from anyone who already has it.
6. **Write the notes.** `RELEASE_NOTES.md` gets the new version's section on top, and the GitHub
   release body is the same text. Design side drafts, Gemini gets a real pass at it, the director
   approves the final wording. The header sells **one** flagship feature, not a flat list.

   **House style — a release page should look like the README.** Same icon vocabulary, so everything
   published reads as one family:

   | Section | Header |
   | :--- | :--- |
   | What changed | `## ✨ What's New` |
   | Smaller fixes | `## 🔧 Improvements & Polish` |
   | Caveats, upgrade notes | `## 📋 Good to Know` |
   | Who to thank | `## 🤝 Special Thanks` |
   | Where to report things | `## 💬 Need Help?` |

   Two more rules that go with it:

   - **A banner image at the very top**, the same way `README.md` opens with one. It lives in
     `assets/` (past the `assets/*` ignore rule, with its own `!assets/…` exception), shrunk to
     1600px wide, with the full-res original kept beside it locally. The release body references it
     by absolute `raw.githubusercontent.com` URL — a release body can't resolve a repo-relative path.
   - **No `# Heading` inside the release body.** GitHub already prints the release title above it, so
     a body-level H1 shows the same line twice. `RELEASE_NOTES.md` keeps its `# vX.Y.Z — …` heading,
     since that's what separates one version from the next in a single file; strip it when publishing.
7. **Publish** — tag, `gh release create`, attach the zip. Never on your own initiative: the director
   approves the notes and says go.
8. **Afterwards — three things, in order, and don't skip the first one:**

   1. **Update the public `README.md`.** This step has actually been missed before (v3.0.0) —
      publishing the release does NOT do this automatically, and it's easy to feel "done" right
      after tagging/publishing when the real user-facing doc hasn't moved yet. Concretely: does
      `## ✨ Key Features` need a new bullet for this release's headline feature(s)? Does any
      existing bullet or tip now read stale (an old warning, an old workaround, an old provider
      count) given what just shipped? Write it in the README's **own voice** — don't just paste
      dev's bullets or `RELEASE_NOTES.md` prose across; this is a living "what can it do right now"
      doc, not a changelog entry.
   2. **Write/update the Discord post** — see its own dedicated guidance below.
   3. **Clear the release's TODO lines.**

   **GitHub and Discord are two different kinds of document.** The director's own framing (2026-09-16):
   *"github is the series of announcements — Discord is what the current build is about."*

   | | GitHub releases | The Discord post |
   | :--- | :--- | :--- |
   | What it is | One entry per version, kept forever | **One living post, replaced each release** |
   | Written for | Someone asking "what changed in this version" | Someone asking "what is this mod" |
   | Carries | Only that version's changes | Links, features, setup, requirements, ToS, credits — every time |
   | Overlap with last time | None | Most of it, and that's correct |

   So a release's notes are a changelog and stop there, while the Discord post is a full standalone
   description whose changelog block near the top is the part that actually changes. Most of that post
   being identical to last time is right, not lazy — and it should never be written as a terse "here's
   what's new" announcement.

   **The Links block carries three entries, every time** (the third added by the director on the v2.4.1
   post, 2026-09-16 — *"let's make sure we keep that going forward"*):

   ```
   - GitHub + full guide: <https://github.com/awesmdiver/skyrimnet-multiproxy>
   - Download: <https://github.com/awesmdiver/skyrimnet-multiproxy/releases/latest>
   - Issues / feature requests: <https://github.com/awesmdiver/skyrimnet-multiproxy/issues>
   ```

   The angle brackets suppress Discord's link preview. They only work with **no space inside them** —
   `<url >` renders the brackets as literal text instead, which is easy to introduce when editing the
   post by hand and easy to miss.

   It's written for **4,000 characters** (the director has Discord Nitro), not the default 2,000 — two
   posts were needlessly compressed before anyone checked. Measure the final text anyway: a copy pass
   will sail past a hard limit even when told not to, which has happened twice.

---

## Keeping the two repos honest

- Anything user-facing that lands in dev's README is a **flag**, not a publish: the public README only
  describes what a released version can actually do. A feature sitting unreleased in dev doesn't
  belong there yet.
- The public repo's own `TECHNICAL.md` describes the plugin and the release mechanics. The proxy's
  internals are documented in the dev repo's `TECHNICAL.md` and stay there.
- When the proxy gains a provider, the release notes and public README are the only public surfaces
  that need to change. If you find yourself copying anything else across, stop and re-read the table
  above.
