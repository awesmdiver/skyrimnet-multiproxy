"""The welcome pop-up (2026-11-22, Welcome part 2): set Quick switch up from what SkyrimNet uses today. Built to design/mockup-welcome-and-import.html, revision 2 (R2-1 to R2-8).

Five steps in a pop-up: the first screen, what SkyrimNet uses today, the review (with tick boxes), saving and importing the two presets, and checking the connection. It is shown once the first
time (the state is remembered), it can be opened again from Settings and Help, and it resumes where the player left off (SkyrimNet is read again before it goes on). "Not now" and
"Keep my current setup" are there throughout and turn Quick switch off (the Quick switch tab then shows a short "turn it on" panel; a Settings switch does the same).

Everything is read and saved through part 1 (`skyrimnet_import.py`, endpoints `/config/welcome/*`) and the Quick switch module; this file keeps no copy of any setting. MultiProxy never writes
into SkyrimNet's folders: the pop-up only shows where the two files are (with a Copy button; there is no "Open folder") and says what to do in SkyrimNet.

Joined into `overview_ui` after the Quick switch scripts (it uses the card's pickers: qs, qsPickRow, qsEnsureOptions, qsFocusSoon, ovRepaint). Strings are drafts in WC_WORDS, quoted in the
handoff; the design side runs them through a Gemini pass. Everything from the server goes through esc().
"""

CSS = r"""
  /* Welcome pop-up (2026-11-22) -- wc-* classes */
  .wc-dialog { background:var(--panel); border:1px solid var(--line2, var(--line)); border-radius:12px; padding:20px 24px; width:min(1120px, 96vw); max-height:88vh; overflow-y:auto; display:flex; flex-direction:column; gap:10px; outline:none }
  .wc-dialog h3 { margin:0; font-size:1.1rem }
  .wc-steps { color:var(--muted); font-size:0.76rem; letter-spacing:0.04em; text-transform:uppercase }
  .wc-dialog p, .wc-dialog li { font-size:0.88rem; line-height:1.5; margin:0 }
  .wc-dialog li { margin:4px 0 }
  .wc-muted { color:var(--muted); font-size:0.84rem }
  .wc-dialog.wc-split { overflow:hidden }
  .wc-split .wc-body { overflow-y:auto; min-height:0; flex:1 1 auto; padding-right:6px }
  .wc-dialog h4 { margin:12px 0 4px; font-size:0.95rem }
  .wc-points { margin:4px 0 4px 1.2rem; padding:0 } .wc-points li { margin:3px 0 }
  /* Every welcome step (step 1 2026-11-22, director-approved look, mockup revision 4b; steps 2 to 5 the same): colour that follows the SkyrimNet theme. Theme variables only; green is the product's own --ok.
     The card and the soft green box below are a one-off exception to "no boxed callouts in pop-ups" (DESIGN.md) and are not used anywhere else. */
  .wc-split .wc-steps { color:var(--accent); font-size:0.76rem; font-weight:600; letter-spacing:0.08em; margin-bottom:-4px }
  .wc-split #wcTitle { font-size:1.25rem; color:var(--text); padding-bottom:12px; border-bottom:1px solid var(--rule) }
  .wc-split .wc-body { color:var(--muted); display:flex; flex-direction:column; gap:2px }
  .wc-split .wc-body h4 { color:var(--text); font-size:0.95rem; margin:14px 0 6px }
  .wc-split .wc-points { margin:6px 0 0 1.2rem } .wc-split .wc-points li { margin:0 0 6px } .wc-split .wc-points li::marker { color:var(--accent) }
  .wc-split .wc-points li b { color:var(--strong) }
  .wc-split .wc-body h3:not(#wcTitle) { color:var(--text); font-size:0.95rem; margin:14px 0 6px; padding:0; border:0 }
  .wc-split .wc-body b { color:var(--strong) }
  .wc-split .wc-table td { color:var(--muted) } .wc-split .wc-table td.wc-nw { color:var(--text) }
  .wc-split .wc-ft button.ghost { background:transparent; border:1px solid var(--rule2); color:var(--text); padding:8px 14px; border-radius:8px; font-size:0.85rem }
  .wc-split .wc-ft button.ghost:hover { border-color:var(--accent) }
  .wc-split .wc-ft button.primary { background:var(--accent); color:var(--bg); font-weight:600; padding:8px 18px; border-radius:8px; border:1px solid var(--accent) }
  .wc-split .wc-hero { background:var(--tint-accent); border:1px solid var(--tint-accent-line); border-left:3px solid var(--accent); border-radius:10px; padding:12px 16px; margin:16px 0 }
  .wc-split .wc-hero h4 { margin-top:0 }
  .wc-split .wc-safe { background:var(--tint-ok); border:1px solid var(--tint-ok-line); border-radius:10px; padding:12px 16px; margin:4px 0 0 }
  .wc-split .wc-safe h4 { color:var(--ok); margin-top:0 }
  .wc-split .wc-safe .wc-muted { margin-top:4px; opacity:0.75; color:inherit }
  .wc-split .wc-ft { border-top:1px solid var(--rule); padding-top:14px; margin-top:10px }
  .wc-split #wcSetUp { background:var(--accent); color:var(--bg); font-weight:600; padding:8px 18px; border-radius:8px }
  /* Step 1's two choices (mockup revision 5, .opt): a pair of radio cards at the bottom, side by side, stacked when narrow */
  .wc-ask { width:100%; margin:0 0 2px; font-weight:600; color:var(--text); font-size:0.9rem }
  .wc-ft .wc-pick { display:grid; grid-template-columns:repeat(auto-fit, minmax(240px, 1fr)); gap:12px; width:100%; margin:0 0 4px }
  .wc-opt { border:1px solid color-mix(in srgb, var(--text) 16%, transparent); border-radius:12px; padding:12px 16px; background:color-mix(in srgb, var(--text) 3%, transparent); cursor:pointer; text-align:left; color:inherit }
  .wc-opt.on { border-left:3px solid var(--accent); padding-left:14px }          /* the accent-bar look (UX-PRINCIPLES 15): a thick bar on a normal card, no tint */
  .wc-opt:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .wc-opt h5 { margin:0 0 4px; font-size:0.9rem; color:var(--text) }
  .wc-opt p { margin:0; font-size:0.82rem }
  .wc-ft.wc-ft1 { flex-direction:column; align-items:stretch }
  .wc-ft1 .wc-go { display:flex; justify-content:flex-end }
  .wc-sr { position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap }
  .wc-legend { display:flex; gap:18px; flex-wrap:wrap; color:var(--muted); font-size:0.82rem }
  .wc-tcard { border:1px solid var(--line); border-radius:8px; overflow:hidden }          /* every table sits in its own faint card */
  .wc-scroll { max-height:300px; overflow-y:auto; border:1px solid var(--line); border-radius:8px }
  .wc-scroll .wc-table th { position:sticky; top:0; z-index:1 }   /* the column names stay put while the rows scroll */
  .wc-table { width:100%; border-collapse:collapse; font-size:0.86rem }
  /* One style for every table in the welcome (mockup revision 6): a tinted strip of small spaced capitals for the column names, faint lines between rows. Opaque, so rows scroll under it cleanly. */
  .wc-table th { text-align:left; background:color-mix(in srgb, var(--text) 5%, var(--panel)); color:color-mix(in srgb, var(--text) 58%, var(--bg)); font-weight:600; font-size:11px; text-transform:uppercase; letter-spacing:0.06em; padding:7px 10px; white-space:nowrap; border-bottom:1px solid color-mix(in srgb, var(--text) 10%, transparent) }
  .wc-table td { padding:10px; border-bottom:1px solid color-mix(in srgb, var(--text) 6%, transparent); vertical-align:middle; overflow-wrap:break-word }
  .wc-table td.wc-r { text-align:right; width:1%; white-space:nowrap }
  .wc-split .wc-table .wc-warn { margin:4px 0 0; font-size:0.82rem }
  .wc-dim { color:color-mix(in srgb, var(--text) 50%, var(--bg)) }
  .wc-sec { background:color-mix(in srgb, var(--text) 3%, transparent); border:1px solid color-mix(in srgb, var(--text) 10%, transparent); border-radius:10px; padding:14px 16px; margin-top:16px }
  .wc-split .wc-body .wc-sec h3.wc-sh:not(#wcTitle) { display:flex; align-items:center; gap:8px; margin:0 0 4px; font-size:0.95rem; font-weight:600; color:var(--text) }
  .wc-pill { background:color-mix(in srgb, var(--text) 10%, transparent); color:color-mix(in srgb, var(--text) 70%, var(--bg)); font-size:12px; font-weight:600; padding:1px 9px; border-radius:999px }
  .wc-sec .wc-sub { color:color-mix(in srgb, var(--text) 62%, var(--bg)); font-size:0.82rem; margin:0 0 12px }
  .wc-sbtn { background:transparent; border:1px solid color-mix(in srgb, var(--text) 22%, transparent); color:var(--text); border-radius:7px; padding:3px 10px; font-size:12.5px; white-space:nowrap; cursor:pointer; text-decoration:none }
  .wc-sbtn:hover { border-color:var(--accent) } .wc-sbtn:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .wc-table tr:last-child td { border-bottom:0 }
  .wc-table td.wc-soft { color:var(--muted) }
  .wc-table td.wc-nw { white-space:nowrap }
  .wc-ft { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-top:8px }
  .wc-ft > div { display:flex; gap:8px; align-items:center; flex-wrap:wrap }
  .wc-panel { padding:12px 14px; border:1px solid var(--line); border-radius:10px; background:var(--panel) }
  .wc-qs-off { margin:0 0 14px }          /* (the look is steps_ui.py's: mp-card) */
  .wc-qs-off b { display:block; font-size:1rem; margin:0 0 4px }
  .wc-qs-off .wc-act { display:flex; gap:8px; margin-top:12px }
  /* "What should MultiProxy switch for you?" (2026-11-24, mockup-quick-switch-what-to-switch.html): four tick rows, each a normal card; a ticked one has the accent bar on its left (UX-PRINCIPLES 15), no tint */
  .wc-kinds { display:flex; flex-direction:column; gap:10px; margin:6px 0 0 }
  .wc-kind { display:flex; gap:14px; align-items:flex-start; padding:13px 14px; border:1px solid var(--rule2, var(--line)); border-radius:9px; background:color-mix(in srgb, var(--text) 3%, transparent); cursor:pointer; text-align:left }
  .wc-kind.on { border-left:3px solid var(--accent); padding-left:12px }
  .wc-kind:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .wc-kind b { color:var(--text); font-size:0.95rem }
  .wc-kind .wc-kd { color:var(--muted); font-size:0.84rem; line-height:1.45 }
  .wc-sw { flex:none; width:36px; height:20px; border-radius:99px; border:1px solid var(--rule2, var(--line)); background:var(--panel); position:relative; margin-top:3px }
  .wc-sw::after { content:""; position:absolute; left:3px; top:3px; width:12px; height:12px; border-radius:50%; background:var(--muted) }
  .wc-kind.on .wc-sw { background:var(--accent); border-color:var(--accent) }
  .wc-kind.on .wc-sw::after { left:19px; background:var(--bg) }
  .wc-split .wc-ft button.primary:disabled { opacity:0.45; cursor:default }
  .wc-addr { display:flex; margin:2px 0 6px }
  .wc-path { margin:4px 0 8px }
  .wc-blk { background:color-mix(in srgb, var(--text) 3%, transparent); border:1px solid color-mix(in srgb, var(--text) 10%, transparent); border-radius:10px; padding:14px 16px; margin-top:12px }
  .wc-split .wc-body .wc-blk > h4 { margin:0 0 8px; font-size:0.78rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase; color:var(--accent-text) }
  .wc-blk .mp-card { margin:8px 0 0 }
  .wc-qs-off .hp-how button { padding:3px 10px; font-size:12.5px }
  /* "Install the Skyrim mod" (2026-12-04, mockup-welcome-install-the-skyrim-mod.html): the file card, the two manager cards side by side (stacked when narrow), a warning line that keeps its space */
  .wc-file { display:flex; align-items:center; gap:10px; flex-wrap:wrap }
  .wc-filepath { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-family:Consolas, monospace; font-size:0.82rem; padding:5px 10px; border:1px solid var(--mp-card-line, var(--line)); border-radius:6px; background:color-mix(in srgb, var(--text) 5%, var(--bg)); color:var(--text) }
  .wc-two { display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:12px }
  .wc-two .wc-blk { margin-top:12px }
  .wc-reserve { min-height:1.6em }
"""

