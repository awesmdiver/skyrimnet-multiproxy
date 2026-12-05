"""The Quick switch tab (2026-11-22): the Quick switch card has its own tab, right after Overview.

The card itself is quick_switch_ui.py / quick_switch_presets_ui.py, moved, not rebuilt: it still reads and writes everything through task_choices.py and its endpoints. The scripts are
still joined into `overview_ui` (they share its helpers and its one answer, `ovLast`), and `ovPaint` there draws the Overview into `#ovBody` and the card into `#qsCardBox` in one go, so
the rows' button numbers always belong to the same draw. The tab key is `qswitch` (the key `showMainTab` is called with); the address is `#quick-switch`, set while the tab is open and
read when the page loads or the address changes (a link such as `.../#quick-switch` opens the tab). The "Set SkyrimNet up once" steps are drawn inside the card by quick_switch_ui.py,
only while SkyrimNet has sent nothing yet.

The tab's name is "Quick switch". The page's other tabs keep their own keys and names.
"""

NAME = "Quick Switch"
KEY = "qswitch"
HASH = "#quick-switch"

TAB_HTML = """<div class="tab" id="tabQuickSwitch" onclick="showMainTab('qswitch')">Quick Switch</div>"""

PANE_HTML = """
  <div id="paneQuickSwitch" style="display:none">
    <div id="qsBackBox"></div>
    <div id="qsNewTasks"></div>
    <div id="qsCardBox"><div class="lm-muted">Reading your setup…</div></div>
  </div>
"""

JS = r"""// ---------------- The Quick switch tab ----------------
// Called by showMainTab: the address is #quick-switch while the tab is open, and plain again when another tab opens.
function qsTabOpened() { try { history.replaceState(null, '', '#quick-switch'); } catch (e) {} }
function qsTabClosed() { qsBack = null; if (typeof qs !== 'undefined') { qs.job = null; qs.flash = null; } qsBackDraw(); try { if (location.hash === '#quick-switch') history.replaceState(null, '', location.pathname + location.search); } catch (e) {} }
function qsFromHash() { if ((location.hash || '') === '#quick-switch') { showMainTab('qswitch'); return true; } return false; }
window.addEventListener('hashchange', () => { if ((location.hash || '') === '#quick-switch') showMainTab('qswitch'); });
setTimeout(qsFromHash, 0);

// ---- opened from a failing service's card (provider_failures_ui.py): Back returns to that card ----
var qsBack = null;
function qsBackDraw() {
  const b = document.getElementById('qsBackBox');
  if (!b) return;
  b.innerHTML = qsBack ? '<div class="pv-back"><a class="lm-link" role="button" tabindex="0" onclick="pvBackToCard()" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();pvBackToCard();}">\u2190 Back to ' + esc(qsBack.name || 'the service') + '</a></div>' : '';
}
async function qsOpenTask(key, from) {          // that task's Service list open, ready to pick another
  if (!qs.d && typeof qsLoad === 'function') await qsLoad();
  qs.all = true;
  qsDismissOthers('none');
  ovRepaint();
  const ri = qsReg.findIndex(t => t && t.key === key);
  if (ri >= 0) qsOpen(ri, 'service');
  qsBack = from || null; qsBackDraw();
  setTimeout(() => { const e = document.getElementById('qsQ'); if (e && e.scrollIntoView) e.scrollIntoView({ block: 'center' }); }, 30);
}
async function qsOpenSeveral(keys, from) {          // "Set several at once" with those tasks already ticked
  if (!qs.d && typeof qsLoad === 'function') await qsLoad();
  qs.all = true;
  qsDismissOthers('none');
  qs.several = { ticked: {}, service: null, model: null };
  (keys || []).forEach(k => { qs.several.ticked[k] = true; });
  ovRepaint();
  qsBack = from || null; qsBackDraw();
  setTimeout(() => { const e = document.querySelector('.qs-several'); if (e && e.scrollIntoView) e.scrollIntoView({ block: 'center' }); }, 30);
}
"""
