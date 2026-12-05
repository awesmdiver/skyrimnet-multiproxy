"""The "Set SkyrimNet up once" steps used to be drawn here as a hideable box with a "SkyrimNet setup" link (Quick switch part 4, 2026-11-22).

Since 2026-11-23 (the Quick Switch page in the new look) the page draws them itself in an accent-bar card, from the same steps Settings and Help show (`SN_STEPS`, get_started_ui.py), and only while
SkyrimNet has sent nothing yet (quick_switch_ui.py `qsSetupCard`): no fold, no link, no count. They stay in Settings and Help. This module keeps only the small link to Settings.
"""
CSS = ""

JS = r"""// ---------------- Quick switch tab: the way to the SkyrimNet setup in Settings ----------------
function snSetupOpen() { showMainTab('settings'); if (typeof stNavTo === 'function') setTimeout(() => stNavTo('get'), 60); }
"""
