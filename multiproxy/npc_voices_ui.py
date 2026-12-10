"""The NPC voices card on the Voice tab (5.1): Make voices (On local device | On other devices | In cloud), Automatic voices, Custom voice, Voices made (design/mockup-npc-voices-made.html, Version 2) and their
dialogs. Rows are always tied to the NPC's SkyrimNet id, never the name (two NPCs can share one), and a question that names an NPC shows the game ID beside it.
Plain strings spliced into multiproxy.py's page like ready_voices_ui.py; it draws under the streaming voice card (voice_ui.py calls `nvCard()`).

Data: GET /config/voice/automatic and /config/voice/automatic/made (automatic_voices_wiring.py), GET /config/npc-voices/state (npc_voices_card.py), and Custom voice's /config/custom-voice/* (custom_voice.py).
Rules kept here (the director's, 2026-12-05): the cloud choice reads **In cloud**, never a maker's name, and is switched off until a cloud provider is set up and checked in Providers; each
local choice is switched off while it can't make a voice (why shows on hover or keyboard focus, 2026-12-07); no hint under the choice; nothing about waiting for the graphics card; every line that can come and go keeps its space, so nothing below it moves; **By game voice** and the
batch's Pause/Cancel belong to the game voices item and are left out until it lands. The logic that needs no screen is plain functions (`nvStatus`, `nvWhere`, `nvFirstFor`, `nvRaceText`)
so a test can run them under Node.
"""

CSS = r"""
  /* NPC voices (npc_voices_ui.py) -- nv-* classes; the card shell is the Voice tab's (.vc-c), the switch is Settings' .st-seg, the dots are .op-dot, the dialogs are .op-modal + .vc-dialog */
  .nv-top { display:flex; align-items:center; gap:10px; flex-wrap:wrap }
  .nv-top b { font-weight:600 }
  .nv-cloud { display:inline-flex; align-items:center; gap:6px; cursor:pointer; font-size:0.88rem }
  .nv-cloud.hide { visibility:hidden }          /* its space is kept, so nothing moves */
  .nv-top .st-seg { overflow:visible }          /* so the hover on a greyed choice is not cut off */
  .nv-top .st-seg > button:first-child { border-radius:5px 0 0 5px } .nv-top .st-seg > button:last-child { border-radius:0 5px 5px 0 }
  .nv-tip { position:relative; display:inline-flex }
  .nv-tip > button { opacity:.45; pointer-events:none }          /* (the wrapper takes the pointer) */
  .nv-top .st-seg > .nv-tip + button, .nv-top .st-seg > button + .nv-tip > button, .nv-top .st-seg > .nv-tip + .nv-tip > button { border-left:1px solid var(--line) }
  .nv-top .st-seg > .nv-tip > button { border-radius:0 }
  .nv-top .st-seg > .nv-tip:first-child > button { border-radius:5px 0 0 5px } .nv-top .st-seg > .nv-tip:last-child > button { border-radius:0 5px 5px 0 }
  .nv-tip { cursor:not-allowed }
  .nv-tip:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .nv-tip:hover::after, .nv-tip:focus-visible::after { content:attr(data-tip); position:absolute; left:0; top:100%; margin-top:6px; z-index:20; width:max-content; max-width:300px; padding:6px 10px; border-radius:6px; background:var(--panel); border:1px solid var(--line2, var(--line)); color:var(--text); font-size:0.8rem; line-height:1.45; box-shadow:0 6px 18px rgba(0,0,0,0.35) }
  .nv-auto { display:inline-flex; align-items:center; gap:10px; margin-left:auto }          /* Automatic voices: at the right end of the Make voices line */
  .nv-hov { position:relative; display:inline-flex }
  .nv-top .st-seg > .nv-hov + .nv-hov > button { border-left:1px solid var(--line) }
  .nv-top .st-seg > .nv-hov > button { border-radius:0 }
  .nv-top .st-seg > .nv-hov:first-child > button { border-radius:5px 0 0 5px } .nv-top .st-seg > .nv-hov:last-child > button { border-radius:0 5px 5px 0 }
  .nv-hov:hover::after, .nv-hov:has(:focus-visible)::after { content:attr(data-tip); position:absolute; right:0; top:100%; margin-top:6px; z-index:20; width:max-content; max-width:min(300px, 70vw); padding:6px 10px; border-radius:6px; background:var(--panel); border:1px solid var(--line2, var(--line)); color:var(--text); font-size:0.8rem; line-height:1.45; font-weight:400; text-align:left; pointer-events:none; box-shadow:0 6px 18px rgba(0,0,0,0.35) }
  .nm-push { flex:1 }
  .nv-tabs { display:flex; gap:4px; border-bottom:1px solid var(--line); margin:8px 0 12px }
  .nv-tabs button { background:none; border:0; border-bottom:2px solid transparent; border-radius:0; padding:7px 14px; color:var(--muted); cursor:pointer; font-size:0.9rem }
  .nv-tabs button.on { color:var(--text); border-bottom-color:var(--accent) }
  .nv-opt { display:flex; gap:10px; align-items:flex-start; border:1px solid var(--line); border-radius:8px; padding:9px 12px; margin-top:8px; cursor:pointer; background:color-mix(in srgb, var(--text) 3%, var(--panel)) }
  .nv-opt.on { border-color:var(--accent) }
  .nv-opt .nv-rad { width:14px; height:14px; border-radius:50%; border:2px solid var(--muted); margin-top:4px; flex:none; box-sizing:border-box }
  .nv-opt.on .nv-rad { border-color:var(--accent); background:radial-gradient(var(--accent) 45%, transparent 50%) }
  .nv-opt small { display:block; color:var(--muted); font-size:0.85rem }
  .nv-opt.nv-dev small { min-height:1.4em }          /* the same height with or without a note */
  .nv-opt.nv-dev.run { border-left:3px solid var(--ok) }          /* the device making voices now */
  .nv-file { display:flex; align-items:center; gap:8px; min-width:0; white-space:nowrap }          /* the extra-file line and its button: one line */
  .nv-file > .mp-wl { flex:0 1 auto; min-width:0; margin:0 }
  .nv-file > span:not(.mp-wl) { color:var(--muted) }          /* progress is not a warning */
  .nv-status { min-height:44px; margin-top:8px; font-size:0.88rem }          /* reserved: two lines, whatever is in them */
  .nv-status .nv-l1 { min-height:22px; line-height:22px }
  .nv-status .nv-l2 { min-height:22px; line-height:22px; color:var(--warn-text, var(--warn)) }
  .nv-bar { border:1px solid var(--tint-accent-line, var(--line)); border-left:3px solid var(--accent); background:var(--tint-accent, transparent); border-radius:8px; padding:9px 13px; margin:10px 0; font-size:0.88rem; color:var(--muted) }
  .nv-bar b { color:var(--text) }
  .nv-t { width:100%; border-collapse:collapse; font-size:0.85rem; table-layout:fixed }
  .nv-t th { text-align:left; font-size:0.7rem; letter-spacing:0.06em; text-transform:uppercase; color:var(--accent-text, var(--accent)); font-weight:600; padding:6px 10px; border-bottom:1px solid var(--line); background:var(--tint-accent, transparent) }
  .nv-t td { padding:6px 10px; border-top:1px solid var(--line); white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .nv-t tr:first-child td { border-top:0 }
  .nv-t td.nv-who { font-weight:600; color:var(--text) }
  .nv-t .nv-act { width:170px; text-align:right } .nv-t .nv-act2 { width:230px; text-align:right }
  .nv-t .nv-act button + button, .nv-t .nv-act2 button + button { margin-left:6px }
  .nv-t button { padding:2px 10px; font-size:0.78rem }
  .nv-wrap { border:1px solid var(--line); border-radius:8px; overflow:hidden; margin-top:8px }
  .nv-slug { font-family:ui-monospace,Consolas,monospace; font-size:0.78rem; color:var(--muted) }
  .nv-gvs { min-height:34px; display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin:6px 0 0; font-size:0.86rem }
  .nv-gvs button { padding:2px 10px; font-size:0.78rem }
  .nv-grp td { font-size:0.7rem; letter-spacing:0.08em; text-transform:uppercase; color:var(--muted); font-weight:700; background:var(--tint-accent, transparent) }
  .nv-count { display:inline-block; border:1px solid var(--line); border-radius:999px; padding:0 8px; margin-left:6px; font-size:0.74rem; color:var(--muted) }
  .nv-sub td { padding:0; white-space:normal }
  .nv-sub .nv-subin .nv-t td { padding:5px 10px; white-space:nowrap }
  .nv-sub .nv-subin .nv-t .nv-act2 { width:124px } .nv-sub .nv-subin .nv-t .nv-gst { width:27% }
  .nv-sub .nv-subin { padding:8px 12px 10px 22px; background:var(--tint-accent, transparent); border-top:1px solid var(--line) }
  .nv-find { display:flex; gap:10px; align-items:center; flex-wrap:wrap }
  .nv-find input { min-width:230px }
  .nv-line { height:22px; line-height:22px; margin:6px 0 0; font-size:0.85rem; color:var(--muted); overflow:hidden; white-space:nowrap; text-overflow:ellipsis }
  .nv-dialog { width:min(620px, 100%) }
  .nv-dialog textarea { width:100%; box-sizing:border-box; resize:vertical; font:inherit }
  .nv-dialog .nv-hint { font-size:0.82rem; color:var(--muted) }
  .nv-dialog textarea:disabled, .nv-dialog select:disabled, .nv-dialog button.ghost:disabled { opacity:.5; cursor:not-allowed }
  .nv-takes td { height:38px; box-sizing:border-box }          /* a take's row is the same height while it is made (spinner) and once it has its buttons */
  .nv-takes button.ghost:hover { border-color:var(--line); background:var(--tint-accent, transparent) }          /* every Keep this one keeps the same border, the pointer over it or not */
  .nv-dialog button.nv-gen { min-width:12em }          /* Generate / Generating: the same width */
  .nv-fail { display:flex; gap:8px; align-items:baseline; min-width:0 }          /* a failed take: its name, then its one warning line, which shortens with the words on hover */
  .nv-fail > .mp-wl { flex:0 1 auto; min-width:0 }
  .nv-t button.nv-vlink { background:none; border:0; padding:0; border-radius:0; text-decoration:underline; cursor:pointer }
  .nv-t button.nv-vlink:hover { background:none; color:var(--text) }
  .nv-t tr.nv-vrow { cursor:pointer }
  .nv-dh { display:flex; justify-content:space-between; align-items:center; gap:10px }
  .nv-btns { display:inline-flex; gap:8px; flex:none }
  .nv-dh.nv-linehead { margin-bottom:10px }          /* the dialog's own gap, for the row inside the Sample line block */
  .nv-dialog .nv-under { min-height:2.9em; line-height:1.45 }          /* two lines kept: the hint, Undo and a failed draft's warning all fit without moving anything */
  .nv-ai { justify-items:center }          /* with .uc-btn: Drafting... never changes the button's width */
  .nv-aitip { position:relative; display:inline-flex; cursor:not-allowed }
  .nv-aitip > button { pointer-events:none }
  .nv-aitip:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .nv-aitip:hover::after, .nv-aitip:focus-visible::after { content:attr(data-tip); position:absolute; right:0; bottom:100%; margin-bottom:6px; z-index:20; width:max-content; max-width:300px; pointer-events:none; padding:6px 10px; border-radius:6px; background:var(--panel); border:1px solid var(--line2, var(--line)); color:var(--text); font-size:0.8rem; line-height:1.45; box-shadow:0 6px 18px rgba(0,0,0,0.35) }
  .nv-row { display:flex; gap:18px; align-items:center; flex-wrap:wrap }
  .nv-warn { min-height:1.45em; line-height:1.45em; font-size:0.86rem }
  .nv-ft { border-top:1px solid var(--line); padding-top:14px }
  .nv-kick { font-size:0.68rem; letter-spacing:0.14em; text-transform:uppercase; color:var(--accent-text, var(--accent)); font-weight:700 }
  .nv-slider { display:flex; align-items:center; gap:10px; margin-top:6px }
  .nv-slider input[type=range] { flex:1; accent-color:var(--accent) }
  .nv-ff { border-bottom:1px dotted var(--muted); cursor:help }
  .nv-t .nv-idc { width:96px }
  .nv-t .nv-ex { width:96px; text-align:right }
  .nm-bar { display:flex; gap:10px; align-items:center; flex-wrap:wrap }
  .nm-bar input { width:22rem; max-width:100% }
  .nm-t td { height:34px; box-sizing:border-box }
  .nm-t th button { background:none; border:0; padding:0; font:inherit; letter-spacing:inherit; text-transform:inherit; color:inherit; cursor:pointer }
  .nm-t tr.nm-row { cursor:pointer }
  .nm-t tr.nm-open td { background:var(--tint-accent, transparent) }
  .nm-t th.nm-act, .nm-t td.nm-act { width:238px; text-align:right; padding-left:4px; cursor:default }
  .nm-t td.nm-act button { vertical-align:middle; height:24px; padding:0 8px }
  .nm-t td.nm-act button + button, .nm-t td.nm-act span + span { margin-left:4px }
  .nm-ar { display:inline-block; width:1.3em; color:var(--muted) }
  .nm-t td button.nm-pick { background:none; border:0; border-bottom:1px dotted var(--muted); border-radius:0; padding:0; cursor:pointer; max-width:100%; overflow:hidden; text-overflow:ellipsis; vertical-align:bottom }
  .nm-t td.nm-act button:disabled { opacity:.35; cursor:default }
  .nm-det { display:grid; grid-template-columns:11rem 1fr; gap:4px 12px; margin:0 }
  .nm-det dt { color:var(--muted) }
  .nm-det dd { margin:0; overflow-wrap:anywhere }
  .nv-i { position:relative }          /* (the look is the page's .help-q) */
  .nv-i:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
  .nv-i:hover::after, .nv-i:focus-visible::after { content:attr(data-tip); position:absolute; left:-6px; top:calc(100% + 6px); z-index:20; width:max-content; max-width:min(330px, 60vw); padding:6px 10px; border-radius:6px; background:var(--panel); border:1px solid var(--line2, var(--line)); color:var(--text); font-size:0.8rem; line-height:1.45; text-align:left; box-shadow:0 6px 18px rgba(0,0,0,0.35) }
  .nm-from { margin:4px 0; padding:8px 12px; border-left:2px solid var(--line2, var(--line)); border-radius:0 6px 6px 0; background:var(--bg); line-height:1.5 }
  .nm-clamp { display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:4; overflow:hidden }
  .nm-about { margin-top:6px }
  .nv-t button.nm-more { display:inline-block; margin-top:4px; padding:0; font-size:0.8rem }
  .nv-t button.nm-more[hidden] { display:none }
  .nv-t button.nm-more:hover { background:none }
  .nm-link { background:none; border:0; padding:0; color:var(--accent-text, var(--accent)); cursor:pointer; text-decoration:underline; font:inherit }
"""

