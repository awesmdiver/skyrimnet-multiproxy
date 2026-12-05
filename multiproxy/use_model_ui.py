"""What a model can be used for, on the Providers tab (Quick Switch part 4, 2026-11-22; the assigning moved to the Quick Switch page on 2026-11-24).

Nothing is assigned on the Providers page any more: the row's one action is drawn by providers_page_ui.py (Use model > opens the Quick Switch page; Classic use: a copy icon). What stays here
is the one rule for which uses a model has, from the kinds its provider reported (`p.kinds`, model_kinds.py):
  - a model of a Decisions kind only offers Decisions; a Chat model never offers Decisions; a model that is both is both (never guessed);
  - a model with no kind reported is a chat model (as it always was on this page); a provider shown as "Decisions only" (Perplexity) only offers Decisions;
  - a model that only embeds or is "Other" has no Use model button (it keeps the copy icon).

`umButtons(p, mid)` is what the rows call; it is the one action, by mode.
"""

JS = r"""// ---------------- Providers: which uses a model has ----------------
function umUses(p, mid) {
  // What this model can be used for: { chat, decisions } from the kinds its provider reported. Nothing is guessed: no kind is a chat model, "Decisions only" is Decisions only.
  const k = p && p.kinds && p.kinds[mid];
  if (!k) return p && p.tag === 'Decisions only' ? { chat: false, decisions: true } : { chat: true, decisions: false };
  const chat = k.indexOf('Chat') >= 0 || k.indexOf('Vision') >= 0, decisions = k.indexOf('Decisions') >= 0;
  return { chat: chat, decisions: decisions };
}
function umButtons(p, mid) { return pgAction(p, mid); }          // (providers_page_ui.py: Use model > in Quick Switch, the copy icon in Classic use)
"""

CSS = ""
