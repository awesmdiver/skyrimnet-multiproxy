"""The Speeds tab's "Prompt size" view and the Local models warning (2026-10-25). Built to design/mockup-listening-top-3.html, section 1: how big SkyrimNet's prompts are for each
job, set against the context of the model that answers it. Plain strings in their own file, spliced into multiproxy.py's page; the view and its toggle are added to the Speeds
card by the script itself (the same way speeds_time_ui.py and speeds_local_ui.py do it), so a page without a Speeds tab has none of it. The data is `GET /config/prompt-size`
(prompt_size.py): every number and every verdict sentence is worked out there, this file only draws them. Everything from the server goes through _escapeHtml.

Two places show it: the card (always), and one warning line on a local model's row on the Local models tab, only when today's biggest prompt for a job that model answers is over
70% of its context (nothing is drawn when all is well).
"""

PROMPT_SIZE_CSS = r"""
  /* Speeds tab: Prompt size -- psz-* classes; the card, view toggle, range picker and role-table look are reused. Text uses the card's full width. */
  .psz-hint { color:var(--muted); font-size:0.85rem; margin:10px 0 12px }
  .psz-hint ol { margin:6px 0 0; padding-left:20px }
  .psz-table td.n { font-variant-numeric:tabular-nums; white-space:nowrap }
  .psz-table tr.psz-row { cursor:pointer }
  .psz-table tr.psz-on td { background:color-mix(in srgb, var(--accent) 8%, transparent) }
  .psz-job { font-weight:600 }
  .psz-small { font-size:0.74rem; color:var(--muted); margin-top:3px }
  .psz-strip { position:relative; height:10px; min-width:160px; background:var(--panel); border:1px solid var(--line); border-radius:6px }
  .psz-typ { position:absolute; left:0; top:0; bottom:0; background:var(--muted); opacity:0.55; border-radius:6px 0 0 6px }
  .psz-max { position:absolute; top:-3px; bottom:-3px; width:3px; margin-left:-3px; border-radius:2px; background:var(--accent) }
  .psz-max.lv-warn { background:var(--warn) } .psz-max.lv-bad { background:var(--err) }
  .psz-warn { color:var(--warn) }
  .psz-spark { display:flex; align-items:flex-end; gap:2px; height:28px; margin-top:6px }
  .psz-spark i { display:block; width:6px; min-height:1px; background:var(--muted); opacity:0.7; border-radius:1px }
  .psz-range { display:inline-flex; margin:0 0 12px }
"""

PROMPT_SIZE_JS = r"""// ---------------- Speeds: prompt size ----------------
let pszToday = [];                // today's jobs, for the warning line on the Local models tab
// ---- the warning line on the Local models tab: only when something is wrong ----
async function pszLoadToday() {
  let data = null;
  try { data = await (await fetch('/config/prompt-size?range=today')).json(); } catch (e) { return; }
  const jobs = (data && data.jobs) || [];
  const sig = JSON.stringify(jobs.map(j => [j.provider, j.model, j.biggest, j.context]));
  if (sig === JSON.stringify(pszToday.map(j => [j.provider, j.model, j.biggest, j.context]))) return;
  pszToday = jobs;
  if (typeof lmRender === 'function' && typeof lmState !== 'undefined' && lmState) lmRender();
}
function pszGo(modelId) { showMainTab('speeds'); if (typeof skOpenModel === 'function') skOpenModel('local:' + modelId); }
function pszLocalWarn(modelId) {
  const bad = pszToday.filter(j => j.provider === 'Local' && j.model === modelId && j.verdict && (j.verdict.level === 'warn' || j.verdict.level === 'bad'));
  if (!bad.length) return '';
  const j = bad.reduce((a, b) => (b.biggest > a.biggest ? b : a));
  return mpWarn('Large SkyrimNet prompt · Biggest prompt today was ' + j.biggestText + ', which is ' + (j.verdict.level === 'bad' ? 'larger than ' : 'close to ') + j.contextText + '.',
    { cls: 'psz-small psz-warn', after: '<a href="#" style="color:var(--accent); text-decoration:underline" data-id="' + _escapeHtml(modelId) + '" onclick="pszGo(this.dataset.id); return false">See this model\'s page</a>' });
}
"""