JS = r"""// ---------------- NPC voices card (npc_voices_ui.py) ----------------
const NV_W = {
  title: 'NPC voices',
  sub: "Give nearby NPCs unique voices, or make one yourself.",
  make: 'Make voices', pc: 'On local device', device: 'On other devices', cloud: 'In cloud', cloudIfNeeded: 'Use in cloud if needed',
  tabs: [['random', 'Automatic voices'], ['custom', 'Custom voice'], ['made', 'Voices made']],
  on: 'On', onSub: 'Makes a voice for each nearby NPC in the background.',
  later: 'Later', laterSub: 'Tracks NPCs you meet so you can generate voices when Skyrim is closed.',
  off: 'Off', offSub: 'Stops automatic voices. NPCs keep their current voices.',
  autoSwitch: 'Automatic voices',
  working: (n, m) => 'Working in the background: ' + n + ' of ' + m + ' new voices ready',
  looking: 'Looking at who is near you.', quiet: 'Waiting for a quiet moment.', noneNeeded: 'Nobody near you needs a new voice.', noAnswer: "SkyrimNet didn't answer.",
  credits: "Waiting for tomorrow's free credits", creditsWarn: p => "⚠️ Breeze's free credits for today are used up. Voices carry on tomorrow, or choose **" + p + "**.",
  net: "Can't reach Breeze right now. Voices carry on when it's back.",
  key: "Breeze says the key doesn't work. Check it in Providers.",
  takeCredits: p => "⚠️ Breeze's free credits for today are used up. Try tomorrow, or choose **" + p + "**.", takeNet: "Can't reach Breeze right now. Try again shortly.",
  sn:'Waiting for SkyrimNet. Start the game, and NPCs near you will appear here.',
  noVoice: 'No voice running · Start a voice, or pick In cloud.',
  cantDesign: n => '⚠️ ' + n + " can't make new voices. Choose Breeze, Fish Audio, VoxCPM2 or Qwen3-TTS, or use In cloud.",
  needFile: n => n + ' needs one more file to make new voices.', getFile: s => 'Download (' + s + ')', fileLicence: w => w + ' license',
  gettingFile: (a, b) => 'Downloading the file for new voices: ' + a + ' of ' + b, stopFile: 'Cancel',
  basedHead: "Who gets a voice and what it's based on.",
  basedBody: " Generates voices for nearby NPCs using vanilla voices, shaped by their profile and bio (or race and sex). Excluded NPCs and those with custom voices are left untouched.",
  cols: ['NPC', 'Game ID', 'Race', 'Based on', 'Status'], basedOn: { profile: 'Profile', profile_bio: 'Profile and bio', bio: 'Biography', job: 'Race, sex and job', race_sex: 'Race and sex', ai: 'Draft with AI', typed: 'Custom prompt you wrote', edited: 'Custom prompt (edited by you)', custom: 'Custom prompt' },
  showMore: 'Show more', showLess: 'Show less', exprTip: n => 'To set a custom expression level for ' + n + ', click ⚙ on their row.',
  play: 'Play', redo: 'Make a new voice', settings: 'Settings for this voice',
  exclude: 'Exclude', excludeAutoTip: 'Skip this NPC and add them to Excluded', excludeTip: 'Restore original voice, make no new one',
  ffTip: 'Spawned NPC: ID may change',
  makeN: n => !n ? 'Make voices' : 'Make ' + n + (n === 1 ? ' voice' : ' voices'), retryN: n => n ? 'Retry ' + n + ' failed' : 'Retry failed',
  makingN: b => 'Making ' + b.n + ' of ' + b.of + ': ' + b.name, makeNow: 'Make this voice now',
  madeSearch: 'Search by name, ID or voice', all: 'All', failedF: n => 'Failed (' + n + ')', lockedF: n => 'Locked (' + n + ')', excludedF: n => 'Excluded (' + n + ')',
  madeCols: [['name', 'NPC'], ['id', 'Game ID'], ['race', 'Race'], ['voice', 'Original voice'], ['when', 'Made'], ['status', 'Status']],
  today: 'Today', yesterday: 'Yesterday', months: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
  stReady: 'Ready', stGetting: 'Getting ready', stFailed: 'Failed', stExcluded: 'Excluded', locked: 'Locked',
  stNotMade: 'Not made yet', stWaiting: 'Added when you play', waitingTip: 'Voice made. Added the next time Skyrim runs.',
  lockedTip: "Locked — Automatic voices won't replace it.", excludedTip: "Original voice restored · MultiProxy won't make a new one",
  failedTip: s => s + ' · Click ↻ to try again',
  pickTip: 'Show only this voice', stop: 'Stop', playNew: 'Play the new voice', redoLocked: 'Make a new voice (keeps it locked)', notReady: 'Voice is not ready', tryAgain: 'Try making this voice again',
  include: 'Include again', includeTip: 'Put the custom voice back', includeNoneTip: 'MultiProxy may make a voice for them', del: 'Delete',
  det: { sound: 'Sound', mood: 'Mood', expressive: 'How expressive', home: 'Homeland', from: 'Made from', based: 'Based on', plugin: 'Source plugin', made: 'Made', name: 'SkyrimNet name', why: 'Why it failed', notAdded: 'New voice not added' },
  madeOn: (w, where) => w + (where === 'cloud' ? ' in the cloud' : where === 'device' ? ' on another device' : ' on the local device'),
  noneMade: 'No voices made yet.', noMadeMatch: 'No voice matches that.',
  askExclude: { title: 'Exclude this locked voice?', body: n => n + "'s voice is locked. Excluding puts their original Skyrim voice back and stops Automatic voices from making a new one. Your custom voice stays saved, and **Include again** brings it back.", ok: 'Exclude voice' },
  askDelete: { title: 'Delete this voice?', body: n => 'Removes ' + n + "'s custom voice and restores their original. Automatic voices may make a new one later.", ok: 'Delete' },
  askRemove: { title: 'Remove from this list?', body: (n, off) => n + ' has no custom voice yet.' + (off ? '' : " They'll be listed again the next time they're near you."), ok: 'Remove' },
  askRemoveExcluded: { title: 'Remove from this list?', body: n => n + ' has no custom voice. Removing them also ends the exclusion.', ok: 'Remove' },
  askReplace: { title: 'Replace this locked voice?', body: n => n + "'s voice is locked. The new take replaces it and stays locked.", ok: 'Replace voice' },
  askPutBack: { title: 'Put the old voice back?', body: n => n + "'s voice is locked. This puts their original Skyrim voice back.", ok: 'Put back' },
  madeFrom: 'Made from', madeFromHint: 'Edit the voice prompt to change the pitch, pace, or tone.', saveRemake: 'Save & remake',
  savedLine: 'Saved', viewMade: 'View in Voices made',
  firstPc: (on, voice) => ({ title: 'Give NPCs their own voices?', lead: 'For each NPC near you with a standard game voice and no voice of their own, MultiProxy will:',
    items: ['**Design** a new voice with ' + voice + ' on ' + on + ', from their profile and bio, or race and sex.', "**Save** it as that NPC's voice in SkyrimNet."] }),
  firstCloud: m => ({ title: "Make NPC voices in " + m + "'s cloud?", lead: 'For each NPC near you with a standard game voice and no voice of their own, MultiProxy will:',
    items: ['**Send** ' + m + ' a short description (from their profile and bio, or race and sex) and one short sample sentence.', "**Save** the voice it gets back as that NPC's voice in SkyrimNet."] }),
  firstWrites: '**This writes to SkyrimNet.** A copy of the original is kept.',
  notNow: 'Not now', turnOn: 'Turn on', cancel: 'Cancel', save: 'Save', close: 'Close',
  setTitle: 'Settings for this voice', expressive: 'How expressive', general: 'Use the general setting', choose: 'Custom',
  expressiveHint: n => 'When Custom, a 1–10 slider tunes calmness vs. drama for ' + n + ' only.',
  volume: 'Volume', volSame: 'Same as the other voices', volCustom: 'Custom', volQuiet: '1 · Quiet', volNormal: '5 · Normal', volLoud: '10 · Loud',
  volHint: n => 'Custom sets a separate volume for ' + n + ' (5 is normal). Click Save & remake to hear it.', volOff: 'Turn on Even out voices to set a custom volume.',
  lock: 'Lock this voice', lockSub: 'Keep this custom voice instead of replacing it automatically.',
  customSub: "Make one NPC's voice yourself: you write what it's like, listen to takes, and keep one.",
  find: 'Find an NPC', search: 'Search by name or ID', or: 'or', near: 'Near you',
  customCols: ['NPC', 'Game ID', 'Voice now'], makeVoice: 'Make a voice', putBack: 'Delete custom voice and restore original',
  game: v => 'Game voice' + (v ? ' ' + v : ''), ours: 'Designed by MultiProxy', theirs: 'Custom voice in SkyrimNet',
  byVoice: 'By game voice', gvNote: 'Standard Skyrim NPCs only. Mods and Creation Club are left out.',
  gvCols: ['Voice', 'Used by'], gvGroups: { Female: 'Female', Male: 'Male', Other: 'Other' }, gvShow: 'Show NPCs', gvHide: 'Hide',
  gvReading: 'Reading voices...', gvProgress: (d, t) => d + ' of ' + t + ' NPCs', gvCancel: 'Cancel', gvAgain: 'Read again',
  gvDone: (n, v) => n + ' NPCs on ' + v + ' voices', gvStopped: (d, t) => 'Stopped after ' + d + ' of ' + t + ' NPCs.',
  gvNone: 'No standard Skyrim NPCs found. Start the game, load a save, then read again.',
  gvOnly: n => 'Only ' + n, gvOn: (n, v) => 'The ' + n + ' NPCs on `' + v + '`', gvOne: v => 'The one NPC on `' + v + '`',
  noMatch: 'No NPC matches that.', nobody: 'Nobody is near you right now.',
  makeFor: n => 'Make a voice for ' + n, like: n => 'What ' + n + "'s voice is like", fromBio: 'Write from bio', fromBioTip: n => 'Fill this in from ' + n + "'s biography",
  likeHint: 'Describe age, pitch, pace, texture, accent, and mood—write your own, fill from the bio, or let AI expand it.',
  draftAi: '✨ Draft with AI', rewrite: '✨ Rewrite line', drafting: 'Drafting…', undo: 'Undo', aiOff: 'Set up a Dialogue model on Quick Switch to use Draft with AI',
  descFail: r => "Couldn't draft a voice description · " + r + '. You can still use Write from bio or type your own.',
  lineFail: r => "Couldn't rewrite the line · " + r + '. You can still type your own.', noProxy: "MultiProxy didn't answer",
  lineHead: 'Sample line',
  lineHint: 'Spoken in each take and saved as the clip\'s transcript when you keep one. Aim for 250–350 characters.',
  lineCredits: m => " Longer lines use more of " + m + "'s credits.",
  accent: 'Accent', takes: 'Takes', makeTakes: n => 'Generate ' + n + ' take' + (n === 1 ? '' : 's'), makingTakes: 'Generating takes…',
  takeCols: ['Take', ''], take: n => 'Take ' + n, making: 'Generating…', waiting: 'Waiting', gone: 'Gone', keep: 'Keep this one',
  undoLine: (n, has) => has ? "Saving a take replaces " + n + "'s current voice clip. Click the trash icon on their row to restore their original. Unused takes are cleared."
    : "Saving a take sets " + n + "'s custom voice clip. Unused takes are cleared.",
  askBack: 'This voice was changed after MultiProxy set it. Put the earlier voice back anyway?', putAnyway: 'Put back',
  partial: "⚠️ Part of it couldn't be put back. Nothing else was touched.",
  cantReach: "⚠️ Can't reach SkyrimNet · Couldn't reach SkyrimNet's dashboard. Check that SkyrimNet is running.",
  down: "⚠️ SkyrimNet isn't running · Start SkyrimNet (or the game) to search for NPCs.",
};
const NV_TRASH = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/></svg>';
const NV_BOOK = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px"><path d="M2 3.5h4.5a1.5 1.5 0 0 1 1.5 1.5v8a1.2 1.2 0 0 0-1.2-1.2H2V3.5z"/><path d="M14 3.5H9.5A1.5 1.5 0 0 0 8 5v8a1.2 1.2 0 0 1 1.2-1.2H14V3.5z"/></svg>';          // Write from bio's book
let nvDown = false;            // the last NPC lookup (search or Near you) could not reach SkyrimNet: one amber line, and never "no results"
let nvRetryTimer = null, nvRetryBusy = false, nvRetryRead = false, nvRetryMs = 4000;          // see nvRetry
let nvGVJump = false;          // a game voice was clicked: bring its row into view once the list is there
let nvA = null, nvS = null, nvTab = 'random', nvNear = null, nvFound = null, nvQ = '', nvErr = '', nvDlg = null, nvLoading = false, nvNearAt = 0, nvTimer = null, nvAudio = null, nvPlaying = '', nvFix = false, nvFindBy = 'near', nvGV = null, nvGVOpen = '', nvGVAt = 0, nvGVTimer = null;
let nvMade = null, nvMQ = '', nvMF = 'all', nvSort = { col: 'when', dir: -1 }, nvOpenRow = '', nvSaved = null;
const nvFromOpen = {}, nvFromLong = {};          // Made from, by NPC: opened with Show more; longer than the four lines it is cut to

// ---- the logic that needs no screen ----
function nvMakerName(s) { const m = ((s && s.makers) || []).find(x => x.ready) || ((s && s.makers) || [])[0]; return m ? m.name : 'the cloud maker'; }
// The Make voices choice: which side shows chosen, whether In cloud is switched off, and why (the hover's words; empty when there is nothing to say).
function nvLocal(s) { return s && s.places && s.places.location !== 'this' ? 'device' : 'pc'; }          // the choice that means "where the voice runs" (the default)
function nvWhere(a, s) {
  const ready = !!(s && s.cloudReady);
  const where = a && a.where === 'cloud' && ready ? 'cloud' : a && a.where === 'device' ? 'device' : a && a.where === 'pc' ? 'pc' : nvLocal(s);
  return { where: a && a.where === 'cloud' && !ready ? nvLocal(s) : where, cloudOff: !ready, line: ready || !s ? '' : (s.cloudOff || ''), stale: !!(a && a.where === 'cloud' && !ready) };
}
function nvLocalName(s) { return nvLocal(s) === 'device' ? NV_W.device : NV_W.pc; }
// The status under On / Off: { l1: {dot, text} | null, l2: warning text }. Nothing is said when it is off, and a success says only how far it is.
function nvStatus(a, s) {
  const none = { l1: null, l2: '' };
  const w = nvWhere(a, s);
  if (w.where !== 'cloud' && s && s.designFile && !(a && a.covered)) return { l1: null, l2: '', file: s.designFile };          // (said with Automatic voices off too: Custom voice needs it)
  if (!a || !a.enabled) return none;
  if (w.where !== 'cloud' && !a.covered && s && s.line) return { l1: null, l2: s.line };          // nothing can make them: one line, and making waits (covered: the cloud steps in)
  if (w.where !== 'cloud' && !a.covered && s && s.voiceName && s.canDesign === false) return { l1: null, l2: NV_W.cantDesign(s.voiceName) };
  if (a.sight === 'cant_see') return { l1: { dot: 'warn', text: NV_W.sn }, l2: '' };
  if (a.trouble === 'credits') return { l1: { dot: 'warn', text: NV_W.credits }, l2: NV_W.creditsWarn(nvLocalName(s)) };
  if (a.trouble === 'net') return { l1: { dot: 'off', text: NV_W.net }, l2: '' };
  if (a.trouble === 'key') return { l1: { dot: 'off', text: NV_W.key }, l2: '' };
  if (a.holding) return { l1: { dot: 'idle', text: NV_W.quiet }, l2: a.unanswered ? NV_W.noAnswer : '' };
  if (!(a.total > 0)) {
    if (a.unanswered) return { l1: { dot: 'warn', text: NV_W.noAnswer }, l2: '' };
    return { l1: { dot: 'idle', text: a.checking || a.sight === 'waiting' ? NV_W.looking : NV_W.noneNeeded }, l2: '' };
  }
  return { l1: { dot: 'on', text: NV_W.working(a.ready || 0, a.total) }, l2: a.unanswered ? NV_W.noAnswer : '' };
}
// Turning Automatic voices on: the first-time dialog for that maker, or null when it was already seen.
function nvFirstFor(a, s) {
  const w = nvWhere(a, s).where;
  if (s && s.first && s.first[w === 'cloud' ? 'cloud' : 'pc']) return null;          // (one dialog for the two local places)
  return w === 'cloud' ? NV_W.firstCloud(nvMakerName(s)) : NV_W.firstPc(w === 'device' && s && s.places ? (s.places.device.name || s.places.location) : 'the local device', (s && s.voiceName) || 'your voice');
}
function nvRaceText(r) { return [r.race, r.gender].filter(Boolean).join(', ') || ''; }
function nvStatusCell(st) {
  if (st === 'Getting ready' || st === 'Designing...') return opDot('warn') + esc(st);
  return opDot('idle') + esc(st);
}
function nvId(id) {
  if (!id) return '';
  return /^FF/i.test(id) ? '<code class="nv-slug nv-ff" title="' + esc(NV_W.ffTip) + '">' + esc(id) + '</code>' : '<code class="nv-slug">' + esc(id) + '</code>';
}
function nvWhoId(name, id) { return name + (id ? ' · ' + id : ''); }
function nvWhen(ts, now) {
  if (!ts) return '–';
  const d = new Date(ts * 1000), n = now || new Date(), day = x => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const ago = Math.round((day(n) - day(d)) / 86400000);
  if (ago === 0) return NV_W.today;
  if (ago === 1) return NV_W.yesterday;
  return d.getDate() + ' ' + NV_W.months[d.getMonth()] + (d.getFullYear() === n.getFullYear() ? '' : ' ' + d.getFullYear());
}
function nvCap(t) { t = String(t || ''); return t.charAt(0).toUpperCase() + t.slice(1); }
// Voices made: the rows after the search, the filter and the sort.
function nvMadeRows(rows, q, filter, sort) {
  const words = String(q || '').trim().toLowerCase();
  const val = { name: r => r.name, id: r => r.form_id, race: r => nvRaceText(r), voice: r => r.voice, when: r => r.made_at || 0, status: r => r.status + (r.locked ? ' locked' : '') }[sort.col];
  return (rows || []).filter(r => (filter === 'failed' ? r.status === 'failed' : filter === 'locked' ? r.locked && r.status !== 'excluded' : filter === 'excluded' ? r.status === 'excluded' : true) &&
      (!words || [r.name, r.form_id, r.voice, r.key].some(x => String(x || '').toLowerCase().includes(words))))
    .sort((a, b) => { const x = val(a), y = val(b); return (typeof x === 'number' ? x - y : String(x || '').localeCompare(String(y || ''))) * sort.dir; });
}
function nvBold(t) { return esc(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`(.+?)`/g, '<code class="nv-slug">$1</code>'); }
function nvWarnLine(t) { return t ? mpWarn(String(t).replace(/\*\*/g, ''), { tag: 'span' }) : ''; }
// The extra file Qwen3-TTS needs to make voices: one line in the warning's own place, with its button. Only the button ever downloads it.
function nvGB(n) { return (Math.round((n || 0) / 1e8) / 10) + ' GB'; }
function nvFileLine(f) {
  const act = on => ' <button class="nm-link" onclick="nvDesignFile(' + on + ')">';
  if (f.downloading) return '<span class="nv-file"><span>' + esc(NV_W.gettingFile(nvGB(f.done), nvGB(f.total))) + '</span>' + act(false) + esc(NV_W.stopFile) + '</button></span>';
  const lic = f.licenceUrl ? '<a class="lm-link" href="' + esc(f.licenceUrl) + '" target="_blank" rel="noopener noreferrer">' + esc(NV_W.fileLicence(f.licenceWho || '')) + '</a>' : '';
  return '<span class="nv-file">' + mpWarn(f.error || NV_W.needFile(f.name || ''), { tag: 'span' }) + act(true) + esc(NV_W.getFile(nvGB(f.bytes))) + '</button>' + lic + '</span>';
}
async function nvDesignFile(on) {
  const f = nvS && nvS.designFile; if (!f) return;
  nvErr = '';
  try { await nvPost('/config/npc-voices/design-file', { pc: f.pc, cancel: !on }); } catch (e) { nvErr = e.message; }
  nvLoad();
}
function nvPost(url, body) { return lmPost(url, body || {}); }

// ---- loading ----
async function nvLoad() {
  if (nvLoading) return;
  nvLoading = true;
  try {
    const [a, s] = await Promise.all([fetchWithin('/config/voice/automatic'), fetchWithin('/config/npc-voices/state')]);
    if (a.ok) nvA = await a.json();
    if (s.ok) nvS = await s.json();
  } catch (e) {}
  if (nvA && nvS && nvWhere(nvA, nvS).stale && !nvFix) { nvFix = true; try { nvA = await nvPost('/config/voice/automatic/where', { where: nvLocal(nvS), auto: true }); } catch (e) {} }          // (In cloud was chosen, then its key went: back to where the voice runs, which the server settles)
  if (nvTab === 'made') await nvMadeLoad();
  if (nvTab === 'custom' && !nvQ && !nvDlg && Date.now() - nvNearAt > 8000) { nvNearAt = Date.now(); try { const r = await fetchWithin('/config/custom-voice/near'); if (r.ok) { nvNear = (await r.json()).rows; nvDown = false; } else nvDown = (await r.json()).code === 'unreachable'; } catch (e) {} }
  if (nvTab === 'custom' && nvFindBy === 'voice' && !nvQ && !nvDlg && (!nvGV || nvGV.state === 'reading' || nvGV.state === 'idle')) await nvGVLoad();
  nvLoading = false;
  nvDraw();
}
async function nvMadeLoad() { try { const r = await fetchWithin('/config/voice/automatic/made'); if (r.ok) nvMade = await r.json(); } catch (e) {} }
function nvTyping() { const ae = document.activeElement; return !!(ae && (ae.id === 'nvSearch' || ae.id === 'nvMSearch')); }
function nvPaint() {          // draw, keeping whatever has the keyboard (a row's arrow, a search box) where it was
  const el = document.getElementById('nvCard'); if (!el) return;
  const ae = document.activeElement, id = ae && ae.id && ae.id.indexOf('nv') === 0 ? ae.id : '', pos = id && ae.selectionStart;
  el.outerHTML = nvCardHtml();
  const b = id && document.getElementById(id);
  if (b) { b.focus(); try { if (pos != null) b.setSelectionRange(pos, pos); } catch (e) {} }
}
function nvDraw() {
  if (!document.getElementById('nvCard') || nvTyping()) return;
  nvPaint();
  if (nvGVJump && nvFindBy === 'voice' && nvGV && nvGV.voices && nvGV.state !== 'reading') {
    nvGVJump = false;
    const row = document.querySelector('#nvCard tr.nv-vrow.open');
    if (row) row.scrollIntoView({ block: 'nearest' });
  }
}
function nvCard() { nvLoad(); return nvCardHtml(); }

// ---- the card ----
function nvCardHtml() {
  const a = nvA, s = nvS;
  if (!a || !s) return '<div id="nvCard"></div>';
  const w = nvWhere(a, s);
  let h = '<div class="card vc-c" id="nvCard"><div class="vc-ch"><div><h3 class="vc-ct">' + esc(NV_W.title) + '</h3><div class="vc-csub">' + esc(NV_W.sub) + '</div></div></div><div class="vc-bd">';
  const places = s.places || { pc: { off: '' }, device: { off: '', tip: '' } };
  const choice = (key, off, tip) => {          // a switched-off choice says why on hover or keyboard focus
    const b = '<button role="radio" aria-checked="' + (w.where === key) + '" class="' + (w.where === key ? 'on' : '') + '"' + (off ? ' disabled' : '') + (!off && tip ? ' title="' + esc(tip) + '"' : '') + ' onclick="nvSetWhere(\'' + key + '\')">' + esc(NV_W[key]) + '</button>';
    return off ? '<span class="nv-tip" tabindex="0" data-tip="' + esc(off) + '" aria-label="' + esc(NV_W[key] + '. ' + off) + '">' + b + '</span>' : b;
  };
  h += '<div class="nv-top"><b>' + esc(NV_W.make) + '</b><div class="st-seg" role="radiogroup" aria-label="' + esc(NV_W.make) + '">' +
    choice('pc', places.pc.off) + choice('device', places.device.off, places.device.tip) + choice('cloud', w.cloudOff ? w.line : '') + '</div>' +
    '<label class="nv-cloud' + (w.where === 'cloud' || w.cloudOff ? ' hide' : '') + '"><input type="checkbox" id="nvCloudBox"' + (a.cloudIfNeeded ? ' checked' : '') + ' onchange="nvSetCloudIfNeeded(this.checked)">' + esc(NV_W.cloudIfNeeded) + '</label>' +
    nvSwitchHtml(a) + '</div>';
  if (w.where === 'device') h += nvDeviceList(places.device);
  const made = nvTab === 'made' && nvMade ? nvMade.rows.length : (a.made || 0);
  h += '<div class="nv-tabs" role="tablist">' + NV_W.tabs.map(t => '<button role="tab" aria-selected="' + (nvTab === t[0]) + '" class="' + (nvTab === t[0] ? 'on' : '') + '" onclick="nvShowTab(\'' + t[0] + '\')">' + esc(t[1]) +
    (t[0] === 'made' ? '<span class="nv-count">' + made + '</span>' : '') + '</button>').join('') + '</div>';
  h += nvTab === 'random' ? nvAutoHtml(a, s) : nvTab === 'made' ? nvMadeHtml(a, s) : nvCustomHtml(a, s);
  return h + '</div></div>';
}
// Automatic voices: On | Later | Off. Each choice says what it does on hover and on keyboard focus.
function nvMode(a) { return (a && a.mode) || (a && a.enabled ? 'on' : 'off'); }
function nvSwitchHtml(a) {
  const mode = nvMode(a);
  return '<span class="nv-auto"><b>' + esc(NV_W.autoSwitch) + '</b><div class="st-seg" role="radiogroup" aria-label="' + esc(NV_W.autoSwitch) + '">' + [['on', NV_W.on, NV_W.onSub], ['later', NV_W.later, NV_W.laterSub], ['off', NV_W.off, NV_W.offSub]].map(x =>
    '<span class="nv-hov" data-tip="' + esc(x[2]) + '"><button id="nvMode_' + x[0] + '" role="radio" aria-checked="' + (mode === x[0]) + '" aria-label="' + esc(x[1] + '. ' + x[2]) + '" class="' + (mode === x[0] ? 'on' : '') + '" onclick="nvTurn(\'' + x[0] + '\')">' + esc(x[1]) + '</button></span>').join('') + '</div></span>';
}
// Which other device makes the voices: listed only when there is more than one to pick from.
function nvDeviceList(d) {
  if (!d.list || !d.list.length) return '';
  return '<div role="radiogroup" aria-label="' + esc(NV_W.device) + '">' + d.list.map(x => {
    const on = x.id === d.id, call = 'nvSetDevice(\'' + mpJsq(x.id) + '\')';
    return '<div class="nv-opt nv-dev' + (on ? ' on' : '') + (on && x.ready ? ' run' : '') + '" role="radio" aria-checked="' + on + '" tabindex="0" id="nvDev_' + esc(x.id) + '" onclick="' + call + '" onkeydown="if (event.key === \'Enter\' || event.key === \' \') { event.preventDefault(); ' + call + '; }">' +
      '<span class="nv-rad"></span><div><b>' + esc(x.name) + '</b><small>' + esc(x.note) + '</small></div></div>';
  }).join('') + '</div>';
}
function nvAutoHtml(a, s) {
  const st = nvStatus(a, s);
  let h = '<div class="nv-status" role="status" aria-live="polite"><div class="nv-l1">' + (st.l1 ? opDot(st.l1.dot) + esc(st.l1.text) : '') + '</div><div class="nv-l2">' + (st.file ? nvFileLine(st.file) : nvWarnLine(st.l2)) + '</div></div>';
  h += '<div class="nv-bar"><b>' + esc(NV_W.basedHead) + '</b>' + nvBold(NV_W.basedBody) + '</div>';
  h += '<div class="nv-warn">' + (nvErr ? mpWarn(nvErr, { err: true, tag: 'span' }) : '') + '</div>';
  const rows = a.rows || [];
  if (rows.length) {
    h += '<div class="nv-wrap"><table class="nv-t"><tr><th>' + esc(NV_W.cols[0]) + '</th><th class="nv-idc">' + esc(NV_W.cols[1]) + '</th><th>' + NV_W.cols.slice(2).map(esc).join('</th><th>') + '</th><th class="nv-ex"></th></tr>' + rows.map(r =>
      '<tr><td class="nv-who" title="' + esc(r.name) + '">' + esc(r.name) + '</td><td>' + nvId(r.form_id) + '</td><td>' + esc(nvRaceText(r)) + '</td>' + (NV_W.basedOn[r.based_on] ? '<td class="nv-based" title="' + esc(nvBasedText(r)) + '">' + esc(nvBasedText(r)) : '<td><span class="lm-muted">–</span>') +
        '</td><td>' + nvStatusCell(r.status) + '</td><td class="nv-ex"><button class="ghost" title="' + esc(NV_W.excludeAutoTip) + '" onclick="nvExclude(\'' + mpJsq(r.uuid) + '\')">' + esc(NV_W.exclude) + '</button></td></tr>').join('') + '</table></div>';
  }
  return h;
}

// ---- Voices made ----
function nvMadeStatus(r) {
  const lock = r.locked ? ' · ' + NV_W.locked : '', tip = t => '<span title="' + esc(t) + '">';
  if (r.status === 'excluded') return tip(NV_W.excludedTip) + opDot('idle') + esc(NV_W.stExcluded) + '</span>';
  if (r.status === 'failed') return tip(NV_W.failedTip((r.failed || {}).summary || NV_W.stFailed)) + opDot('off') + esc(NV_W.stFailed) + '</span>';
  if (r.status === 'waiting') return tip(NV_W.waitingTip) + opDot('idle') + esc(NV_W.stWaiting + lock) + '</span>';
  if (r.status === 'not_made') return '<span>' + opDot('idle') + esc(NV_W.stNotMade + lock) + '</span>';
  const word = r.status === 'getting' ? NV_W.stGetting : NV_W.stReady, dot = opDot(r.status === 'getting' ? 'warn' : 'on');
  return (r.not_added ? tip(r.not_added) : r.locked ? tip(NV_W.lockedTip) : '<span>') + dot + esc(word + lock) + '</span>';
}
function nvIconBtn(label, tip, glyph, call, off) {          // (a switched-off button keeps its hover: the title sits on a wrapper)
  return '<span title="' + esc(tip) + '"><button class="ghost" aria-label="' + esc(label) + '"' + (off ? ' disabled' : ' onclick="' + call + '"') + '>' + glyph + '</button></span>';
}
function nvMadeButtons(r) {
  const u = '\'' + mpJsq(r.uuid) + '\'';
  const bin = nvIconBtn(NV_W.del, NV_W.del, NV_TRASH, 'nvAskDelete(' + u + ')');
  if (r.status === 'excluded') return '<span title="' + esc(r.saved ? NV_W.includeTip : NV_W.includeNoneTip) + '"><button class="ghost" onclick="nvAct(\'include\', ' + u + ')">' + esc(NV_W.include) + '</button></span>' + bin;
  const ready = r.status === 'ready' || r.status === 'waiting', failed = r.status === 'failed', playing = nvPlaying === r.uuid;          // (a waiting voice plays and can be made again)
  const unmade = r.status === 'not_made';
  const redoTip = failed ? NV_W.tryAgain : unmade ? NV_W.makeNow : !ready ? NV_W.notReady : r.locked ? NV_W.redoLocked : NV_W.redo;
  return nvIconBtn(playing ? NV_W.stop : NV_W.playNew, !ready ? NV_W.notReady : playing ? NV_W.stop : NV_W.playNew, playing ? '■' : '▶', 'nvPlay(' + u + ')', !ready) +
    nvIconBtn(unmade ? NV_W.makeNow : NV_W.redo, redoTip, '↻', 'nvAct(\'remake\', ' + u + ')', !(ready || failed || unmade)) +
    nvIconBtn(NV_W.settings, NV_W.settings, '⚙', 'nvOpenSet(' + u + ')') +
    '<span title="' + esc(NV_W.excludeTip) + '"><button class="ghost" onclick="nvExclude(' + u + ')">' + esc(NV_W.exclude) + '</button></span>' + bin;
}
function nvBasedText(r) { return NV_W.basedOn[r.based_on] + (r.based_hold ? ' · ' + r.based_hold : ''); }          // (the hold, when its words went into the voice)
// The i beside How expressive: where this NPC's own level is set (an excluded NPC has no cog, so no i).
function nvExprTip(r) {
  if (r.status === 'excluded') return '';
  const t = NV_W.exprTip(r.name);
  return '<span class="help-q nv-i" tabindex="0" id="nvI_' + esc(r.uuid) + '" data-tip="' + esc(t) + '" aria-label="' + esc(t) + '">i</span>';
}
// Made from in its own block: what was written about them starts a new line, and a long text is cut to four lines until Show more. (Shown only: the words are not changed.)
function nvFromHtml(r) {
  const text = r.description, at = text.indexOf('About them, as written:'), open = !!nvFromOpen[r.uuid];
  const words = at > 0 ? '<div>' + esc(text.slice(0, at).trim()) + '</div><div class="nm-about">' + esc(text.slice(at)) + '</div>' : esc(text);
  setTimeout(nvFromFit, 0);          // (once it is on the page it can be measured)
  return '<div class="nm-from"><div class="nm-words' + (open ? '' : ' nm-clamp') + '" data-uuid="' + esc(r.uuid) + '">' + words + '</div>' +
    '<button class="nm-link nm-more" id="nvMore_' + esc(r.uuid) + '"' + (open || nvFromLong[r.uuid] ? '' : ' hidden') + ' aria-expanded="' + open + '" onclick="nvMore(\'' + mpJsq(r.uuid) + '\')">' + esc(open ? NV_W.showLess : NV_W.showMore) + '</button></div>';
}
function nvFromFit() {          // Show more only where there is more
  if (!document.querySelectorAll) return;
  document.querySelectorAll('#nvCard .nm-words.nm-clamp').forEach(el => {
    const uuid = el.dataset.uuid, more = document.getElementById('nvMore_' + uuid);
    if (!more || !el.clientHeight) return;          // (not on screen: nothing to measure)
    nvFromLong[uuid] = el.scrollHeight > el.clientHeight + 1;
    more.hidden = !nvFromLong[uuid];
  });
}
if (typeof window !== 'undefined' && window.addEventListener) window.addEventListener('resize', () => { if (nvOpenRow) nvFromFit(); });
function nvMore(uuid) { nvFromOpen[uuid] = !nvFromOpen[uuid]; nvPaint(); }
function nvDetails(r) {
  const dash = '<span class="lm-muted">–</span>', W = NV_W.det;
  const list = x => esc(x.map((t, i) => i ? t : nvCap(t)).join(' · '));
  const rows = [[W.sound, r.sound], [W.mood, r.mood]].filter(x => x[1] && x[1].length).map(x => [x[0], list(x[1])]);          // (a voice from the player's words has neither)
  rows.push([W.expressive, esc(r.strength == null ? 'General setting' : String(r.strength) + ' of 10'), nvExprTip(r)],
    [W.home, r.homeland ? esc(r.homeland) : dash], [W.from, r.description ? nvFromHtml(r) : dash], [W.based, NV_W.basedOn[r.based_on] ? esc(nvBasedText(r)) : dash]);
  if (r.plugin) rows.push([W.plugin, '<code class="nv-slug">' + esc(r.plugin) + '</code>']);
  rows.push([W.made, r.made_at && r.where && r.status !== 'excluded' ? esc(NV_W.madeOn(nvWhen(r.made_at), r.where)) : r.made_at ? esc(nvWhen(r.made_at)) : dash]);
  rows.push([W.name, '<code class="nv-slug">' + esc(r.key) + '</code>']);
  if (r.status === 'failed') rows.unshift([W.why, esc((r.failed || {}).why || '')]);
  if (r.not_added) rows.unshift([W.notAdded, esc(r.not_added)]);
  return '<tr class="nv-sub"><td colspan="7"><div class="nv-subin"><dl class="nm-det">' + rows.map(x => '<dt>' + esc(x[0]) + (x[2] || '') + '</dt><dd>' + x[1] + '</dd>').join('') + '</dl></div></td></tr>';
}
function nvMadeHtml() {
  const all = (nvMade && nvMade.rows) || [];
  const n = f => nvMadeRows(all, '', f, nvSort).length;
  const seg = [['all', NV_W.all], ['failed', NV_W.failedF(n('failed'))], ['locked', NV_W.lockedF(n('locked'))], ['excluded', NV_W.excludedF(n('excluded'))]];
  let h = '<div class="nm-bar"><input type="search" id="nvMSearch" placeholder="' + esc(NV_W.madeSearch) + '" aria-label="' + esc(NV_W.madeSearch) + '" value="' + esc(nvMQ) + '" oninput="nvMadeSearch(this.value)">' +
    '<div class="st-seg">' + seg.map(x => '<button class="' + (nvMF === x[0] ? 'on' : '') + '" onclick="nvMadeFilter(\'' + x[0] + '\')">' + esc(x[1]) + '</button>').join('') + '</div><span class="nm-push"></span>' + nvBatchButtons(all) + '</div>';
  h += '<div class="nv-warn" role="status" aria-live="polite">' + nvMadeLine() + '</div>';
  const rows = nvMadeRows(all, nvMQ, nvMF, nvSort);
  if (!rows.length) return h + '<div class="nv-line">' + esc(!nvMade ? '' : all.length ? NV_W.noMadeMatch : NV_W.noneMade) + '</div>';
  const widths = { name: '15%', id: '96px', race: '12%', voice: '14%', when: '9%', status: '20%' };          // (status fits "Waiting for SkyrimNet")
  h += '<div class="nv-wrap"><table class="nv-t nm-t"><tr>' + NV_W.madeCols.map(c => '<th style="width:' + widths[c[0]] + '" aria-sort="' + (nvSort.col !== c[0] ? 'none' : nvSort.dir > 0 ? 'ascending' : 'descending') + '"><button id="nvS_' + c[0] + '" onclick="nvSortBy(\'' + c[0] + '\')">' +
    esc(c[1]) + (nvSort.col === c[0] ? (nvSort.dir > 0 ? ' ▴' : ' ▾') : '') + '</button></th>').join('') + '<th class="nm-act"></th></tr>';
  h += rows.map(r => {
    const open = nvOpenRow === r.uuid, u = '\'' + mpJsq(r.uuid) + '\'';
    return '<tr class="nm-row' + (open ? ' nm-open' : '') + '" onclick="nvRow(' + u + ')"><td class="nv-who" title="' + esc(r.name) + '"><span class="nm-ar" role="button" tabindex="0" id="nvA_' + esc(r.uuid) + '" aria-expanded="' + open + '" aria-label="' + esc(r.name) + '" onkeydown="nvRowKey(event, ' + u + ')">' + (open ? '▾' : '▸') + '</span>' + esc(r.name) + '</td>' +
      '<td>' + nvId(r.form_id) + '</td><td title="' + esc(nvRaceText(r)) + '">' + esc(nvRaceText(r)) + '</td>' +
      '<td>' + (r.voice ? '<button class="nm-pick nv-slug" title="' + esc(NV_W.pickTip) + '" onclick="event.stopPropagation(); nvPick(\'' + mpJsq(r.voice) + '\')">' + esc(r.voice) + '</button>' : '<span class="lm-muted">–</span>') + '</td>' +
      '<td>' + esc(nvWhen(r.made_at)) + '</td><td>' + nvMadeStatus(r) + '</td><td class="nm-act" onclick="event.stopPropagation()">' + nvMadeButtons(r) + '</td></tr>' + (open ? nvDetails(r) : '');
  }).join('') + '</table></div>';
  return h;
}
function nvBatchButtons(all) {
  const count = st => all.filter(r => r.status === st).length, failed = count('failed'), unmade = count('not_made');
  const btn = (id, cls, text, call, off) => '<button id="' + id + '" class="' + cls + '"' + (off ? ' disabled' : ' onclick="' + call + '"') + '>' + esc(text) + '</button>';
  return btn('nvRetryAll', 'ghost', NV_W.retryN(failed), "nvBatch('retry')", !failed) +
    (nvMade && nvMade.batch ? btn('nvBatchStop', 'ghost', NV_W.stop, 'nvBatchStop()') : btn('nvMakeAll', 'primary', NV_W.makeN(unmade), "nvBatch('make')", !unmade));
}
// The one reserved line above the table: how far a batch is, else what went wrong.
function nvMadeLine() {
  const b = nvMade && nvMade.batch, s = nvMade && nvMade.stopped;
  if (nvErr) return mpWarn(nvErr, { err: true, tag: 'span' });
  if (b) return '<span class="lm-muted">' + esc(NV_W.makingN(b)) + '</span>';
  if (s) return nvWarnLine(nvStoppedText(s));
  return nvMade && nvMade.notice ? mpWarn(nvMade.notice, { err: true, tag: 'span' }) : '';
}
function nvStoppedText(s) {          // the same words each trouble already has elsewhere on the card
  if (s.code === 'credits') return NV_W.takeCredits(nvLocalName(nvS));
  if (s.code === 'net') return NV_W.takeNet;
  if (s.code === 'key') return NV_W.key;
  if (s.code === 'unreached') return s.detail || NV_W.noVoice;
  return (nvS && nvS.line) || s.detail || NV_W.noVoice;
}
async function nvBatch(kind) {
  nvErr = '';
  try { nvA = await nvPost('/config/voice/automatic/batch', { kind: kind }); }
  catch (e) { nvErr = e.code === 'no-voice' ? ((nvS && nvS.line) || NV_W.noVoice) : e.code === 'unknown' ? '' : e.message; }
  await nvMadeLoad();
  nvDraw();
}
async function nvBatchStop() {
  try { nvA = await nvPost('/config/voice/automatic/batch/stop'); } catch (e) { nvErr = e.message; }
  await nvMadeLoad();
  nvDraw();
}
function nvRow(uuid) { nvOpenRow = nvOpenRow === uuid ? '' : uuid; nvPaint(); }
function nvRowKey(e, uuid) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); nvRow(uuid); } }
function nvSortBy(col) { nvSort = { col: col, dir: nvSort.col === col ? -nvSort.dir : col === 'when' ? -1 : 1 }; nvPaint(); }
function nvMadeSearch(v) { nvMQ = v; nvPaint(); }
function nvMadeFilter(f) { nvMF = f; nvPaint(); }
function nvPick(voice) { nvMQ = voice; nvPaint(); }
function nvViewMade(uuid) { nvTab = 'made'; nvMF = 'all'; nvMQ = ''; nvOpenRow = uuid; nvSaved = null; nvErr = ''; nvPaint(); nvLoad(); }

// ---- Exclude, Include again, Delete, another voice ----
function nvRowOf(uuid) {
  return ((nvMade && nvMade.rows) || []).find(x => x.uuid === uuid) || ((nvA && nvA.rows) || []).find(x => x.uuid === uuid) ||
    (nvNear || []).concat(nvFound || []).map(x => Object.assign({ locked: !!(x.voice || {}).locked }, x)).find(x => x.uuid === uuid) || null;
}
function nvAsk(words, uuid, then) { const r = nvRowOf(uuid) || {}; nvDlg = { kind: 'confirm', who: nvWhoId(r.name || '', r.form_id), title: words.title, body: words.body(r.name || ''), ok: words.ok, then: then }; nvBoxDraw(); }
function nvConfirm() { const then = nvDlg && nvDlg.then; nvDlg = null; nvBoxDraw(); if (then) then(); }
async function nvAct(what, uuid, extra) {
  nvErr = '';
  try { nvA = await nvPost('/config/voice/automatic/' + what, Object.assign({ uuid: uuid }, extra || {})); }
  catch (e) {
    if (e.code === 'needs-answer') { const r = nvRowOf(uuid) || {}; nvDlg = { kind: 'confirm', who: nvWhoId(r.name || '', r.form_id), title: '', body: NV_W.askBack, ok: NV_W.putAnyway, then: () => nvAct(what, uuid, Object.assign({}, extra, { anyway: true })) }; nvBoxDraw(); return; }
    nvErr = e.code === 'no-voice' ? ((nvS && nvS.line) || NV_W.noVoice) : e.code === 'partial' ? NV_W.partial : e.code === 'unknown' || e.code === 'busy' ? '' : e.message;          // (the row has moved on: the reload below shows it)
  }
  nvNearAt = 0;
  if (nvTab === 'made') await nvMadeLoad();
  nvDraw(); nvLoad();
}
function nvExclude(uuid) { const r = nvRowOf(uuid); if (r && r.locked && r.status !== 'Waiting' && r.status !== 'Designing...' && r.status !== 'not_made') return nvAsk(NV_W.askExclude, uuid, () => nvAct('exclude', uuid)); return nvAct('exclude', uuid); }
function nvAskDelete(uuid) {
  const r = nvRowOf(uuid) || {}, st = r.status, off = nvMode(nvA) === 'off';
  const words = st === 'excluded' && !r.saved ? NV_W.askRemoveExcluded :          // (excluded rows are never in SkyrimNet; Delete forgets the exclusion with the row)
    st === 'not_made' || st === 'failed' ? Object.assign({}, NV_W.askRemove, { body: n => NV_W.askRemove.body(n, off) }) : NV_W.askDelete;          // (neither state has a voice of ours in SkyrimNet: one that does reads Ready)
  nvAsk(words, uuid, () => nvAct('delete', uuid));
}
function nvPutBack(uuid) { const r = nvRowOf(uuid); if (r && r.locked) return nvAsk(NV_W.askPutBack, uuid, () => nvAct('exclude', uuid)); return nvAct('exclude', uuid); }

function nvCustomHtml(a, s) {
  const rows = nvQ ? nvFound : nvNear;
  let h = '<p class="vc-csub" style="margin:0 0 8px">' + esc(NV_W.customSub) + '</p><div class="nv-find"><b>' + esc(NV_W.find) + '</b>' +
    '<input type="text" id="nvSearch" placeholder="' + esc(NV_W.search) + '" aria-label="' + esc(NV_W.search) + '" value="' + esc(nvQ) + '" oninput="nvSearchTyped(this.value)"><span class="lm-muted">' + esc(NV_W.or) + '</span>' +
    '<div class="st-seg"><button class="' + (nvFindBy === 'near' ? 'on' : '') + '" onclick="nvFindMode(\'near\')">' + esc(NV_W.near) + '</button><button class="' + (nvFindBy === 'voice' ? 'on' : '') + '" onclick="nvFindMode(\'voice\')">' + esc(NV_W.byVoice) + '</button></div></div>';
  const saved = nvSaved && Date.now() < nvSaved.until ? esc(NV_W.savedLine) + ' · <button class="nm-link" onclick="nvViewMade(\'' + mpJsq(nvSaved.uuid) + '\')">' + esc(NV_W.viewMade) + '</button>' : '';
  const down = nvLineDown();
  if (down) nvRetryArm();
  const file = s && s.designFile && nvWhere(a, s).where !== 'cloud' ? s.designFile : null;
  h += '<div class="nv-warn" role="status">' + (nvErr ? mpWarn(nvErr, { err: true, tag: 'span' }) : down ? mpWarn(NV_W.down, { tag: 'span' }) : saved || (file ? nvFileLine(file) : '')) + '</div>';
  if (nvFindBy === 'voice' && !nvQ) return h + nvGameVoicesHtml();
  if (rows && rows.length) {
    h += '<div class="nv-wrap"><table class="nv-t"><tr><th>' + esc(NV_W.customCols[0]) + '</th><th class="nv-idc">' + esc(NV_W.customCols[1]) + '</th><th>' + esc(NV_W.customCols[2]) + '</th><th class="nv-act2"></th></tr>' + rows.map(r => {
      const v = r.voice || {}, game = v.kind === 'game';
      const slug = String(v.label || '').replace(/^Game voice\s*/, '');
      const cell = game ? opDot('none') + esc(NV_W.game('')) + (slug ? ' <button class="nv-slug nv-vlink" onclick="nvGoVoice(\'' + mpJsq(slug) + '\')">' + esc(slug) + '</button>' : '') :
        v.kind === 'ours' ? opDot('on') + esc(NV_W.ours + (v.locked ? ' · ' + NV_W.locked : '')) : v.kind === 'excluded' ? opDot('idle') + esc(NV_W.stExcluded) : v.kind === 'theirs' ? opDot('idle') + esc(NV_W.theirs) : '<span class="lm-muted">–</span>';
      const bin = v.kind === 'ours' && v.opId ? '<button class="ghost" title="' + esc(NV_W.putBack) + '" aria-label="' + esc(NV_W.putBack) + '" onclick="nvPutBack(\'' + mpJsq(r.uuid) + '\')">' + NV_TRASH + '</button>' : '';
      return '<tr><td class="nv-who" title="' + esc(r.name) + '">' + esc(r.name) + '</td><td>' + nvId(r.form_id) + '</td><td>' + cell + '</td><td class="nv-act2"><button class="' + (game ? 'primary' : 'ghost') + '" onclick="nvOpenMake(\'' + mpJsq(r.uuid) + '\')">' + esc(NV_W.makeVoice) + '</button>' + bin + '</td></tr>';
    }).join('') + '</table></div>';
  } else h += '<div class="nv-line">' + esc(nvDown ? '' : nvQ ? (nvFound ? NV_W.noMatch : '') : (nvNear ? NV_W.nobody : '')) + '</div>';
  return h;
}

function nvGVDown() { return !!(nvGV && nvGV.state === 'failed' && nvGV.code === 'unreachable'); }
// ---- the "SkyrimNet isn't running" line clears by itself ----
// The Voice tab's own refresh holds still while the search box has the keyboard, and never asks a failed search or voice read again, so the line has its own quiet retry:
// armed by drawing the line, one try at a time, ended once the line is gone or off the screen. A hidden browser tab or an open dialog only waits.
function nvLineDown() { return nvDown || (nvFindBy === 'voice' && !nvQ && nvGVDown()); }
function nvRetryArm(ms) { if (!nvRetryTimer && !nvRetryBusy) nvRetryTimer = setTimeout(nvRetry, ms || nvRetryMs); }
async function nvRetry() {
  nvRetryTimer = null;
  if (nvFindBy !== 'voice' || nvQ) nvRetryRead = false;
  const el = document.getElementById('nvCard');
  if (!el || el.offsetParent === null || nvTab !== 'custom' || !(nvRetryRead || (nvLineDown() && !nvErr))) { nvRetryRead = false; return; }
  if (!document.hidden && !nvDlg) {
    nvRetryBusy = true;
    try { if (await nvRetryOnce()) nvRetryPaint(); } catch (e) {}
    nvRetryBusy = false;
  }
  nvRetryArm(nvRetryRead ? Math.min(1500, nvRetryMs) : 0);
}
async function nvRetryOnce() {          // true when there is something new to draw
  if (nvRetryRead) { await nvGVLoad(); nvRetryRead = !!nvGV && nvGV.state === 'reading'; return true; }          // (follow the read it started)
  const q = nvQ, search = q.length >= 2;
  const r = await fetchWithin(search ? '/config/custom-voice/search?q=' + encodeURIComponent(q) : '/config/custom-voice/near');
  const d = await r.json();
  if (q !== nvQ || (!r.ok && d.code === 'unreachable')) return false;          // (still down, or the box has changed: leave the page as it is)
  if (search) { nvFound = r.ok ? d.rows || [] : null; nvErr = r.ok ? '' : d.detail || ''; }
  else if (r.ok) nvNear = d.rows;
  nvDown = false;
  if (r.ok && nvFindBy === 'voice' && !q && nvGVDown()) { nvGV = await nvPost('/config/game-voices/read', {}); nvRetryRead = true; }          // (only once it answers: a read while it is down would flash "Reading voices...")
  return true;
}
function nvRetryPaint() {          // the search box stays exactly as it was: its words (a trailing space too) and what is selected
  const box = document.getElementById('nvSearch'), was = box && document.activeElement === box ? [box.value, box.selectionStart, box.selectionEnd] : null;
  nvPaint();
  const b = was && document.getElementById('nvSearch');
  if (b) { b.value = was[0]; try { b.setSelectionRange(was[1], was[2]); } catch (e) {} }
}
function nvGameVoicesHtml() {
  const g = nvGV;
  let st = '', body = '';
  if (!g || g.state === 'idle' || g.state === 'reading') {
    st = '<b>' + esc(NV_W.gvReading) + '</b>' + (g && g.total ? '<span class="lm-muted">' + esc(NV_W.gvProgress(g.done, g.total)) + '</span>' : '') + '<button class="ghost" onclick="nvGVCancel()">' + esc(NV_W.gvCancel) + '</button>';
  } else if (g.state === 'failed') {
    st = (nvGVDown() ? '' : mpWarn(g.error, { err: true, tag: 'span' })) + '<button class="ghost" onclick="nvGVRead()">' + esc(NV_W.gvAgain) + '</button>';
  } else {
    const n = g.voices.reduce((a, v) => a + v.count, 0);
    st = '<span>' + (g.state === 'stopped' ? esc(NV_W.gvStopped(g.done, g.total)) : n ? esc(NV_W.gvDone(n, g.voices.length)) : esc(NV_W.gvNone)) + '</span><button class="ghost" onclick="nvGVRead()">' + esc(NV_W.gvAgain) + '</button>';
  }
  const h = '<div class="nv-gvs">' + st + '</div><div class="nv-hint lm-muted" style="font-size:0.82rem;margin:2px 0 0">' + esc(NV_W.gvNote) + '</div>';
  if (g && g.voices && g.voices.length) {
    let last = '';
    body = '<div class="nv-wrap"><table class="nv-t"><tr><th>' + esc(NV_W.gvCols[0]) + '</th><th>' + esc(NV_W.gvCols[1]) + '</th><th class="nv-act"></th></tr>' + [...g.voices].sort((a, b) => ['Female', 'Male', 'Other'].indexOf(a.group) - ['Female', 'Male', 'Other'].indexOf(b.group)).map(v => {
      let r = '';
      if (v.group !== last) { last = v.group; r += '<tr class="nv-grp"><td colspan="3">' + esc(NV_W.gvGroups[v.group] || v.group) + '</td></tr>'; }
      const open = nvGVOpen.toLowerCase() === String(v.voice).toLowerCase();
      const names = v.count === 1 ? esc(NV_W.gvOnly(v.npcs[0].name)) : v.npcs.slice(0, 2).map(n => esc(n.name)).join(', ') + (v.count > 2 ? '<span class="nv-count">+' + (v.count - 2) + '</span>' : '');
      r += '<tr class="nv-vrow' + (open ? ' open' : '') + '" data-gv="' + esc(String(v.voice).toLowerCase()) + '" onclick="nvGVToggle(\'' + mpJsq(v.voice) + '\')"><td><code class="nv-slug">' + esc(v.voice) + '</code></td><td title="' + esc(v.npcs.map(n => n.name).join(', ')) + '">' + names + '</td><td class="nv-act"><button class="ghost" aria-expanded="' + open + '">' + esc(open ? NV_W.gvHide : NV_W.gvShow) + '</button></td></tr>';          // (the button's press reaches the row: one way in, mouse and keyboard)
      if (open) {
        r += '<tr class="nv-sub"><td colspan="3"><div class="nv-subin"><div class="nv-kick">' + nvBold(v.count === 1 ? NV_W.gvOne(v.voice) : NV_W.gvOn(v.count, v.voice)) + '</div><table class="nv-t" style="margin-top:6px">' + v.npcs.map(n =>
          '<tr><td class="nv-who" title="' + esc(n.name) + '">' + esc(n.name) + '</td><td class="nv-idc">' + nvId(n.form_id) + '</td><td>' + esc(nvRaceText(n)) + '</td><td class="lm-muted">' + esc(n.location) + '</td><td class="nv-gst">' +
          (n.status === 'ours' ? opDot('on') + esc(NV_W.ours + (n.locked ? ' · ' + NV_W.locked : '')) : n.status === 'excluded' ? opDot('idle') + esc(NV_W.stExcluded) : opDot('none') + esc(NV_W.game(''))) + '</td><td class="nv-act2"><button class="' + (n.status === 'game' ? 'primary' : 'ghost') + '" onclick="nvOpenMake(\'' + mpJsq(n.uuid) + '\')">' + esc(NV_W.makeVoice) + '</button></td></tr>').join('') + '</table></div></td></tr>';
      }
      return r;
    }).join('') + '</table></div>';
  }
  return h + body;
}
async function nvGVLoad() {
  try {
    const r = await fetchWithin('/config/game-voices');
    if (r.ok) nvGV = await r.json();
    if (nvGV && nvGV.state === 'idle') nvGV = await nvPost('/config/game-voices/read', {});
  } catch (e) {}
  if (nvGV && nvGV.state === 'reading' && !nvGVTimer) nvGVTimer = setTimeout(() => { nvGVTimer = null; if (!document.hidden) nvLoad(); }, 1500);          // (look again while it reads)
}
async function nvGVRead() { try { nvGV = await nvPost('/config/game-voices/read', {}); } catch (e) { nvErr = e.message; } nvDraw(); }
async function nvGVCancel() { try { nvGV = await nvPost('/config/game-voices/cancel', {}); } catch (e) { nvErr = e.message; } nvDraw(); }
function nvGVToggle(v) {
  nvGVOpen = nvGVOpen.toLowerCase() === v.toLowerCase() ? '' : v;
  nvDraw();
  const row = Array.from(document.querySelectorAll ? document.querySelectorAll('#nvCard tr.nv-vrow') : []).find(r => r.dataset.gv === v.toLowerCase());
  if (row) row.querySelector('button').focus({ preventScroll: true });          // (the card was drawn again: the keyboard stays on this row)
}
// A game voice's name in Near you or the search results: By game voice, with that voice open (reading the voices first if needed; one that is not in the list just shows the list).
function nvGoVoice(v) { nvGVOpen = v; nvGVJump = true; nvFindMode('voice'); }
function nvFindMode(m) { nvFindBy = m; nvQ = ''; nvFound = null; nvErr = ''; nvNearAt = 0; nvDraw(); nvLoad(); }

// ---- actions on the card ----
function nvShowTab(t) { nvTab = t; nvErr = ''; if (t === 'custom') nvNearAt = 0; nvDraw(); nvLoad(); }          // (Voices made reads its list in nvLoad)
async function nvSetWhere(w) {
  if (nvS && w === 'cloud' && !nvS.cloudReady) return;
  nvErr = '';
  try { nvA = await nvPost('/config/voice/automatic/where', { where: w }); } catch (e) { nvErr = e.message; }
  nvDraw();
}
async function nvSetDevice(id) {
  nvErr = '';
  try { nvA = await nvPost('/config/voice/automatic/where', { where: 'device', device: id }); } catch (e) { nvErr = e.message; }
  nvDraw(); nvLoad();
}
async function nvSetCloudIfNeeded(on) {
  nvErr = '';
  try { nvA = await nvPost('/config/voice/automatic/cloud-if-needed', { on: on }); } catch (e) { nvErr = e.message; }
  nvDraw();
}
async function nvTurn(mode) {
  if (!nvA || nvMode(nvA) === mode) return;
  nvErr = '';
  if (mode === 'on') { const f = nvFirstFor(nvA, nvS); if (f) { nvDlg = { kind: 'first', f: f }; nvBoxDraw(); return; } }
  try { nvA = await nvPost('/config/voice/automatic/mode', { mode: mode }); } catch (e) { nvErr = e.message; }
  nvDraw();
}
async function nvConfirmFirst() {
  const w = nvWhere(nvA, nvS).where;
  nvDlg = null; nvBoxDraw();
  try { nvS = await nvPost('/config/npc-voices/first', { where: w }); nvA = await nvPost('/config/voice/automatic/mode', { mode: 'on' }); } catch (e) { nvErr = e.message; }
  nvDraw();
}
function nvStop() { if (nvAudio) { try { nvAudio.pause(); } catch (e) {} } nvAudio = null; nvPlaying = ''; }
async function nvPlayUrl(key, url, post) {
  if (nvPlaying === key) { nvStop(); nvDraw(); nvBoxDraw(); return; }
  nvStop(); nvPlaying = key; nvDraw(); nvBoxDraw();
  try {
    const r = post ? await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-MultiProxy': '1' }, body: JSON.stringify(post) }) : await fetch(url);
    if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(d.detail || "Playback failed · The voice couldn't play that."); }
    const blob = await r.blob();
    if (nvPlaying !== key) return;
    nvAudio = new Audio(URL.createObjectURL(blob));
    nvAudio.onended = () => { if (nvPlaying === key) { nvPlaying = ''; nvAudio = null; nvDraw(); nvBoxDraw(); } };
    await nvAudio.play();
  } catch (e) { if (nvPlaying === key) { nvPlaying = ''; nvErr = e.message; } }
  nvDraw(); nvBoxDraw();
}
function nvPlay(uuid) { return nvPlayUrl(uuid, '/config/npc-voices/play', { uuid: uuid }); }

// ---- Custom voice: find ----
function nvSearchTyped(v) {
  nvQ = v.trim();
  clearTimeout(nvTimer);
  if (nvQ.length < 2) { nvFound = null; return; }
  nvTimer = setTimeout(async () => {
    try { const r = await fetch('/config/custom-voice/search?q=' + encodeURIComponent(nvQ)); const d = await r.json().catch(() => ({})); if (!r.ok) { const e = new Error(d.detail || ''); e.code = d.code; throw e; } nvFound = d.rows || []; nvErr = ''; nvDown = false; }
    catch (e) { nvFound = null; nvDown = e.code === 'unreachable'; nvErr = nvDown ? '' : e.message; }
    nvDrawKeepFocus();
  }, 300);
}
function nvDrawKeepFocus() { const el = document.getElementById('nvCard'); if (!el) return; const box = document.getElementById('nvSearch'), pos = box ? box.selectionStart : 0; el.outerHTML = nvCardHtml(); const b = document.getElementById('nvSearch'); if (b && box) { b.focus(); try { b.setSelectionRange(pos, pos); } catch (e) {} } }
function nvClearSearch() { nvQ = ''; nvFound = null; nvNearAt = 0; nvDraw(); nvLoad(); }
// ---- dialogs (one box on the page, like Fix this voice's) ----
function nvBox() {
  let box = document.getElementById('nvModalBox');
  if (!box) {
    box = document.createElement('div'); box.id = 'nvModalBox'; box.className = 'op-modal'; box.style.display = 'none';
    box.addEventListener('click', e => { if (e.target === box && !nvStays(nvDlg)) nvClose(); });
    document.body.appendChild(box);
  }
  return box;
}
// Typed words or takes would be lost: only its own buttons close it (a click outside does nothing, and Escape is not wired).
function nvStays(d) { return !!(d && (d.kind === 'make' || d.kind === 'set' || d.back)); }
function nvClose() { nvStop(); if (nvDlg && nvDlg.back) { nvDlg = nvDlg.back; nvBoxDraw(); return; } if (nvDlg && nvDlg.poll) clearTimeout(nvDlg.poll); nvDlg = null; nvBoxDraw(); nvDraw(); }
function nvBoxDraw() {
  const box = nvBox();
  if (!nvDlg) { box.style.display = 'none'; box.innerHTML = ''; return; }
  box.style.display = 'flex';
  const d = nvDlg;
  if (box.toggleAttribute) box.toggleAttribute('data-stay', nvStays(d));
  if (d.kind === 'make') { if (!d.fresh) nvSaveFields(); d.fresh = false; }          // (fresh: values we just filled in; the boxes on screen are still the old ones)
  const ft = (left, right) => '<div class="vc-ft nv-ft">' + left + right + '</div>';
  let h;
  if (d.kind === 'first') {
    h = '<div class="vc-dialog nv-dialog" role="dialog" aria-modal="true" aria-labelledby="nvT" tabindex="-1"><div class="nv-kick">' + esc(NV_W.title) + '</div><h3 id="nvT">' + esc(d.f.title) + '</h3>' +
      '<p>' + esc(d.f.lead) + '</p><ul>' + d.f.items.map(i => '<li>' + nvBold(i) + '</li>').join('') + '</ul><div class="nv-bar">' + nvBold(NV_W.firstWrites) + '</div>' +
      ft('<button class="ghost" onclick="nvClose()">' + esc(NV_W.notNow) + '</button>', '<button class="primary" onclick="nvConfirmFirst()">' + esc(NV_W.turnOn) + '</button>') + '</div>';
  } else if (d.kind === 'confirm') {
    h = '<div class="vc-dialog nv-dialog" role="dialog" aria-modal="true" tabindex="-1"><div class="nv-kick">' + esc(d.who) + '</div>' + (d.title ? '<h3>' + esc(d.title) + '</h3><p>' + nvBold(d.body) + '</p>' : mpWarn(d.body, { tag: 'div' })) +
      ft('<button class="ghost" onclick="nvClose()">' + esc(NV_W.cancel) + '</button>', '<button class="danger-subtle" onclick="nvConfirm()">' + esc(d.ok) + '</button>') + '</div>';
  } else if (d.kind === 'set') {
    const r = d.row;
    h = '<div class="vc-dialog nv-dialog" role="dialog" aria-modal="true" aria-labelledby="nvT" tabindex="-1"><div class="nv-kick">' + esc(nvWhoId(r.name, r.form_id)) + '</div><h3 id="nvT">' + esc(NV_W.setTitle) + '</h3>' +
      '<div><b>' + esc(NV_W.madeFrom) + '</b><textarea id="nvFrom" rows="3" maxlength="1000" aria-label="' + esc(NV_W.madeFrom) + '" oninput="nvDlg.from = this.value">' + esc(d.from) + '</textarea><div class="nv-hint">' + esc(NV_W.madeFromHint) + '</div></div>' +
      '<div><b>' + esc(NV_W.expressive) + '</b><div style="margin:6px 0"><div class="st-seg"><button class="' + (d.choose ? '' : 'on') + '" onclick="nvSetChoose(false)">' + esc(NV_W.general) + '</button><button class="' + (d.choose ? 'on' : '') + '" onclick="nvSetChoose(true)">' + esc(NV_W.choose) + '</button></div></div>' +
      (d.choose ? '<div class="nv-slider"><span class="lm-muted">1</span><input type="range" min="1" max="10" step="1" id="nvStr" value="' + d.strength + '" oninput="nvDlg.strength = Number(this.value); document.getElementById(\'nvStrN\').textContent = this.value"><span class="lm-muted">10</span><b id="nvStrN">' + d.strength + '</b></div>' : '') +
      '<div class="nv-hint">' + esc(NV_W.expressiveHint(r.name)) + '</div></div>' + nvVolumeRow(d) +
      '<label style="display:flex;gap:10px;align-items:flex-start;margin:10px 0"><input type="checkbox" id="nvOpt"' + (d.opt ? ' checked' : '') + ' style="margin-top:4px" onchange="nvDlg.opt = this.checked"><span><b>' + esc(NV_W.lock) + '</b><br><span class="nv-hint">' + esc(NV_W.lockSub) + '</span></span></label>' +
      '<div class="nv-warn">' + (d.warn ? mpWarn(d.warn, { err: true, tag: 'span' }) : '') + '</div>' +
      ft('<button class="ghost" onclick="nvClose()">' + esc(NV_W.cancel) + '</button>', '<span><button class="ghost"' + (d.busy || r.status === 'getting' ? ' disabled title="' + esc(NV_W.notReady) + '"' : '') + ' onclick="nvSaveSet(true)">' + esc(NV_W.saveRemake) + '</button> ' +
        '<button class="primary"' + (d.busy ? ' disabled' : '') + ' onclick="nvSaveSet(false)">' + esc(NV_W.save) + '</button></span>') + '</div>';
  } else {
    h = nvMakeHtml(d);
  }
  const was = box.firstElementChild, top = was ? was.scrollTop : 0;
  box.innerHTML = h;
  if (top && box.firstElementChild) box.firstElementChild.scrollTop = top;          // (a take arriving does not jump the pop-up back to its top)
}
function nvSaveFields() { const g = id => document.getElementById(id); const d = nvDlg; if (g('nvDesc')) d.description = g('nvDesc').value; if (g('nvLine')) d.line = g('nvLine').value; if (g('nvAcc')) d.accent = g('nvAcc').value; if (g('nvTk')) d.nTakes = Number(g('nvTk').value) || 3; }
// ---- the ⚙ dialog ----
function nvOpenSet(uuid) {
  const r = ((nvMade && nvMade.rows) || []).find(x => x.uuid === uuid);
  if (!r) return;
  nvDlg = { kind: 'set', row: r, from: r.description || '', choose: r.strength != null, strength: r.strength != null ? r.strength : (vcOv && vcOv.emotionStrength) || HE_DEFAULT, volCustom: r.volume != null, volStep: r.volume != null ? r.volume : (vcOv && vcOv.volume && vcOv.volume.step) || 5, opt: !!r.locked, warn: '', busy: false };
  nvBoxDraw();
}
function nvSetChoose(c) { nvDlg.choose = c; nvBoxDraw(); }
// Voice volume (voice_volume_ui.py): this voice's own step, or the same as the other voices. Greyed in place, with the reason on hover, while Even out voices is Off.
function nvVolumeOff() { return !!(vcOv && vcOv.volume && vcOv.volume.on === false); }
function nvVolumeRow(d) {
  const off = nvVolumeOff(), W = NV_W, r = d.row, custom = d.volCustom && !off;
  const seg = '<div class="st-seg"' + (off ? ' style="opacity:.45"' : '') + '><button class="' + (custom ? '' : 'on') + '"' + (off ? ' disabled' : '') + ' onclick="nvSetVolChoose(false)">' + esc(W.volSame) + '</button><button class="' + (custom ? 'on' : '') + '"' + (off ? ' disabled' : '') + ' onclick="nvSetVolChoose(true)">' + esc(W.volCustom) + '</button></div>';
  const slider = custom ? vvSlider('nvVol', W.volume, d.volStep, '', ' oninput="nvDlg.volStep = Number(this.value); vvMove(this)"') +
    '<div class="vv-scale"><span>' + esc(W.volQuiet) + '</span><span>' + esc(W.volNormal) + '</span><span>' + esc(W.volLoud) + '</span></div>' : '';
  const body = '<div><b>' + esc(W.volume) + '</b><div style="margin:6px 0">' + seg + '</div>' + slider + '<div class="nv-hint">' + esc(W.volHint(r.name)) + '</div></div>';
  return off ? '<span title="' + esc(W.volOff) + '">' + body + '</span>' : body;
}
function nvSetVolChoose(c) { nvDlg.volCustom = c; nvBoxDraw(); }
async function nvSaveSet(remake) {
  const d = nvDlg, r = d.row;
  d.busy = true; d.warn = ''; nvBoxDraw();
  try {
    await nvPost('/config/voice/automatic/strength', { uuid: r.uuid, strength: d.choose ? d.strength : null });
    if (!nvVolumeOff()) await nvPost('/config/voice/automatic/volume', { uuid: r.uuid, volume: d.volCustom ? d.volStep : null });          // (Off: the voice keeps the choice it had)
    nvA = await nvPost('/config/voice/automatic/locked', { uuid: r.uuid, locked: !!d.opt });
    if (remake) nvA = await nvPost('/config/voice/automatic/remake', { uuid: r.uuid, description: d.from });
    nvDlg = null; nvBoxDraw(); await nvMadeLoad(); nvDraw();
  } catch (e) { d.busy = false; d.warn = e.code === 'no-voice' ? ((nvS && nvS.line) || NV_W.noVoice) : e.code === 'busy' || e.code === 'unknown' ? NV_W.notReady : e.message; nvBoxDraw(); }
}
// ---- the details dialog (Custom voice) ----
async function nvOpenMake(uuid) {
  const mine = nvDlg = { kind: 'make', uuid: uuid, loading: true, form_id: '', locked: false, name: '', description: '', line: '', accent: 'Default', accents: ['Default'], nTakes: 3, blocked: '', warn: '', takes: [], job: null, busy: false, bio: false, max: 500 };
  nvBoxDraw();
  try {
    const r = await fetch('/config/custom-voice/npc?uuid=' + encodeURIComponent(uuid)); const d = await r.json();
    if (nvDlg !== mine) return;
    Object.assign(mine, { loading: false, form_id: d.form_id || '', locked: !!d.locked, name: d.name || '', description: d.description || '', line: d.line || '', accents: d.accents || ['Default'], nTakes: d.takes || 3, blocked: d.blocked || '', max: d.descriptionMax || 500, cloud: !!d.cloud, hasClip: !!d.hasClip, ai: !!d.ai, descAuto: d.description || '', descFrom: d.descriptionFrom || null, lineAuto: d.line || '', fresh: true });          // (…Auto: what MultiProxy put there, so the player's own words can be told apart)
    const L = d.last;          // takes made or being made before the pop-up was closed: shown again, with the words they were made from
    if (L) Object.assign(mine, { description: L.description, line: L.line, accent: L.accent, nTakes: L.nTakes, job: L.job, takes: L.takes });
    if (L && typeof L.filled === 'string') Object.assign(mine, { descAuto: L.filled, descFrom: L.filledFrom || null });
  } catch (e) { if (nvDlg !== mine) return; mine.loading = false; mine.blocked = NV_W.cantReach; }
  nvBoxDraw();
  if (mine.takes.some(t => t.state === 'waiting' || t.state === 'making')) nvPollJob();
}
function nvMakeHtml(d) {
  const n = esc(d.name || '…'), cloud = !!d.cloud, working = d.job && d.takes.some(t => t.state === 'waiting' || t.state === 'making');
  const dis = d.blocked || d.loading ? ' disabled' : '';
  let h = '<div class="vc-dialog nv-dialog" role="dialog" aria-modal="true" aria-labelledby="nvT" tabindex="-1" style="max-height:92vh;overflow:auto"><div class="nv-kick">' + esc(nvWhoId(d.name || '…', d.form_id)) + '</div><h3 id="nvT">' + esc(NV_W.makeFor(d.name || '')) + '</h3>' +
    '<div class="nv-dh"><b>' + esc(NV_W.like(d.name || '')) + '</b><span class="nv-btns">' + nvAiButton(d, 'desc') + '<button class="ghost" title="' + esc(NV_W.fromBioTip(d.name || '')) + '"' + (dis || d.drafting ? ' disabled' : '') + ' onclick="nvBio()">' + NV_BOOK + esc(NV_W.fromBio) + '</button></span></div>' +
    '<textarea id="nvDesc" rows="3" maxlength="' + d.max + '"' + dis + ' aria-label="' + esc(NV_W.like(d.name || '')) + '">' + esc(d.description) + '</textarea>' + nvUnder(d, 'desc', NV_W.likeHint) +
    '<div><div class="nv-dh nv-linehead"><b>' + esc(NV_W.lineHead) + '</b><span class="nv-btns">' + nvAiButton(d, 'line') + '</span></div><textarea id="nvLine" rows="3"' + dis + ' aria-label="' + esc(NV_W.lineHead) + '">' + esc(d.line) + '</textarea>' + nvUnder(d, 'line', NV_W.lineHint + (cloud ? NV_W.lineCredits(nvMakerName(nvS)) : '')) + '</div>' +
    '<div class="nv-row"><span><b>' + esc(NV_W.accent) + '</b> <select id="nvAcc"' + dis + '>' + d.accents.map(a => '<option' + (a === d.accent ? ' selected' : '') + '>' + esc(a) + '</option>').join('') + '</select></span>' +
    '<span><b>' + esc(NV_W.takes) + '</b> <select id="nvTk"' + dis + ' onchange="nvSaveFields(); nvBoxDraw()">' + [1, 2, 3].map(k => '<option' + (k === d.nTakes ? ' selected' : '') + '>' + k + '</option>').join('') + '</select></span>' +
    '<button class="primary nv-gen"' + (dis || working ? ' disabled' : '') + ' onclick="nvMakeTakes()">' + esc(working ? NV_W.makingTakes : NV_W.makeTakes(d.nTakes)) + '</button></div>';
  if (d.takes.length) {
    h += '<div class="nv-wrap"><table class="nv-t nv-takes"><tr><th>' + esc(NV_W.takeCols[0]) + '</th><th class="nv-act2" style="width:190px"></th></tr>' + d.takes.map((t, i) => {
      const first = d.takes.findIndex(x => x.state === 'ready') === i;
      let c = '<span class="lm-muted">–</span>', lab = esc(NV_W.take(i + 1));
      if (t.state === 'ready') c = '<button class="ghost" aria-label="' + esc(NV_W.play) + '" onclick="nvPlayUrl(\'take:' + mpJsq(t.id) + '\', \'/config/custom-voice/take?id=' + encodeURIComponent(t.id) + '\')">' + (nvPlaying === 'take:' + t.id ? '■' : '▶') + '</button>' +
        '<button class="' + (first ? 'primary' : 'ghost') + '"' + (d.busy ? ' disabled' : '') + ' onclick="nvKeep(\'' + mpJsq(t.id) + '\')">' + esc(NV_W.keep) + '</button>';
      else if (t.state === 'making') lab += ' <span class="ql-ring" aria-hidden="true"></span><span class="lm-muted">' + esc(NV_W.making) + '</span>';
      else if (t.state === 'waiting') lab += ' <span class="lm-muted">' + esc(NV_W.waiting) + '</span>';
      else if (t.state === 'expired') lab += ' <span class="lm-muted">' + esc(NV_W.gone) + '</span>';
      else if (t.state === 'failed') return '<tr><td colspan="2"><div class="nv-fail"><span>' + lab + '</span>' + nvWarnLine(nvTakeTrouble(t)) + '</div></td></tr>';          // (the whole width: it has no buttons)
      return '<tr><td>' + lab + '</td><td class="nv-act2" style="width:190px">' + c + '</td></tr>';
    }).join('') + '</table></div>';
  }
  h += '<div class="nv-hint">' + esc(NV_W.undoLine(d.name || '', d.hasClip)) + '</div><div class="nv-warn" role="status" aria-live="polite">' + (d.blocked || d.warn ? mpWarn(d.blocked || d.warn, { tag: 'span' }) : '') + '</div>' +
    '<div class="vc-ft nv-ft"><button class="ghost" onclick="nvClose()">' + esc(NV_W.close) + '</button></div></div>';
  return h;
}
// Why a take failed. A take is not retried by itself, so these do not promise that voices carry on (Automatic voices' words do).
function nvTakeTrouble(t) { return t.trouble === 'credits' ? NV_W.takeCredits(nvLocalName(nvS)) : t.trouble === 'net' ? NV_W.takeNet : t.trouble === 'key' ? NV_W.key : t.detail; }
// ---- Draft with AI, Rewrite line, Undo ----
const NV_FIELD = { desc: 'description', line: 'line' }, NV_BUSY = { desc: 'drafting', line: 'rewriting' };
function nvAiButton(d, what) {
  const label = what === 'desc' ? NV_W.draftAi : NV_W.rewrite, busy = !!d[NV_BUSY[what]], off = !d.loading && !d.blocked && !d.ai;
  const b = '<button id="nvAi_' + what + '" class="ghost uc-btn nv-ai" data-alt="' + esc(label) + '" onclick="nvDraft(\'' + what + '\')"' + (d.loading || d.blocked || !d.ai || busy ? ' disabled' : '') + '><span>' +
    (busy ? '<span class="ql-ring" aria-hidden="true"></span>' + esc(NV_W.drafting) : esc(label)) + '</span></button>';
  return off ? '<span class="nv-aitip" tabindex="0" data-tip="' + esc(NV_W.aiOff) + '" aria-label="' + esc(label + '. ' + NV_W.aiOff) + '">' + b + '</span>' : b;
}
function nvUnder(d, what, hint) {          // the line under a box: its hint (with Undo after a replaced text of the player's), or why the draft failed, in the same space
  const why = d[what + 'Fail'];
  if (why) return '<div class="nv-hint nv-under" role="status">⚠️ ' + mpWarnText((what === 'desc' ? NV_W.descFail : NV_W.lineFail)(why)) + '</div>';
  return '<div class="nv-hint nv-under">' + esc(hint) + (d[what + 'Undo'] != null ? ' <button class="nm-link" onclick="nvUndo(\'' + what + '\')">' + esc(NV_W.undo) + '</button>' : '') + '</div>';
}
function nvFill(d, what, text, from) {          // put our words in a box; the player's own, when they are replaced, are kept for one Undo
  const f = NV_FIELD[what], now = d[f] || '';
  if (now.trim() && now !== d[what + 'Auto'] && now !== text) { d[what + 'Undo'] = now; if (what === 'desc') d.undoOver = { auto: d.descAuto, from: d.descFrom }; }
  d[f] = d[what + 'Auto'] = text;
  if (what === 'desc') d.descFrom = from || null;
}
function nvAiDraw(d) {          // draw the pop-up again from `d` (read the boxes first), leaving the keyboard where it was
  d.fresh = true;
  if (nvDlg !== d) return;          // (a question is in front of it: it is drawn when that closes)
  const ae = document.activeElement, id = ae && ae.id && ae.id.indexOf('nv') === 0 ? ae.id : '', a = id ? ae.selectionStart : null, b = id ? ae.selectionEnd : null;
  nvBoxDraw();
  const el = id && document.getElementById(id);
  if (el && !el.disabled) { el.focus(); try { if (a != null) el.setSelectionRange(a, b); } catch (e) {} }
}
async function nvDraft(what) {
  const d = nvDlg, busy = NV_BUSY[what];
  if (!d || d.kind !== 'make' || d.blocked || d.loading || !d.ai || d[busy]) return;
  nvSaveFields(); d[busy] = true; d[what + 'Fail'] = ''; nvAiDraw(d);
  let r;
  try { r = await nvPost('/config/custom-voice/draft', { uuid: d.uuid, what: NV_FIELD[what], description: d.description }); } catch (e) { r = { reason: NV_W.noProxy }; }
  if (nvDlg !== d && !(nvDlg && nvDlg.back === d)) return;          // (the pop-up was closed)
  if (nvDlg === d) nvSaveFields();          // (keep what was typed while it wrote)
  d[busy] = false;
  if (r.text) nvFill(d, what, r.text, 'ai'); else d[what + 'Fail'] = r.reason || NV_W.noProxy;
  nvAiDraw(d);
}
function nvUndo(what) {
  const d = nvDlg; if (!d || d[what + 'Undo'] == null) return;
  nvSaveFields(); d[NV_FIELD[what]] = d[what + 'Undo']; d[what + 'Undo'] = null;
  if (what === 'desc' && d.undoOver) { d.descAuto = d.undoOver.auto; d.descFrom = d.undoOver.from; }          // (their words are back, and what they were changed from)
  nvAiDraw(d);
}
async function nvBio() {
  const d = nvDlg; if (!d || d.blocked || d.drafting) return;
  nvSaveFields(); d.warn = ''; d.descFail = '';
  let filled = null, from = null;
  try { const r = await nvPost('/config/custom-voice/bio', { uuid: d.uuid }); if (r.detail) d.warn = r.detail; else { filled = r.description; from = r.from; } } catch (e) { d.warn = e.message; }
  if (nvDlg !== d) return;
  nvSaveFields();          // (keep what was typed while it looked)
  if (filled != null) nvFill(d, 'desc', filled, from);
  d.fresh = true;
  nvBoxDraw();
}
async function nvMakeTakes() {
  const d = nvDlg; if (!d || d.blocked) return;
  nvSaveFields(); d.warn = ''; d.takes = []; nvStop();
  try {
    const r = await nvPost('/config/custom-voice/takes', { uuid: d.uuid, description: d.description, line: d.line, accent: d.accent, takes: d.nTakes, filled: d.descAuto || '', filledFrom: d.descFrom || null });
    d.job = r.job; d.takes = Array.from({ length: d.nTakes }, (_, i) => ({ id: 'x' + i, state: 'waiting', detail: '' }));
    nvPollJob();
  } catch (e) { d.warn = e.message; }
  nvBoxDraw();
}
async function nvPollJob(of) {
  const d = of || nvDlg; if (!d || !d.job) return;
  const open = () => nvDlg === d || !!(nvDlg && nvDlg.back === d);          // (still open behind the Replace this locked voice? question)
  if (!open()) return;
  try {
    const r = await fetch('/config/custom-voice/job?id=' + encodeURIComponent(d.job)); const j = await r.json();
    if (!open()) return;
    if (r.ok) { d.takes = j.takes; if (nvDlg === d) nvBoxDraw(); if (j.state === 'done' && !j.takes.some(t => t.state === 'waiting' || t.state === 'making')) return; }
  } catch (e) {}
  d.poll = setTimeout(() => nvPollJob(d), 800);
}
async function nvKeep(id, sure) {
  const d = nvDlg; if (!d || d.busy) return;
  if (d.locked && !sure) {          // a locked voice asks first; Cancel goes back to the takes
    const W = NV_W.askReplace;
    nvDlg = { kind: 'confirm', who: nvWhoId(d.name, d.form_id), title: W.title, body: W.body(d.name), ok: W.ok, back: d, then: () => { nvDlg = d; nvBoxDraw(); nvKeep(id, true); } };
    nvBoxDraw(); return;
  }
  nvStop(); d.busy = true; d.warn = ''; nvBoxDraw();
  try {
    const r = await nvPost('/config/custom-voice/keep', { uuid: d.uuid, take: id });
    if (!r.ok) throw new Error(r.detail || 'Nothing changed · No changes were made.');
    nvSaved = { uuid: d.uuid, until: Date.now() + 8000 };
    nvClose(); nvNearAt = 0; nvLoad();
    setTimeout(nvDraw, 8200);
    return;
  } catch (e) { d.busy = false; d.warn = e.message; }
  nvBoxDraw();
}
"""