HTML = """<div id="wcBox" class="op-modal" style="display:none"></div>"""

JS = r"""// ---------------- The welcome pop-up (2026-11-22) ----------------
const WC_WORDS = {
  step: (n, t) => 'Welcome · step ' + n + ' of ' + t,
  welcomeTitle: 'Welcome to the new MultiProxy with Quick Switch', whatsNew: 'What\u2019s new',
  highlights: [['Clearer Overview', 'See your running models, your total tokens, and any problem spots all in one tidy place.'], ['New Speeds page', 'Track which models are actually answering right now and see what each task uses.'],
               ['Manual starts', 'Turn on Start local models myself so local models never wake up on their own and slow your PC.']],
  introTitle: 'Introducing Quick Switch', introLine: 'Stop pasting model names into every SkyrimNet task. Connect SkyrimNet once, and manage everything from one place:',
  points: [['Simple dropdowns', 'Pick a model for each task without copy-pasting.'], ['Bulk edits & Undo', 'Update several tasks at once, and step back if you change your mind.'],
           ['One-click presets', 'Save entire setups (like \u201cEvening play\u201d) and swap between them instantly.']],
  safeTitle: 'Safe, reversible, and optional', safeText: 'Preview your current SkyrimNet services and models before making any changes. MultiProxy creates a preset file for you to import into SkyrimNet.',
  safeList: ['Ticked tasks will go through MultiProxy.', 'Lists without MultiProxy stay as they are, unless you tick them.', 'Already using MultiProxy? In lists with other services, only MultiProxy\u2019s entries change.'],
  safeEnd: 'MultiProxy also saves a copy of your setup so you can go back. Your first saved copy is never replaced.',
  chooseQ: 'How do you want to choose your models?', optQuick: 'Quick Switch (recommended)', optClassic: 'Classic',
  optQuickText: 'Pick a model for every SkyrimNet task from MultiProxy’s Quick Switch tab. We read your SkyrimNet setup and set it all up for you.',
  optClassicText: 'Keep copying model names into SkyrimNet yourself. Everything works as before, and you can switch to Quick Switch any time from Settings.',
  notNow: 'Not now', back: 'Back', next: 'Continue', close: 'Close', done: 'Done',
  foundTitle: 'Here is what SkyrimNet uses today', legendOn: 'Already points at MultiProxy', legendOff: 'Points somewhere else', cols2: ['Task', 'Provider', 'Model'],
  elsewhere: 'A task that points somewhere else, for example OpenRouter directly, shows that provider as it is and stays as it is in SkyrimNet unless you choose to change it.',
  showAll: n => 'Show all ' + n + ' tasks', reading: 'Reading SkyrimNet...', multiproxy: 'MultiProxy',
  reviewTitle: 'Review what will change', reviewText: 'Tick the tasks MultiProxy should take over. Nothing is saved until you press the button.',
  routed: 'Handled by Routing', taskWord: n => (n === 1 ? ' task' : ' tasks'), none: 'none', dash: '\u2014', routedNote: 'These already have their own choice in MultiProxy, so there is nothing to do here.', routedCols: ['Task', 'Handled by'],
  cols3: ['Task', 'In SkyrimNet', 'After (MultiProxy)'], alternates: ' (alternates)', modelsTurns: n => n + ' models taking turns', modelsRandom: n => n + ' models picked at random',
  keepTurns: n => n === 2 ? 'Keep both, taking turns' : 'Keep all ' + n + ', taking turns', onlyFirst: 'Use only the first',
  afterMove: m => m, afterTurns: (m, n) => 'takes turns between ' + n + ' models, starting with ' + m, afterAlready: 'already points at MultiProxy', alreadyLeft: n => n + (n === 1 ? ' task already points' : ' tasks already point') + ' at MultiProxy and ' + (n === 1 ? 'is' : 'are') + ' not shown.', nothingToChange: 'Nothing needs to change. Everything you ticked already points at MultiProxy.', afterPartial: (at, m) => 'MultiProxy answers as the ' + at.join(' and ') + (at.length === 1 ? ' model: ' : ' models: ') + m, afterLeave: 'left as it is',
  afterName: n => 'will send ' + n,
  afterKeep: m => 'keeps your MultiProxy choice: ' + m, backups: n => n ? ' +' + n + (n === 1 ? ' backup model' : ' backup models') : '',
  // Gemini's words (2026-12-04), "Lead-in · details" (mpWarn): the entries' model names are `code chips`; warnSame's `answer` comes with its model already in one
  warnWhole: names => 'Replaces existing list · Replaces the whole list (' + names.length + (names.length === 1 ? ' entry: ' : ' entries: ') + names.map(n => '`' + n + '`').join(', ') + ') with one MultiProxy entry.',
  warnCombine: names => 'Combines MultiProxy entries · Combines ' + names.length + ' MultiProxy entries (' + names.map(n => '`' + n + '`').join(', ') + ') into one.',
  warnLost: list => 'Some settings not kept · Settings won\u2019t be kept for ' + list.map(x => '`' + x.name + '`: ' + x.settings.join(', ')).join('; for ') + '.',
  warnSame: (names, answer) => 'Entries share one route · MultiProxy\u2019s ' + names.length + ' entries (' + names.map(n => '`' + n + '`').join(', ') + ') get the same name, so ' + answer + ' handles all of them.',
  warnFollowers: names => 'Also affects other entries · Also changes ' + names.join(', ') + ' (no list of ' + (names.length === 1 ? 'its' : 'their') + ' own).',
  warnFollows: 'Also affects Dialogue · Still changes with **Dialogue** (no list of its own).',
  stays: 'Not set up to use MultiProxy', staysNote: 'These keep their current provider and model, unless a task follows Dialogue.', chooseHere: 'Choose a service here...', chosenHere: 'chosen here',
  staysCols: ['Task', 'Provider', 'Why', ''],
  save: 'Save these choices in MultiProxy', stale: 'SkyrimNet list updated · SkyrimNet changed since you looked, so here is the new list.',
  importTitle: 'Import the MultiProxy preset into SkyrimNet', saved: 'We saved two presets for you, in this folder:', copy: 'Copy',
  fileMain: 'the tasks you selected, pointed at MultiProxy.', fileBefore: 'your setup as it is now, so you can go back any time.',
  savedOther: 'Your saved preset files are in this folder:', fileEarlier: 'a copy of your setup saved earlier. SkyrimNet already uses MultiProxy\u2019s names, so no new copy was saved.',
  fileOriginal: 'the first copy MultiProxy saved. It is never replaced.', noBackup: 'No saved copy to restore · SkyrimNet already uses MultiProxy\'s names, so there\'s no saved copy to go back to.',
  steps: ['In SkyrimNet, open <b>AI &gt; Models</b> and press <b>Import</b>.', 'Click the empty space in the address bar at the top of the window, paste the folder location above, and press Enter.',
          'Choose <b>MultiProxy.yaml</b> and press <b>Select</b>.', 'In <b>Model Presets</b>, choose <b>MultiProxy</b> under <b>MY PRESETS</b>.'],
  goBackLead: 'To go back later:',
  goBack: f => ['Import <code>' + esc(f) + '</code> into SkyrimNet the same way.', 'Under <b>MY PRESETS</b> in <b>Model Presets</b>, choose <b>' + esc(wcPresetId(f)) + '</b>.', 'To restore MultiProxy\u2019s own choices, go to <b>Settings</b>.'],
  goBackNone: ['In SkyrimNet, choose the preset you used before.', 'To restore MultiProxy\u2019s own choices, go to <b>Settings</b>.'],
  doneIt: 'I’ve done it', createFirst: 'MultiProxy provider needed · First add MultiProxy to SkyrimNet\'s providers:', added: 'I’ve added it', noImport: 'Nothing to import · This SkyrimNet version has no preset Import button. Your setup wasn\'t changed.',
  buildFailedLead: 'Import didn\'t finish', buildFailed: 'Your MultiProxy choices are saved; nothing in SkyrimNet changed.',
  checkTitle: 'Check the SkyrimNet connection', checkText: 'Start the game and talk to someone. Tasks appear here when the game uses them, so some may take a while. You can close this and check later.',
  waiting: 'Waiting for SkyrimNet. You can close this and check later.', checkCols: ['Task', 'Status'], answering: 'Answering...', answered: m => 'Answered by ' + m, notSeen: 'Not seen yet',
  usesOwn: m => 'Using SkyrimNet\'s choice · Uses SkyrimNet\'s choice: `' + m + '`.',
  fixOwn: 'SkyrimNet sent its own model · Request reached MultiProxy with SkyrimNet\'s model. In SkyrimNet (**AI > Models**), find this task, pick MultiProxy, and enter this model:',
  fixOwnMany: 'SkyrimNet sent its own models · Requests reached MultiProxy with SkyrimNet\'s models. In SkyrimNet (**AI > Models**), find each task, pick MultiProxy, and enter its model below:',
  skip: 'Skip, I’ll check later', openQs: 'Open Quick Switch', setUpVoice: 'Set up Voice', setUpStt: 'Set up speech to text', setUpBoth: 'Set up voice and speech',
  notFoundTitle: 'SkyrimNet not found', notFoundText: 'Run the game once, then come back, or choose the SkyrimNet folder yourself.', chooseFolder: 'Choose the folder...', withoutImport: 'Continue without importing',
  severalText: 'Multiple folders found · More than one SkyrimNet folder was found. Choose the one you play with.', unreadable: 'Couldn\'t read SkyrimNet setup · MultiProxy couldn\'t read SkyrimNet\'s setup. Nothing was changed.', useThis: 'Use this one',
  restoreTitle: 'Restore setup', restoreOne: '1. MultiProxy: put your MultiProxy choices back to how they were before the welcome setup.', restoreNone: 'No restore point · There\'s no restore point yet.',
  restoreCols: ['Task', 'Now', 'Then'], restoreBtn: 'Restore my MultiProxy choices', restoreTwo: f => '2. In SkyrimNet, import <code>' + esc(f) + '</code> and choose it.', restoreTwoNone: '2. In SkyrimNet, choose your earlier preset—MultiProxy has no saved copy of it.',
  restoreClassic: 'The Classic style only changes how this dashboard looks; it does not restore SkyrimNet.', restoreEE: 'Everything else changes too.', nothingChanges: 'Nothing would change.',
  offTitle: 'Quick Switch is off', offTitleMore: 'Quick Switch isn\u2019t turned on yet.', offText: 'Choose and change the model for every SkyrimNet task here, in one place.', turnOn: 'Turn it on', failed: 'Couldn\u2019t finish that · That couldn\u2019t be done.',
};
Object.assign(WC_WORDS, {          // Routing 5.0: tasks set in Routing (spec 8)
  inRouting: 'Set in Routing', keepThem: 'Keep them', replaceThem: 'Replace them',
});
Object.assign(WC_WORDS, {          // 2026-11-24: the step that asks what MultiProxy should switch, and the end steps for voice and speech
  kindsTitle: 'What should MultiProxy switch for you?', kindsText: 'Tick what you want to choose here. Anything you leave off stays exactly as SkyrimNet has it.',
  kinds: [['tasks', 'AI models for your tasks', 'Dialogue, memory, vision and the other jobs. You pick the model for each from Quick Switch.'],
          ['decisions', 'Quick decisions', 'The small, fast questions SkyrimNet asks all the time, like who speaks next.'],
          ['voice', 'Voice', 'Speaking: MultiProxy\u2019s own voices (Breeze, Higgs and more).'],
          ['stt', 'Speech to text', 'Turning what you say into text for your NPCs.']],
  kindsNone: 'Selection needed · Tick at least one option, or press **Back**.', connectTitle: 'Connect SkyrimNet to MultiProxy', connectVoice: 'How to connect SkyrimNet', connectStt: 'How to connect SkyrimNet to speech',
  decisionsRow: 'Decisions', reached: 'Reached MultiProxy', saveNone: 'Continue',
});
Object.assign(WC_WORDS, {          // 2026-12-04: the step "Install the Skyrim mod" (design/mockup-welcome-install-the-skyrim-mod.html, revision 1)
  modTitle: 'Install the Skyrim mod',
  modText: 'MultiProxy includes a small Skyrim mod that tells it who’s talking, who your companions are, and more. It also starts MultiProxy with the game if it isn’t already running.',
  modFile: 'The mod file', openFolder: 'Open folder', copyLocation: 'Copy location', copied: 'Copied', releasePage: 'Open release page ↗',
  modVortex: 'With Vortex', modMo2: 'With Mod Organizer 2',
  vortexSteps: f => ['Drag <code>' + esc(f) + '</code> onto Vortex’s <b>Mods</b> page.', 'Press <b>Enable</b>, then <b>Deploy</b> if Vortex asks.', 'Updating? Vortex asks to replace the old one: pick <b>Replace</b>.'],
  mo2Steps: f => ['Press <b>Install a new mod from an archive</b> (the box icon) and pick <code>' + esc(f) + '</code>.', 'Tick it in the mod list.', 'Updating? Pick <b>Replace</b> when MO2 asks.'],
  modOlder: (have, want) => 'Mod version mismatch · You have mod version `' + have + '`; this one updates it to `' + want + '`.',
});
let wc = { kinds: { tasks: true, decisions: true, voice: false, stt: false }, choice: 'quick', st: null, open: false, mode: 'welcome', step: 1, setup: null, pre: null, choices: { move: [], leave: [], tick: [], pick: {} }, all: false, err: '', note: '', busy: false, built: null, checks: null, since: 0, timer: null, restore: null, panelHidden: false };

// a pop-up heading written "Lead-in · details": the lead-in is the heading, the details the line under it
function wcHeadHtml(t) { const p = mpWarnParts(t); return '<h3 id="wcTitle">' + esc(p.lead || p.rest) + '</h3>' + (p.lead && p.rest ? '<p>' + mpWarnRest(p.rest) + '</p>' : ''); }
async function wcGet(url) { const r = await fetch(url); if (!r.ok) throw new Error('read'); return r.json(); }
async function wcPost(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
  let d = {};
  try { d = await r.json(); } catch (e) {}
  return { ok: r.ok, status: r.status, data: d };
}
async function wcLoad() { try { wc.st = await wcGet('/config/welcome-state'); } catch (e) {} if (typeof pgModeChanged === 'function') pgModeChanged(); }
function wcOff() { return !!(wc.st && wc.st.quickSwitch === false); }
function wcSave(patch) { return wcPost('/config/welcome-state', patch).then(r => { if (r.ok) { wc.st = Object.assign({}, wc.st || {}, r.data); if (typeof pgModeChanged === 'function') pgModeChanged(); } return r; }).catch(() => null); }
function wcBox() { return document.getElementById('wcBox'); }

// ---- opening and closing ----
async function wcInit() {
  await wcLoad();
  if (!wc.st || wc.st.seen || wc.open) return;
  if (wc.st.getStarted === 'waiting') return;                              // Get started comes first: the welcome waits until it is finished or skipped
  await wcOpen('welcome');                                                  // then always at step 1: what Quick Switch is, and the choice to use it
}
async function wcOpen(mode) {
  if (typeof snProvRefresh === 'function') snProvRefresh();
  await wcLoad();
  wc.open = true; wc.choice = 'quick'; wc.mode = mode || 'welcome'; wc.err = ''; wc.note = ''; wc.all = false; wc.built = null; wc.checks = null; wc.lockedAsk = null;
  if (mode === 'restore') { wc.restore = null; wcDraw(); wc.restore = await wcPost('/config/welcome/restore-preview', {}).then(r => r.data).catch(() => ({ none: true })); wcDraw(); return; }
  wc.choices = Object.assign({ move: [], leave: [], tick: [], pick: {}, onlyFirst: [] }, (wc.st && wc.st.choices) || {});
  wc.choices.pick = wc.choices.pick || {};
  if (mode === 'turnon') wc.step = 2;
  else if (mode === 'again') wc.step = 1;
  else wc.step = (wc.st && wc.st.seen && wc.st.step) || 1;          // not answered yet: step 1, always; a walk-through that was started carries on
  if (wc.step >= 3 && wc.st && wc.st.kinds) wc.kinds = Object.assign({}, wc.st.kinds);          // carrying on: the ticks the player chose, not re-guessed
  if (wc.step === WC_MOD && wcPath().indexOf(WC_MOD) < 0) wc.step = wcNextStep(2) || 2;          // left on the mod step, and the mod has been installed since: on to the step after it
  wcDraw();
  if (wc.step === 2) wcLoadKinds();
  else if (wc.step === WC_MOD) return;          // nothing to read: the mod step draws from the state just loaded
  else if (wc.step >= 3) wcResume();
}
// The four ticks: what SkyrimNet points at MultiProxy now decides the first run; after that the player's own ticks are remembered (the server works it out: welcome_state.starting_kinds)
async function wcLoadKinds() {
  try { const d = await wcGet('/config/welcome-kinds'); if (d && d.kinds) wc.kinds = Object.assign({}, d.kinds); } catch (e) {}
  wcDraw();
}
function wcSel() { return Object.assign({}, wc.choices, { kinds: wc.kinds }); }          // what the preview, the preset files and the save are built from: only the ticked kinds
function wcAny(k) { return !!wc.kinds[k]; }
const WC_MOD = 8;          // the step "Install the Skyrim mod" (2026-12-04): shown right after step 2, numbered 8 so the steps saved before it still mean the same
function wcModCurrent() { return !!(wc.st && wc.st.mod && wc.st.mod.current); }
function wcPath() {          // the steps this run really has, in order (a kind left off removes the steps that are only about it)
  const k = wc.kinds, p = [1, 2];
  if (!wcModCurrent()) p.push(WC_MOD);          // "Install the Skyrim mod", in every run, unless the game already reported this very version
  if (k.tasks || k.decisions) p.push(3, 4);
  if (k.tasks) p.push(5);
  if (k.tasks || k.decisions) p.push(6);
  if (k.voice || k.stt) p.push(7);
  return p;
}
function wcNextStep(n) { const p = wcPath(), i = p.indexOf(n); return i >= 0 && i + 1 < p.length ? p[i + 1] : null; }
function wcPrevStep(n) { const p = wcPath(), i = p.indexOf(n); return i > 0 ? p[i - 1] : 1; }
async function wcResume() {            // SkyrimNet is read again before carrying on; a change since the player looked sends them back to the review
  const want = wc.step, fp = (wc.st && wc.st.fingerprint) || '';
  wc.step = Math.min(want, 4);
  await wcReadSetup();
  if (wc.setup && wc.setup.status === 'found' && want >= 5 && fp && fp !== wc.setup.fingerprint) { wc.step = 4; wc.note = WC_WORDS.stale; await wcPreview(); wcSave({ step: 4, fingerprint: wc.setup.fingerprint }); wcDraw(); return; }
  if (wc.setup && wc.setup.status === 'found' && want >= 5) { wc.step = want; await wcEnterStep(want); }
  else if (want >= 5 && want === 7) { wc.step = 7; await wcEnterStep(7); }
}
function wcClose() { wc.open = false; wcStopWatch(); const b = wcBox(); if (b) { b.style.display = 'none'; b.innerHTML = ''; } }
function wcCloseWhere() { wcClose(); }          // closing (Escape only: a click outside does nothing, the director 2026-11-22) never answers step 1: nothing is marked seen
async function wcNotNow() { wcClose(); await wcSave({ seen: true, quickSwitch: false }); ovRepaint(); }
async function wcKeep() { return wcNotNow(); }
async function wcGo(n) { wc.step = n; wc.err = ''; wc.note = ''; wcSave({ step: n, seen: true }); await wcEnterStep(n); wcDraw(); }
async function wcEnterStep(n) {
  if (n === 2) await wcLoadKinds();
  if (n === 3 || n === 4) await wcReadSetup();
  if (n === 4) await wcPreview();
  if (n === 5) await wcBuild();
  if (n === 6) { if (!wc.pre) { await wcReadSetup(); await wcPreview(); } wcWatch(); }
  else wcStopWatch();
  if (n === 7) await wcLoadVoice();
}
async function wcLoadVoice() {          // the Voice tab's own state (its address and the voice that is set up), only when voice or speech was ticked
  if (typeof vcLoad === 'function' && typeof vcOv !== 'undefined' && !vcOv) { try { await vcLoad(); } catch (e) {} }
  wcDraw();
}
// ---- reading SkyrimNet (always fresh) ----
async function wcReadSetup() {
  wc.busy = true; wcDraw();
  try {
    const folder = (wc.st && wc.st.folder) || '';
    wc.setup = await wcGet('/config/welcome/setup' + (folder ? '?folder=' + encodeURIComponent(folder) : ''));
    if (wc.setup.status === 'found') wcSave({ fingerprint: wc.setup.fingerprint, folder: wc.setup.folder });
  } catch (e) { wc.setup = { status: 'unreadable', tasks: [], candidates: [] }; }
  wc.busy = false; wcDraw();
}
async function wcPreview() {
  const r = await wcPost('/config/welcome/preview', { folder: wc.setup && wc.setup.folder, choices: wcSel() });
  if (r.ok) wc.pre = r.data; else wc.err = r.data.detail || WC_WORDS.failed;
}
async function wcChooseFolder() {
  try {
    const d = await wcPost('/config/settings/pick-folder', { what: 'skyrimnet' });
    if (d.data && d.data.path) { await wcPost('/config/skyrimnet-folder', { path: d.data.path }); await wcSave({ folder: '' }); await wcReadSetup(); }
  } catch (e) {}
}
async function wcUseFolder(f) { await wcSave({ folder: f }); await wcReadSetup(); }
async function wcWithoutImport() { wcClose(); await wcSave({ seen: true, quickSwitch: true }); ovRepaint(); }
// ---- drawing ----
function wcRows(setup) {
  const rows = wc.kinds.tasks ? setup.tasks.slice() : [];
  if (setup.decisions && wc.kinds.decisions) rows.push(Object.assign({}, setup.decisions, { label: 'Decisions' }));
  return rows;
}
function wcProv(t) { return t.onMultiProxy ? WC_WORDS.multiproxy : [...new Set(t.models.map(m => m.providerName || '?'))].join(', ') || '-'; }
function wcStepsLine() { const p = wcPath(); return '<div class="wc-steps">' + esc(WC_WORDS.step(Math.max(1, p.indexOf(wc.step) + 1), p.length)) + '</div>'; }
function wcAllLink(n, shown) { return n <= shown ? '' : '<div class="wc-muted" style="margin-top:8px">' + (wc.all ? '' : '<button type="button" class="wc-sbtn" onclick="wcShowAll()">' + esc(WC_WORDS.showAll(n)) + '</button>') + '</div>'; }
function wcShowAll() { wc.all = true; wcDraw(); }
function wcDraw() {
  const box = wcBox();
  if (!box) return;
  if (!wc.open) { box.style.display = 'none'; box.innerHTML = ''; return; }
  let h;
  if (wc.mode === 'restore') h = wcRestoreHtml();
  else if (wc.step === 1) h = wcStep1();
  else if (wc.step === 2) h = wcStepKinds();
  else if (wc.step === WC_MOD) h = wcStepMod();
  else if (wc.setup && wc.setup.status && wc.setup.status !== 'found' && wc.step <= 4) h = wcProblem();
  else if (wc.step === 3) h = wcStep2();
  else if (wc.step === 4) h = wcStep3();
  else if (wc.step === 5) h = wcStep4();
  else if (wc.step === 6) h = wcStep5();
  else h = wcStepConnect();
  h = wcWrap(h);
  box.style.display = '';
  const keep = document.activeElement && box.contains(document.activeElement) ? document.activeElement.id : '';
  box.innerHTML = '<div class="wc-dialog wc-split" role="dialog" aria-modal="true" aria-labelledby="wcTitle" tabindex="-1" id="wcDialog" onkeydown="if(event.key===\'Escape\' && event.target.id !== \'qsQ\'){event.stopPropagation();wcCloseWhere();}">' + h + '</div>';
  if (keep) { const e = document.getElementById(keep); if (e) e.focus(); } else if (!box.dataset.focused) { const d = document.getElementById('wcDialog'); if (d) d.focus(); }
  box.dataset.focused = '1';
}
function wcWrap(h) {          // every step: the body scrolls inside the pop-up and the footer stays at the bottom (step 1 builds its own)
  if (h.indexOf('class="wc-body"') >= 0) return h;
  const i = h.lastIndexOf('<div class="wc-ft">');
  return i < 0 ? '<div class="wc-body">' + h + '</div>' : '<div class="wc-body">' + h.slice(0, i) + '</div>' + h.slice(i);
}
function wcStep1() {
  const W = WC_WORDS;
  const li = (a) => '<li><b>' + esc(a[0]) + ':</b> ' + esc(a[1]) + '</li>';
  return '<div class="wc-body">' + wcStepsLine() + '<h3 id="wcTitle">' + esc(W.welcomeTitle) + '</h3>' +
    '<h4>' + esc(W.whatsNew) + '</h4><ul class="wc-points">' + W.highlights.map(li).join('') + '</ul>' +
    '<div class="wc-hero"><h4>' + esc(W.introTitle) + '</h4><p>' + esc(W.introLine) + '</p><ul class="wc-points">' + W.points.map(li).join('') + '</ul></div>' +
    '<div class="wc-safe"><h4>' + esc(W.safeTitle) + '</h4><p>' + esc(W.safeText) + '</p><ul class="wc-points">' + W.safeList.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul><p>' + esc(W.safeEnd) + '</p></div></div>' +
    '<div class="wc-ft wc-ft1"><div class="wc-ask" id="wcAsk">' + esc(W.chooseQ) + '</div><div class="wc-pick" role="radiogroup" aria-labelledby="wcAsk">' +
    wcOpt('quick', W.optQuick, W.optQuickText) + wcOpt('classic', W.optClassic, W.optClassicText) + '</div>' +
    '<div class="wc-go"><button class="primary" id="wcSetUp" onclick="wcStep1Go()">' + esc(wc.choice === 'classic' ? W.done : W.next) + '</button></div></div>';
}
function wcOpt(id, title, text) {
  const on = wc.choice === id;
  return '<div class="wc-opt' + (on ? ' on' : '') + '" id="wcOpt_' + id + '" role="radio" aria-checked="' + on + '" aria-labelledby="wcOptT_' + id + '" aria-describedby="wcOptD_' + id + '" tabindex="' + (on ? '0' : '-1') + '" data-opt="' + id + '" ' +
    'onclick="wcChoose(\'' + id + '\')" onkeydown="wcOptKey(event, \'' + id + '\')"><h5 id="wcOptT_' + id + '">' + esc(title) + '</h5><p id="wcOptD_' + id + '">' + esc(text) + '</p></div>';
}
function wcChoose(id, focus) {          // changes the two cards and the button in place (no redraw, so the scrolled text above stays where it is)
  wc.choice = id;
  ['quick', 'classic'].forEach(k => { const e = document.getElementById('wcOpt_' + k); if (!e) return; e.classList.toggle('on', k === id); e.setAttribute('aria-checked', String(k === id)); e.setAttribute('tabindex', k === id ? '0' : '-1'); if (focus && k === id) e.focus(); });
  const b = document.getElementById('wcSetUp');
  if (b) b.textContent = id === 'classic' ? WC_WORDS.done : WC_WORDS.next;
}
function wcOptKey(e, id) {
  const other = id === 'quick' ? 'classic' : 'quick';
  if (e.key === 'ArrowRight' || e.key === 'ArrowDown' || e.key === 'ArrowLeft' || e.key === 'ArrowUp') { e.preventDefault(); wcChoose(other, true); }
  else if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); wcChoose(id, true); }
}
function wcStep1Go() { return wc.choice === 'classic' ? wcKeep() : wcGo(2); }
function wcStepKinds() {
  const W = WC_WORDS, none = !W.kinds.some(k => wc.kinds[k[0]]);
  const rows = W.kinds.map(k => '<div class="wc-kind' + (wc.kinds[k[0]] ? ' on' : '') + '" id="wcKind_' + k[0] + '" role="switch" aria-checked="' + !!wc.kinds[k[0]] + '" tabindex="0" onclick="wcTickKind(\'' + k[0] + '\')" ' +
    'onkeydown="if(event.key===\' \'||event.key===\'Enter\'){event.preventDefault();wcTickKind(\'' + k[0] + '\');}"><span class="wc-sw" aria-hidden="true"></span><span><b>' + esc(k[1]) + '</b><div class="wc-kd">' + esc(k[2]) + '</div></span></div>').join('');
  return wcStepsLine() + '<h3 id="wcTitle">' + esc(W.kindsTitle) + '</h3><p>' + esc(W.kindsText) + '</p><div class="wc-kinds">' + rows + '</div>' + (none ? '<div class="wc-muted" id="wcKindsNone">' + mpWarnText(W.kindsNone) + '</div>' : '') +
    '<div class="wc-ft"><div><button class="ghost" onclick="' + (wc.mode === 'turnon' ? 'wcClose()' : 'wcGo(1)') + '">' + esc(W.back) + '</button></div><div><button class="primary" id="wcKindsGo" onclick="wcKindsGo()"' + (none ? ' disabled' : '') + '>' + esc(W.next) + '</button></div></div>';
}
function wcTickKind(k) { wc.kinds[k] = !wc.kinds[k]; wcDraw(); const e = document.getElementById('wcKind_' + k); if (e) e.focus(); }
async function wcKindsGo() {
  if (!Object.keys(wc.kinds).some(k => wc.kinds[k])) return;
  await wcSave({ kinds: wc.kinds });          // remembered: the next run opens with these ticks
  wc.pre = null;          // a different set of kinds is a different review
  await wcGo(wcNextStep(2));
}
// "Install the Skyrim mod" (2026-12-04): where the mod file is, how to add it in Vortex or Mod Organizer 2, and a reserved warning line for an older mod. Next always works.
function wcStepMod() {
  const W = WC_WORDS, m = (wc.st && wc.st.mod) || {}, file = m.package ? String(m.package).split(/[\\/]/).pop() : 'SkyrimNetMultiProxy.zip';
  let card;
  if (m.package) card = '<div class="wc-file"><span class="wc-filepath" id="wcModPath" title="' + esc(m.package) + '">' + esc(m.package) + '</span>' +
    '<button type="button" class="wc-sbtn" onclick="wcModOpen()">' + esc(W.openFolder) + '</button><button type="button" class="wc-sbtn" onclick="wcModCopy(this)">' + esc(W.copyLocation) + '</button></div>';
  else card = /^https:[/][/]/.test(m.releaseUrl || '') ? '<div class="wc-file"><button type="button" class="wc-sbtn" onclick="window.open(\'' + mpJsq(m.releaseUrl) + '\', \'_blank\', \'noopener\')">' + esc(W.releasePage) + '</button></div>' : '';
  const warn = wc.modErr || (m.older ? W.modOlder(m.version, m.want) : '');
  return wcStepsLine() + '<h3 id="wcTitle">' + esc(W.modTitle) + '</h3><p>' + esc(W.modText) + '</p>' +
    (card ? wcBlock(W.modFile, card) : '') +
    '<div class="wc-two">' + wcBlock(W.modVortex, mpSteps(W.vortexSteps(file))) + wcBlock(W.modMo2, mpSteps(W.mo2Steps(file))) + '</div>' +
    '<div class="lm-warn ov-warnline wc-reserve" id="wcModWarn">' + (warn ? mpWarn(warn, { tag: 'span' }) : '') + '</div>' +          // the line keeps its space, so nothing moves when it shows
    '<div class="wc-ft"><div><button class="ghost" onclick="wcGo(wcPrevStep(WC_MOD))">' + esc(W.back) + '</button></div><div><button class="primary" id="wcModGo" onclick="wcModNext()">' + esc(W.next) + '</button></div></div>';
}
async function wcModOpen() {          // the Settings page's own route for this file: Explorer opens with the zip selected
  wc.modErr = '';
  try { const r = await wcPost('/config/settings/open-folder', { what: 'mod' }); if (!r.ok) wc.modErr = (r.data && r.data.detail) || WC_WORDS.failed; }
  catch (e) { wc.modErr = WC_WORDS.failed; }
  if (wc.modErr) wcDraw();
}
function wcModCopy(btn) {
  try { navigator.clipboard.writeText(((wc.st && wc.st.mod) || {}).package || ''); } catch (e) {}
  const o = btn.textContent; btn.textContent = WC_WORDS.copied; setTimeout(() => { btn.textContent = o; }, 1200);
}
async function wcModNext() { wc.modErr = ''; const n = wcNextStep(WC_MOD); if (n) await wcGo(n); else await wcFinish(false); }          // Next always works: the mod can be installed later          // Done = what "Keep my current setup" did; Continue = what "Set it up" did
function wcProblem() {
  const s = wc.setup;
  if (wc.busy && !s) return '<h3 id="wcTitle">' + esc(WC_WORDS.reading) + '</h3>';
  if (s.status === 'several') {
    return wcStepsLine() + wcHeadHtml(WC_WORDS.severalText) + wcCard('<table class="wc-table">' + s.candidates.map(c => '<tr><td>' + esc(c.folder) + '</td><td class="wc-r"><button type="button" class="wc-sbtn" onclick="wcUseFolder(' + "'" + esc(c.folder).replace(/\\/g, '\\\\') + "'" + ')">' + esc(WC_WORDS.useThis) + '</button></td></tr>').join('') + '</table>') +
      '<div class="wc-ft"><div><button class="ghost" onclick="wcClose()">' + esc(WC_WORDS.notNow) + '</button></div></div>';
  }
  if (s.status === 'unreadable') return wcStepsLine() + wcHeadHtml(WC_WORDS.unreadable) + '<div class="wc-ft"><div><button class="ghost" onclick="wcGo(1)">' + esc(WC_WORDS.back) + '</button></div><div><button class="ghost" onclick="wcClose()">' + esc(WC_WORDS.close) + '</button></div></div>';
  return '<h3 id="wcTitle">' + esc(WC_WORDS.notFoundTitle) + '</h3><p>' + esc(WC_WORDS.notFoundText) + '</p>' +
    '<div class="wc-ft"><div><button class="ghost" onclick="wcChooseFolder()">' + esc(WC_WORDS.chooseFolder) + '</button></div><div><button class="primary" onclick="wcWithoutImport()">' + esc(WC_WORDS.withoutImport) + '</button></div></div>';
}
function wcStep2() {
  const s = wc.setup;
  if (!s || wc.busy && !s.tasks) return '<h3 id="wcTitle">' + esc(WC_WORDS.reading) + '</h3>';
  const rows = wcRows(s), SHORT = 5, shown = wc.all ? rows : rows.slice(0, SHORT);
  const table = '<table class="wc-table"><tr>' + WC_WORDS.cols2.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr>' + shown.map(t =>
    '<tr><td class="wc-nw">' + ovDot(t.onMultiProxy ? 'ok' : 'off') + esc(t.label) + '</td><td>' + wcDash(wcProv(t)) + '</td><td>' + wcDash(t.models.map(m => m.name).join(', ')) + '</td></tr>').join('') + '</table>';
  return wcStepsLine() + '<h3 id="wcTitle">' + esc(WC_WORDS.foundTitle) + '</h3><div class="wc-legend"><span>' + ovDot('ok') + esc(WC_WORDS.legendOn) + '</span><span>' + ovDot('off') + esc(WC_WORDS.legendOff) + '</span></div>' +
    wcCard(table, wc.all) + wcAllLink(rows.length, SHORT) + '<div class="wc-muted">' + esc(WC_WORDS.elsewhere) + '</div>' +
    '<div class="wc-ft"><div><button class="ghost" onclick="wcGo(wcPrevStep(3))">' + esc(WC_WORDS.back) + '</button></div><div><button class="primary" onclick="wcGo(4)">' + esc(WC_WORDS.next) + '</button></div></div>';
}
function wcHandledBy(r) {          // "Claude · claude-sonnet-5-5 +1 backup": the same facts, quieter punctuation (a muted dot, a muted backup count)
  const m = r.multiproxyNow;
  return m ? esc(m.service) + ' <span class="wc-dim" aria-hidden="true">\u00b7</span><span class="wc-sr">: </span> ' + esc(m.model) + (m.backups ? ' <span class="wc-dim">+' + m.backups + ' backup' + (m.backups === 1 ? '' : 's') + '</span>' : '') : wcDash('');
}
function wcCard(table, scroll) { return '<div class="wc-tcard' + (scroll ? ' wc-scroll' : '') + '">' + table + '</div>'; }          // a table in its own faint card (the scrolling one keeps its sticky column names)
function wcBlock(title, inner) { return '<div class="wc-blk"><h4>' + esc(title) + '</h4>' + inner + '</div>'; }
function wcDash(v) { return v && v !== '-' ? esc(v) : '<span class="wc-dim" aria-hidden="true">' + WC_WORDS.dash + '</span><span class="wc-sr">' + esc(WC_WORDS.none) + '</span>'; }          // an empty cell is a muted dash, never a blank
function wcSection(title, n, note, table) {          // a recessed card: the title, the count as a small pill, the one-line explanation, then the table
  return '<div class="wc-sec"><h3 class="wc-sh">' + esc(title) + ' <span class="wc-pill">' + n + '<span class="wc-sr">' + esc(WC_WORDS.taskWord(n)) + '</span></span></h3><p class="wc-sub">' + esc(note) + '</p>' + table + '</div>';
}
function wcPresetId(file) { return file.replace(/\.yaml$/, '').replace(/[^A-Za-z0-9_-]/g, '-'); }          // the name SkyrimNet lists an imported file under
function wcInTable(r) { return r.action === 'move' || r.action === 'name' || r.action === 'leave' || (r.action === 'keep' && !!r.edit); }          // a row with a tick box: the preset would change SkyrimNet's list
// What has to be said before saving, one line each. Only a ticked row changes; a task with no list of its own also changes with Dialogue, ticked or not.
function wcWarns(r) {
  const W = WC_WORDS, out = [], names = r.skyrimnet.models;
  if (r.approved && r.edit === 'whole') out.push(W.warnWhole(names));
  if (r.approved && r.edit === 'combine') out.push(W.warnCombine(names));
  if (r.approved && r.lost && r.lost.length) out.push(W.warnLost(r.lost));
  if (r.approved && r.edit === 'partial' && r.mpEntries && new Set(r.mpEntries).size > 1) {
    const kept = r.action === 'keep' && r.multiproxyNow, a = kept ? r.multiproxyNow.model : r.after.first, n = kept ? r.multiproxyNow.backups : r.after.backups;
    out.push(W.warnSame(r.mpEntries, '`' + a + '`' + (n ? ' (with' + W.backups(n).replace('+', '') + ')' : '')));
  }
  if (r.followers && r.followers.length) out.push(W.warnFollowers(r.followers));
  if (r.followsDefault) out.push(W.warnFollows);
  return out;
}
function wcWarnHtml(lines) { return lines.map(l => mpWarn(l, { cls: 'lm-warn ov-warnline wc-warn' })).join(''); }
function wcAfterText(r) {
  if (r.edit && !r.approved) return r.followsDefault ? '' : esc(WC_WORDS.afterLeave);          // (unticked; a follower's warning says what happens instead)
  if (r.action === 'keep' && r.edit) { const m = r.multiproxyNow; return esc(WC_WORDS.afterKeep(m.model + ' (' + m.service + ')' + WC_WORDS.backups(m.backups))); }
  if (r.action === 'move' && r.after.partial) {          // a rotation with other providers in it: MultiProxy answers only its own place(s) in it
    const ord = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth'], at = r.after.partial.map(n => ord[n - 1] || ('number ' + n));
    return esc(WC_WORDS.afterPartial(at, r.after.first + (r.after.service ? ' (' + r.after.service + ')' : '') + (r.after.backups ? ' + ' + r.after.backups + ' more' : '')));
  }
  if (r.action === 'move') return esc(r.after.how === 'turns' ? WC_WORDS.afterTurns(r.after.first, r.after.ais.length) : WC_WORDS.afterMove(r.after.first + (r.after.service ? ' (' + r.after.service + ')' : '')));
  if (r.action === 'name') return esc(WC_WORDS.afterName(r.sends));
  if (r.action === 'already') return esc(WC_WORDS.afterAlready);
  if (r.action === 'leave') return esc(WC_WORDS.afterLeave);
  return mpWarnSoft(r.reason);
}
// The "In SkyrimNet" cell: a list of two or more models says how many and how SkyrimNet picks them (the names are its hover); a mixed list keeps its names.
function wcSnModels(r) {
  const m = r.skyrimnet.models;
  if (m.length > 1 && !(r.after && r.after.partial) && !r.partial) return '<span title="' + esc(m.join(', ')) + '">' + esc(r.skyrimnet.rotation === 'random' ? WC_WORDS.modelsRandom(m.length) : WC_WORDS.modelsTurns(m.length)) + '</span>';
  return m.map(x => esc(x)).join('<br>') + (r.skyrimnet.rotation ? '<br><span class="wc-muted">' + esc(WC_WORDS.alternates.trim()) + '</span>' : '');
}
// The "After" cell of a take-turns list that can be kept whole: keep the list (the start) or use only the first.
function wcTurnsChoice(r) {
  const only = !!r.turns.only, seg = (v, words) => '<button type="button" class="' + (only === v ? 'on' : '') + '" aria-pressed="' + (only === v) + '" onclick="wcOnlyFirst(\'' + mpJsq(r.key) + '\', ' + v + ')">' + esc(words) + '</button>';
  return '<span class="qs-seg" role="group" aria-label="' + esc(r.label) + '">' + seg(false, WC_WORDS.keepTurns(r.turns.count)) + seg(true, WC_WORDS.onlyFirst) + '</span>';
}
function wcOnlyFirst(key, only) {
  const list = wc.choices.onlyFirst || (wc.choices.onlyFirst = []), i = list.indexOf(key);
  if (only && i < 0) list.push(key);
  if (!only && i >= 0) list.splice(i, 1);
  wcSave({ choices: wc.choices });
  wcPreview().then(wcDraw);
}
function wcDrop(list, key) { const i = list.indexOf(key); if (i >= 0) list.splice(i, 1); }
function wcTick(key, on) {            // ticked: the preset changes this task's list by the review's rules; unticked: it is left as it is
  const c = wc.choices, tick = c.tick || (c.tick = []);
  wcDrop(c.leave, key); wcDrop(tick, key);
  if (on) tick.push(key); else { wcDrop(c.move, key); c.leave.push(key); }
  wcSave({ choices: c });
  wcPreview().then(wcDraw);
}
function wcNothing(p) { return !!(wc.kinds.tasks && p && p.rows.some(r => r.action === 'already') && !p.rows.some(wcInTable)); }          // every ticked task already points at MultiProxy: nothing to save, nothing to import
function wcStep3() {
  const p = wc.pre;
  if (!p) return wcStepsLine() + '<h3 id="wcTitle">' + esc(WC_WORDS.reviewTitle) + '</h3><div class="wc-muted">' + esc(WC_WORDS.reading) + '</div>';
  const tickable = p.rows.filter(wcInTable), alreadyN = p.rows.filter(r => r.action === 'already').length, nothing = wcNothing(p), routed = p.rows.filter(r => r.action === 'keep' && !r.edit), SHORT = 5;
  const shown = wc.all ? tickable : tickable.filter((r, i) => i < SHORT || wcWarns(r).length);          // a row with something to say is never behind "Show all"
  let h = wcStepsLine() + '<h3 id="wcTitle">' + esc(WC_WORDS.reviewTitle) + '</h3>' + (tickable.length ? '<p>' + esc(WC_WORDS.reviewText) + '</p>' : '');
  if (wc.note) h += mpWarn(wc.note, { cls: 'lm-warn ov-warnline' });
  if (wc.err) h += mpWarn(wc.err, { cls: 'lm-warn ov-warnline' });
  const table = !tickable.length ? '' : '<table class="wc-table"><tr><th></th>' + WC_WORDS.cols3.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr>' + shown.map(r => {
    const box = '<input type="checkbox" aria-label="' + esc(r.label) + '" ' + (r.approved ? 'checked ' : '') + 'onchange="wcTick(\'' + mpJsq(r.key) + '\', this.checked)">';
    return '<tr><td>' + box + '</td><td class="wc-nw">' + esc(r.label) + (r.isNew ? ' <span class="wc-muted">(new)</span>' : '') + '</td><td>' + wcSnModels(r) + '</td><td>' + (r.turns && r.action === 'move' ? wcTurnsChoice(r) : wcAfterText(r)) + wcWarnHtml(wcWarns(r)) + '</td></tr>';
  }).join('') + '</table>';
  h += (table ? wcCard(table, wc.all) : '') + (shown.length < tickable.length ? wcAllLink(tickable.length, SHORT) : '');
  if (alreadyN && tickable.length) h += '<div class="wc-muted" id="wcAlreadyLeft">' + esc(WC_WORDS.alreadyLeft(alreadyN)) + '</div>';
  if (nothing) h += '<p id="wcNothing">' + esc(WC_WORDS.nothingToChange) + '</p>';
  if (routed.length) {          // tasks MultiProxy already has its own choice for: nothing to tick, so they are listed apart (Save never touches them)
    h += wcSection(WC_WORDS.routed, routed.length, WC_WORDS.routedNote, '<table class="wc-table"><tr>' + WC_WORDS.routedCols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr>' +
      routed.map(r => '<tr><td class="wc-nw">' + esc(r.label) + (r.isNew ? ' <span class="wc-muted">(new)</span>' : '') + '</td><td>' + wcHandledBy(r) + (r.setInRouting ? ' <span class="wc-muted">\u00b7 ' + esc(WC_WORDS.inRouting) + '</span>' : '') + '</td></tr>').join('') + '</table>');
  }
  if (p.stays.length) {
    h += wcSection(WC_WORDS.stays, p.stays.length, WC_WORDS.staysNote, '<table class="wc-table"><tr>' + WC_WORDS.staysCols.map(c => '<th>' + esc(c) + '</th>').join('') + '</tr>' + p.stays.map(s => {
      const picked = wc.choices.pick[s.key];
      return '<tr><td class="wc-nw">' + esc(s.label) + '</td><td>' + wcDash(s.provider) + '</td><td class="wc-soft">' + mpWarnSoft(s.reason) + (s.followsDefault ? wcWarnHtml([WC_WORDS.warnFollows]) : '') + '</td><td class="wc-r"><button type="button" class="wc-sbtn" onclick="wcFixOpen(\'' + mpJsq(s.key) + '\')">' + esc(WC_WORDS.chooseHere) + '</button></td></tr>' +
        (qs.open && qs.open.key === 'w:' + s.key ? qsPickRow(4, { label: s.label }) : '');
    }).join('') + '</table>');
  }
  if (p.decisions) h += '<div class="wc-muted">' + esc(p.decisions.reason) + '</div>';          // Decisions keep their own provider: its model name comes from SkyrimNet's file (see the handoff)
  const ask = wc.lockedAsk && wc.lockedAsk.of === JSON.stringify(wcSel()) ? wc.lockedAsk.words : '';          // (a changed tick asks again)
  const buttons = ask ? '<button class="ghost" id="wcKeepLocked" onclick="wcSaveChoices(\'keep\')"' + (wc.busy ? ' disabled' : '') + '>' + esc(WC_WORDS.keepThem) + '</button><button class="primary" id="wcReplaceLocked" onclick="wcSaveChoices(\'replace\')"' + (wc.busy ? ' disabled' : '') + '>' + esc(WC_WORDS.replaceThem) + '</button>'
    : '<button class="primary" id="wcSave" onclick="wcSaveChoices()"' + (wc.busy ? ' disabled' : '') + '>' + esc(wc.kinds.tasks && !nothing ? WC_WORDS.save : WC_WORDS.saveNone) + '</button>';
  if (ask) h += '<div class="lm-warn ov-warnline" id="wcLockedAsk">' + mpWarnBody(ask) + '</div>';
  return h + '<div class="wc-ft"><div><button class="ghost" onclick="wcGo(3)">' + esc(WC_WORDS.back) + '</button></div><div>' + buttons + '</div></div>';
}
// "Choose a service here...": the Quick switch card's own picker, for a task that stays in SkyrimNet
function wcFixOpen(task) {
  qs.open = { key: 'w:' + task, ri: -1, which: 'service', q: '', hl: 0, head: WC_WORDS.chooseHere };
  delete qs.prep['w:' + task];
  wcDraw();
  qsEnsureOptions(task);
  setTimeout(() => { const e = document.getElementById('qsQ'); if (e) e.focus(); }, 0);
}
function wcPick(i) {
  const o = qs.open, it = qs.items[i];
  if (!o || !it) return;
  const task = o.key.slice(2);
  if (o.which === 'service') { qs.prep[o.key] = it.id; qs.open = { key: o.key, ri: -1, which: 'model', q: '', hl: 0, head: o.head }; wcDraw(); setTimeout(() => { const e = document.getElementById('qsQ'); if (e) e.focus(); }, 0); return; }
  wc.choices.pick[task] = it.id;
  wcDrop(wc.choices.leave, task);          // choosing a model here ticks the task
  qs.open = null;
  wcSave({ choices: wc.choices });
  wcPreview().then(wcDraw);
}
// ---- saving: first the routes in MultiProxy, then the two files ----
async function wcSaveChoices(locked) {          // `locked`: "keep" or "replace", the answer about tasks set in Routing
  if (wc.busy) return;
  if (!wc.kinds.tasks) { await wcSave({ quickSwitch: true, seen: true }); await wcGo(wcNextStep(4)); return; }
  if (wcNothing(wc.pre)) { await wcSave({ quickSwitch: true, seen: true }); await wcGo(wcNextStep(5) || wcNextStep(4)); return; }          // nothing changes: no save, no import step          // nothing of the tasks to save: on to the next step
  wc.busy = true; wc.err = ''; wc.note = ''; wcDraw();
  try {
    const stamp = (await wcGet('/config/task-choices')).stamp;
    const r = await wcPost('/config/welcome/apply', { folder: wc.setup.folder, fingerprint: wc.setup.fingerprint, selection: locked ? Object.assign(wcSel(), { locked: locked }) : wcSel(), stamp: stamp });
    if (r.ok && r.data.stale) { wc.setup = r.data.setup; wc.pre = r.data.preview; wc.note = WC_WORDS.stale; wcSave({ fingerprint: wc.setup.fingerprint }); }
    else if (r.ok) { wc.busy = false; await wcSave({ quickSwitch: true, seen: true }); if (typeof qsLoad === 'function') await qsLoad(); wc.since = Date.now() / 1000; wcSave({ savedAt: wc.since }); await wcGo(5); return; }
    else if (r.status === 409) { wc.note = r.data.detail || WC_WORDS.stale; await wcPreview(); }
    else if (r.data.code === 'locked' && !locked) wc.lockedAsk = { words: r.data.detail, of: JSON.stringify(wcSel()) };          // nothing was changed: ask, with the two buttons
    else wc.err = r.data.detail || WC_WORDS.failed;
  } catch (e) { wc.err = WC_WORDS.failed; }
  wc.busy = false; wcDraw();
}
async function wcBuild() {
  wc.built = null; wc.err = '';
  await wcReadSetup();
  const s = wc.setup;
  if (!s || s.status !== 'found') return;
  if (s.importButton === false) { wc.built = { noImport: true }; return; }
  if (s.connected && !s.connected.chat.found) { wc.built = { missing: s.connected.missing, address: ((s.connected.missing[0] || '').match(/http\S+?chat\/completions/) || [''])[0] }; return; }
  const r = await wcPost('/config/welcome/build', { folder: s.folder, selection: wcSel() });
  wc.built = r.ok ? r.data : { error: r.data.detail || WC_WORDS.failed };
}
function wcStep4() {
  const b = wc.built;
  let h = wcStepsLine() + '<h3 id="wcTitle">' + esc(WC_WORDS.importTitle) + '</h3>';
  if (!b) return h + '<div class="wc-muted">' + esc(WC_WORDS.reading) + '</div>';
  if (b.noImport) return h + mpWarn(WC_WORDS.noImport, { cls: 'lm-warn ov-warnline' }) + '<div class="wc-ft"><div></div><div><button class="primary" onclick="wcFinish(false)">' + esc(WC_WORDS.done) + '</button></div></div>';
  if (b.error) return h + mpWarn(String(b.error).indexOf(' · ') > 0 ? b.error : WC_WORDS.buildFailedLead + ' · ' + b.error, { cls: 'lm-warn ov-warnline' }) + '<p>' + esc(WC_WORDS.buildFailed) + '</p><div class="wc-ft"><div><button class="ghost" onclick="wcGo(4)">' + esc(WC_WORDS.back) + '</button></div><div><button class="primary" onclick="wcFinish(false)">' + esc(WC_WORDS.close) + '</button></div></div>';
  if (b.missing) return h + mpWarn(WC_WORDS.createFirst, { cls: 'lm-warn ov-warnline' }) + mpSteps(b.missing.map(l => mpWarnSoft(l).replace(/https?:\/\/[^\s&<]+/g, u => mpPill(u)))) +
    '<div class="wc-ft"><div><button class="ghost" onclick="wcGo(4)">' + esc(WC_WORDS.back) + '</button></div><div><button class="primary" onclick="wcGo(5)">' + esc(WC_WORDS.added) + '</button></div></div>';
  const item = (f, words) => '<li><code>' + esc(f) + '</code>: ' + esc(words) + '</li>';
  const files = item('MultiProxy.yaml', WC_WORDS.fileMain) + (b.backup ? item(b.backup, b.backupIsCurrent === false ? WC_WORDS.fileEarlier : WC_WORDS.fileBefore) : '') + (b.original ? item(b.original, WC_WORDS.fileOriginal) : '');
  return h + '<p>' + esc(b.backup && !b.original && b.backupIsCurrent !== false ? WC_WORDS.saved : WC_WORDS.savedOther) + '</p><div class="wc-path">' + mpChip('wcPath', b.folder) + '</div>' +
    '<ul class="wc-points">' + files + '</ul>' + (b.backup ? '' : wcWarnHtml([WC_WORDS.noBackup])) +
    mpSteps(WC_WORDS.steps) + '<p class="wc-muted">' + esc(WC_WORDS.goBackLead) + '</p><ul class="wc-points wc-muted">' + (b.backup ? WC_WORDS.goBack(b.backup) : WC_WORDS.goBackNone).map(x => '<li>' + x + '</li>').join('') + '</ul>' +          // (the lines carry their own bold and code; the file name in them is escaped)
    '<div class="wc-ft"><div><button class="ghost" onclick="wcGo(4)">' + esc(WC_WORDS.back) + '</button></div><div><button class="primary" onclick="wcGo(6)">' + esc(WC_WORDS.doneIt) + '</button></div></div>';
}
async function wcFinish(openQs) { wcClose(); await wcSave({ seen: true, quickSwitch: true }); ovRepaint(); if (openQs && typeof showMainTab === 'function') showMainTab('qswitch'); }
// ---- step 5: it only says what was measured, and only while this step is open ----
function wcWatch() { wcStopWatch(); wcPoll(); wc.timer = setInterval(wcPoll, 4000); }
function wcStopWatch() { if (wc.timer) { clearInterval(wc.timer); wc.timer = null; } }
async function wcPoll() {
  if (!wc.open || wc.step !== 6 || !wc.pre) return;
  const keys = (wc.pre.approved || []).slice(0, 64);
  const r = await wcPost('/config/welcome-checks', { keys: keys, decisions: !!wc.kinds.decisions, since: (wc.st && wc.st.savedAt) || wc.since || 0 }).catch(() => null);
  if (r && r.ok) { wc.checks = r.data; wcDraw(); }
}
function wcStatus(c) {
  if (!c || !c.arrival) return { t: WC_WORDS.notSeen, own: false };
  if (!c.isMultiproxy) return { t: WC_WORDS.usesOwn(c.arrival), own: true };
  return { t: c.answered ? WC_WORDS.answered(c.answeredBy) : WC_WORDS.answering, own: false, good: !!c.answered };
}
// Tasks that reached MultiProxy with SkyrimNet's own model: how to hand each one over, with the exact name to type for it (it copies when clicked).
function wcFixOwn(own) {
  if (!own.length) return '';
  let words = own.length === 1 ? WC_WORDS.fixOwn : WC_WORDS.fixOwnMany;
  if (typeof snName === 'function' && snProv && snProv.name) words = words.replace('pick MultiProxy', () => 'pick ' + snName());
  return '<div class="wc-muted">' + mpWarnText(words) + '</div><ul class="wc-points">' + own.map(x => '<li>' + (own.length === 1 ? '' : esc(x.task) + ': ') + mpPill(x.name) + '</li>').join('') + '</ul>';
}
function wcStep5() {
  const keys = wc.pre ? wc.pre.approved : [], labels = {};
  (wc.pre ? wc.pre.rows : []).forEach(r => { labels[r.key] = r.label; });
  const c = wc.checks || {};
  const stat = keys.map(k => Object.assign({ k: k }, wcStatus(c[k])));
  if (wc.kinds.decisions) { labels._decisions = WC_WORDS.decisionsRow; stat.push({ k: '_decisions', t: c._decisions && c._decisions.reached ? WC_WORDS.reached : WC_WORDS.notSeen, own: false, good: !!(c._decisions && c._decisions.reached) }); }          // Quick decisions: has one reached MultiProxy since the setup was saved?
  const none = stat.every(x => x.t === WC_WORDS.notSeen);
  return wcStepsLine() + '<h3 id="wcTitle">' + esc(WC_WORDS.checkTitle) + '</h3><p>' + esc(WC_WORDS.checkText) + '</p>' + (none ? '<div class="wc-muted">' + esc(WC_WORDS.waiting) + '</div>' : '') +
    wcCard('<table class="wc-table"><tr>' + WC_WORDS.checkCols.map(x => '<th>' + esc(x) + '</th>').join('') + '</tr>' + stat.map(x => '<tr><td>' + esc(labels[x.k] || x.k) + '</td><td class="wc-nw">' + ovDot(x.own ? 'warn' : (x.good ? 'ok' : 'off')) + mpWarnSoft(x.t) + '</td></tr>').join('') + '</table>', true) +
    wcFixOwn(stat.filter(x => x.own).map(x => ({ task: labels[x.k] || x.k, name: (c[x.k] || {}).name || ('multiproxy/' + x.k) }))) +
    '<div class="wc-ft"><div><button class="ghost" onclick="wcAfterCheck(false)">' + esc(WC_WORDS.skip) + '</button></div><div><button class="primary" onclick="wcAfterCheck(true)">' + esc(wcCheckButton()) + '</button></div></div>';
}
// The solid button on the check step says where it really goes: the voice and speech setup (step 7) when that was ticked, else Quick Switch itself (this step is then the last).
function wcCheckButton() {
  const v = wcAny('voice'), s = wcAny('stt');
  return v && s ? WC_WORDS.setUpBoth : (v ? WC_WORDS.setUpVoice : (s ? WC_WORDS.setUpStt : WC_WORDS.openQs));
}
// Step 7, only when Voice or Speech to text was ticked: the Voice tab's own "how to connect" steps and addresses (voice_ui.py), nothing new written
function wcStepConnect() {
  const W = WC_WORDS;
  let h = wcStepsLine() + '<h3 id="wcTitle">' + esc(W.connectTitle) + '</h3>';
  const ready = typeof vcOv !== 'undefined' && vcOv && typeof vcSnSteps === 'function';
  if (!ready) return h + '<div class="wc-muted">' + esc(W.reading) + '</div>' + wcConnectFoot();
  if (wc.kinds.voice) {
    let steps = [];
    try { steps = vcSnSteps(vcInfo(vcShownKey()), 'the address above', true); } catch (e) { steps = vcSnSteps(null, 'the address above', true); }
    h += wcBlock(W.connectVoice, '<div class="wc-addr">' + mpChip('wcVcAddr', vcOv.address) + '</div>' + mpSteps(steps));
  }
  if (wc.kinds.stt) h += wcBlock(W.connectStt, '<div class="wc-addr">' + mpChip('wcSttAddr', (vcOv.stt && vcOv.stt.address) || '') + '</div>' + mpSteps(VC_STT_STEPS));
  return h + wcConnectFoot();
}
function wcConnectFoot() {
  const p = wcPrevStep(7);
  return '<div class="wc-ft"><div><button class="ghost" onclick="wcGo(' + p + ')">' + esc(WC_WORDS.back) + '</button></div><div><button class="ghost" onclick="wcFinish(true)">' + esc(WC_WORDS.openQs) + '</button> <button class="primary" onclick="wcFinish(false)">' + esc(WC_WORDS.done) + '</button></div></div>';
}
async function wcAfterCheck(openQs) {          // leaving the check: on to the voice and speech steps when they were ticked (the setup is still waiting, so Skip goes there too), else the setup ends here
  if (wcAny('voice') || wcAny('stt')) { await wcGo(7); return; }
  return wcFinish(openQs);
}
// ---- Settings: Restore setup (R2-8). Classic is not a restore. ----
function wcRestoreHtml() {
  const r = wc.restore;
  let h = '<h3 id="wcTitle">' + esc(WC_WORDS.restoreTitle) + '</h3>';
  if (!r) return h + '<div class="wc-muted">' + esc(WC_WORDS.reading) + '</div>';
  h += '<p>' + esc(WC_WORDS.restoreOne) + '</p>';
  if (r.none) h += '<div class="wc-muted">' + esc(WC_WORDS.restoreNone) + '</div>';
  else if (!r.rows.length && !r.everythingElse) h += '<div class="wc-muted">' + esc(WC_WORDS.nothingChanges) + '</div>';
  else {
    h += wcCard('<table class="wc-table"><tr>' + WC_WORDS.restoreCols.map(x => '<th>' + esc(x) + '</th>').join('') + '</tr>' + r.rows.map(x => '<tr><td>' + esc(x.label) + '</td><td>' + wcDash(x.now.join(', ')) + '</td><td>' + wcDash(x.then.join(', ')) + '</td></tr>').join('') + '</table>', true);
    if (r.everythingElse) h += '<div class="wc-muted">' + esc(WC_WORDS.restoreEE) + '</div>';
    h += '<div class="wc-ft"><div><button class="primary" onclick="wcRestoreNow()">' + esc(WC_WORDS.restoreBtn) + '</button></div></div>';
  }
  const back = wc.st && wc.st.backupFile;
  h += '<p>' + (back ? WC_WORDS.restoreTwo(back) : esc(WC_WORDS.restoreTwoNone)) + '</p>';          // (restoreTwo carries the file name as code, escaped)
  if (wc.st && wc.st.presetFiles && wc.st.presetFiles.length) h += '<div class="wc-path">' + mpChip('wcPath', wc.st.presetFolder) + '</div>';
  h += '<p class="wc-muted">' + esc(WC_WORDS.restoreClassic) + '</p><div class="wc-ft"><div></div><div><button class="ghost" onclick="wcClose()">' + esc(WC_WORDS.close) + '</button></div></div>';
  return h;
}
async function wcRestoreNow() {
  const stamp = (await wcGet('/config/task-choices')).stamp;
  const r = await wcPost('/config/welcome/restore', { stamp: stamp });
  if (r.ok) { wcClose(); if (typeof qsLoad === 'function') await qsLoad(); ovRepaint(); }
  else { wc.restore = Object.assign({}, wc.restore, { note: r.data.detail }); wcDraw(); }
}
// ---- the Quick switch tab when Quick switch is off ----
function wcPanel() {
  return '<div class="mp-card wc-qs-off"><b>' + esc(WC_WORDS.offTitle) + '</b> ' + esc(WC_WORDS.offTitleMore) + '<div class="lm-muted">' + esc(WC_WORDS.offText) + ' <span class="hp-how"><button type="button" class="ghost" onclick="openHelp(\'quick-switch\')">How do I set this up?</button></span></div>' +
    (wc.panelHidden ? '' : '<div class="wc-act"><button class="primary" onclick="wcOpen(\'turnon\')">' + esc(WC_WORDS.turnOn) + '</button><button class="ghost" onclick="wcPanelNotNow()">' + esc(WC_WORDS.notNow) + '</button></div>') + '</div>';
}
function wcPanelNotNow() { wc.panelHidden = true; ovRepaint(); }
setTimeout(wcLoad, 100);          // (whether Quick Switch is on, for the tabs that ask)
setTimeout(wcInit, 1200);
"""
