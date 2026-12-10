"""The Routing tab's Flow map (Routing 5.0 steps 3 and 4), built to design/mockup-routing-5-0.html and picture A of design/mockup-routing-flow-map-outage.html, with the rules
of design/routing-5-0-spec.md (sections 1 to 8). A task's models, rule and slow limit are edited here as one draft with Save and Undo, shared with Advanced > Task settings
(routing_advanced_ui.py).

Editing: a draft is only what the page holds. How it would look comes from the server (`GET /config/routing/live?task=…&how=…&draft=…`), so the states and rules are the
server's. Save is `POST /config/routing/task` with the version the draft began from; Copy flow, Switch back and their one Undo are `/config/routing/copy`, `/switch-back`
and `/undo`. Leaving a task, the page or the tab with unsaved changes asks first (`fmAsk`). "+ Add model" is the Quick Switch picker (quick_switch_ui.py, key 'r:<task>').

Everything drawn comes from `GET /config/routing/live` (multiproxy._routing_live_view), read every 2 s while the map is on screen. The acting buttons are Try now
(`POST /config/routing/try-now`), Start (the address each card carries) and Test this flow (`POST /config/routing/test`). Plain strings, spliced into multiproxy.py's page
like the other tabs; classes are `fm-*`. A part of the page is only rewritten when what it shows changed (`fmSet`), so a button being used keeps the focus, and the rest
countdowns tick on their own. Every server string goes through esc(); a button says which card it is by its place in the list, never by a name written into an attribute.
Uses esc, lmPost, ownAsk, lpLayers (layers_pop_ui.py), the qs picker, wcOpen, routing_ui's rtTopDraw and the preset bar (routing_presets_ui.py) from the same page.
"""
import routing_custom_ui
import routing_presets_ui

SWITCH_HTML = """    <div id="rtTop"></div>
    <div id="fmNotSetUp"></div>
    <div class="fm-subbar"><span class="fm-seg" role="group" aria-label="Routing view"><button type="button" id="fmViewMap" aria-pressed="true" onclick="fmShow('map')">Flow map</button><button type="button" id="fmViewAdvanced" aria-pressed="false" onclick="fmShow('advanced')">Advanced</button></span>""" + routing_presets_ui.HTML + """</div>
""" + routing_presets_ui.UNDER_HTML

MAP_HTML = """    <div id="fmMap">
      <div class="fm-card">
        <div class="fm-head">
          <span class="fm-grp"><span class="fm-ct" id="fmCt">Routing</span>
            <span id="fmPickHome"><span class="fm-pick" id="fmPick"><button type="button" class="fm-pickbtn" id="fmPickBtn" aria-haspopup="listbox" aria-expanded="false" onclick="fmPickToggle(event)" onkeydown="fmPickBtnKey(event)"><span class="fm-pickname" id="fmPickName">…</span><span class="fm-caret" aria-hidden="true">&#9662;</span></button>
              <div class="fm-pop" id="fmPop" hidden><input type="text" id="fmSearch" role="combobox" aria-expanded="true" aria-controls="fmList" aria-autocomplete="list" aria-label="Search tasks" placeholder="Search tasks…" autocomplete="off" oninput="fmSearchInput()" onkeydown="fmPickKey(event)"><div class="fm-list" id="fmList" role="listbox" aria-label="Tasks"></div></div></span></span></span>
          <span class="fm-grp"><span id="fmRule"></span><span class="fm-seg" role="group" aria-label="Period"><button type="button" id="fmToday" aria-pressed="true" onclick="fmPeriod('today')">Today</button><button type="button" id="fmWeek" aria-pressed="false" onclick="fmPeriod('week')">7 days</button></span></span>
        </div>
        <div id="fmCustomBar"></div>
        <div class="fm-canvas" id="fmCanvas" tabindex="0" role="group" aria-label="Flow map" onscroll="fmWires()">
          <div class="fm-stage" id="fmStage">
            <svg class="fm-wires" id="fmWiresSvg" aria-hidden="true"></svg>
            <div class="fm-hubrow" id="fmHubRow"><div class="fm-hub" id="fmHub"><div class="lm-muted">Checking your models…</div></div></div>
            <div id="fmChain"></div>
          </div>
        </div>
        <div id="fmAdd"></div>
        <div class="fm-notes" id="fmNotes"></div>
        <div id="fmFoot"></div>
      </div>
      <div id="fmUnder"></div>
      <div class="fm-sr" id="fmSay" role="status" aria-live="polite"></div>
    </div>
    <div id="fmModal" class="op-modal" style="display:none"></div>
"""

CSS = r"""
  /* Routing > Flow map (routing_map_ui.py) -- fm-* classes; theme colours only */
  .fm-subbar { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin:0 0 12px }
  .fm-seg { display:inline-flex; gap:2px; background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:3px; flex-wrap:wrap }
  .fm-seg > button, .fm-seg > span { font:inherit; font-size:0.84rem; background:transparent; border:0; color:var(--body); padding:4px 13px; border-radius:6px; white-space:nowrap }
  .fm-seg > button { cursor:pointer }
  .fm-seg > button:hover { background:color-mix(in srgb, var(--text) 8%, transparent); color:var(--text) }
  .fm-seg > button[aria-pressed="true"], .fm-seg > button[aria-pressed="true"]:hover, .fm-seg > span.on { background:var(--accent); color:var(--on-accent) }
  .fm-card { background:var(--panel); border:1px solid var(--line); border-radius:10px; margin-bottom:14px }
  .fm-head { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; padding:11px 16px; border-bottom:1px solid var(--line) }
  .fm-grp { display:flex; gap:10px; align-items:center; flex-wrap:wrap; min-width:0 }
  .fm-ct { color:var(--accent-text); font-size:0.74rem; font-weight:700; letter-spacing:0.07em; text-transform:uppercase }
  #fmCt { min-width:11em; text-align:right; white-space:nowrap }          /* room for "Custom routing", so the picker never moves when the word changes */
  .fm-dot { display:inline-block; width:9px; height:9px; border-radius:50%; margin-right:7px; flex:none; background:var(--muted) }
  .fm-dot.green { background:var(--ok) } .fm-dot.amber { background:var(--warn) } .fm-dot.red { background:var(--err) }
  /* the task drop-down: one searchable list, in alphabetical order */
  .fm-pick { position:relative; display:inline-block; min-width:0 }
  .fm-pickbtn, .fm-pickbtn:hover { display:flex; justify-content:space-between; align-items:center; gap:10px; min-width:200px; max-width:min(26rem, 70vw); font:inherit; font-size:0.88rem; background:var(--bg); color:var(--text); border:1px solid var(--line); border-radius:7px; padding:6px 10px; cursor:pointer }
  .fm-pickbtn:hover { border-color:var(--line2) }
  .fm-pickname { overflow:hidden; text-overflow:ellipsis; white-space:nowrap } .fm-caret { color:var(--muted) }
  .fm-pop { position:absolute; z-index:30; top:calc(100% + 4px); left:0; width:min(22rem, 82vw); background:var(--panel); border:1px solid var(--line2); border-radius:9px; padding:8px; box-shadow:0 12px 28px color-mix(in srgb, var(--bg) 60%, transparent) }
  .fm-pop input { width:100%; box-sizing:border-box }
  .fm-list { max-height:260px; overflow-y:auto; margin-top:6px }
  .fm-opt { display:flex; align-items:center; gap:2px; padding:6px 9px; border-left:3px solid transparent; font-size:0.86rem; color:var(--body); cursor:pointer }
  .fm-opt .fm-optname { min-width:0; overflow-wrap:anywhere }
  .fm-opt small { margin-left:auto; padding-left:10px; color:var(--muted); font-size:0.74rem; white-space:nowrap }
  .fm-opt:hover, .fm-opt.cur { background:color-mix(in srgb, var(--text) 8%, transparent); color:var(--text) }
  .fm-opt[aria-selected="true"] { border-left-color:var(--accent); color:var(--text) }
  .fm-none { padding:6px 9px }
  .fm-chgdot { width:7px; height:7px; border-radius:50%; background:var(--accent); flex:none; margin-left:auto }
  /* the map */
  .fm-canvas { overflow-x:auto; padding:18px 16px; min-height:250px }
  .fm-canvas:focus-visible { outline:2px solid var(--accent); outline-offset:-2px }
  .fm-stage { position:relative; min-width:max-content; width:100% }
  .fm-hubrow { position:sticky; left:0; width:var(--fm-view, 100%); display:flex; justify-content:center; z-index:2 }          /* the task box stays in view while a long list scrolls sideways */
  .fm-hub { position:relative; box-sizing:border-box; min-width:min(230px, 100%); max-width:min(34rem, 100%); padding:10px 22px; border-radius:10px; background:var(--bg); border:1px solid var(--line); text-align:center; font-variant-numeric:tabular-nums }
  .fm-hub.fm-haspill { min-width:min(300px, 100%); max-width:min(44rem, 100%); padding-left:var(--fm-pillroom, 64px); padding-right:var(--fm-pillroom, 64px) }
  .fm-hub b { display:block; overflow-wrap:anywhere } .fm-hub small { display:block; color:var(--muted) }
  .fm-say { margin-top:3px; font-size:0.85rem; font-weight:600; color:var(--warn-text) } .fm-say.red { color:var(--err-text) } .fm-say.plain { color:var(--body); font-weight:500 }
  .fm-hub .fm-pills { position:absolute; right:10px; top:10px; display:flex; gap:5px; text-align:left }
  .fm-wires { position:absolute; left:0; top:0; width:100%; height:100%; pointer-events:none; overflow:visible }
  .fm-wire { fill:none; stroke-width:4; stroke-linejoin:round }
  .fm-wire.base { stroke:color-mix(in srgb, var(--muted) 30%, transparent) }
  .fm-wire.flow, .fm-wire.stand, .fm-wire.dead { stroke-dasharray:14 3; animation:fm-run 2.4s linear infinite }
  .fm-wire.flow { stroke:var(--info) } .fm-wire.stand { stroke:var(--warn) } .fm-wire.dead { stroke:var(--err) }
  .fm-wire.waiting { stroke:var(--warn); stroke-dasharray:6 5 }
  .fm-head-flow { fill:var(--info) } .fm-head-stand, .fm-head-waiting { fill:var(--warn) } .fm-head-dead { fill:var(--err) }
  @keyframes fm-run { to { stroke-dashoffset:-102 } }
  .fm-chain { display:flex; align-items:stretch; justify-content:center; margin:70px 0 0; padding:0; list-style:none; position:relative; z-index:1 }
  .fm-chain.tree { gap:14px }
  .fm-node { box-sizing:border-box; width:222px; flex:none; display:flex; flex-direction:column; gap:6px; padding:11px 14px; border-radius:10px; background:var(--bg); border:1px solid var(--line) }
  .fm-compact .fm-node { width:190px; padding:10px 11px } .fm-compact .fm-bridge { width:72px }
  .fm-node.lit { border-left:3px solid var(--accent) } .fm-node.stand { border-left:3px solid var(--warn) } .fm-node.dead { border-left:3px solid var(--err) }
  .fm-node.skip { border-style:dashed }
  .fm-node.skip .fm-nm, .fm-node.skip .fm-svc, .fm-node.skip .fm-stats { opacity:0.55 }
  .fm-role { font-size:0.68rem; font-weight:700; letter-spacing:0.09em; text-transform:uppercase; color:var(--muted) }
  .fm-node.lit .fm-role { color:var(--accent-text) } .fm-node.stand .fm-role { color:var(--warn-text) } .fm-node.dead .fm-role { color:var(--err-text) }
  .fm-nm { font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .fm-svc { align-self:flex-start; max-width:100%; box-sizing:border-box; padding:0 8px; border-radius:99px; border:1px solid var(--line); color:var(--muted); font-size:0.72rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .fm-state { display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:4px 8px; min-height:30px; font-size:0.86rem; color:var(--body) }
  .fm-state > span:first-child { display:flex; align-items:center; min-height:28px; white-space:nowrap } .fm-state .fm-act { margin-left:auto }
  .fm-act { display:flex; flex-direction:column; align-items:flex-end; gap:1px }
  .fm-act button { padding:3px 10px; font-size:0.8rem; white-space:nowrap }
  .fm-act small { color:var(--muted); font-size:0.7rem; white-space:nowrap }
  .fm-stats { margin-top:3px; padding-top:9px; border-top:1px solid var(--line); color:var(--muted); font-size:0.84rem; font-variant-numeric:tabular-nums }
  .fm-stats strong { color:var(--text); font-size:1.1rem }
  .fm-note { color:var(--muted); font-size:0.78rem; line-height:1.45; min-height:2.9em; font-variant-numeric:tabular-nums } .fm-node.stand .fm-note { color:var(--body) }
  .fm-flash { font-size:0.76rem; color:var(--warn-text); line-height:1.4; overflow-wrap:anywhere }
  /* the arrows between ordered models: how many requests moved from one to the next */
  .fm-bridge { width:92px; flex:none; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:5px; font-size:0.72rem; text-align:center; font-variant-numeric:tabular-nums; color:var(--muted); --fm-line:color-mix(in srgb, var(--muted) 55%, transparent) }
  .fm-bridge svg { width:100%; height:14px } .fm-bridge .ln { fill:none; stroke:var(--fm-line); stroke-width:4; stroke-dasharray:6 5 } .fm-bridge .hd { fill:var(--fm-line) }
  .fm-bridge.past { color:var(--warn-text); --fm-line:color-mix(in srgb, var(--warn) 60%, transparent) }
  .fm-bridge.dead { color:var(--err-text); font-weight:600; --fm-line:var(--err) }
  .fm-bridge.dead .ln { stroke-dasharray:14 3; animation:fm-run 2.4s linear infinite }
  .fm-notes { padding:0 16px } .fm-notes p { margin:0 0 10px } .fm-notes .lm-warn { font-size:0.85rem } .fm-notes .mp-plainline { margin:0 0 10px }
  .fm-leg { display:flex; gap:16px; flex-wrap:wrap; padding:9px 16px; border-top:1px solid var(--line); font-size:0.78rem; color:var(--muted) }
  .fm-leg i { display:inline-block; width:24px; height:0; border-top:4px solid var(--info); margin-right:7px; vertical-align:middle }
  .fm-leg i.stand { border-top-color:var(--warn) } .fm-leg i.past { border-top:4px dashed var(--warn) } .fm-leg i.dead { border-top-color:var(--err) } .fm-leg i.unused { border-top:4px dashed color-mix(in srgb, var(--muted) 55%, transparent) }
  .fm-foot { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; padding:11px 16px; border-top:1px solid var(--line); font-size:0.82rem; color:var(--muted) }
  #fmFoot, #faFoot { display:contents }          /* so the unsaved bar can stick: it is held by the whole card, not by its foot */
  #fmFoot:empty { display:none }
  .fm-test { padding:0 16px 12px; font-size:0.85rem; color:var(--body); overflow-wrap:anywhere }
  /* a narrow window: the cards stack, top to bottom, in the same order, and the line comes down their left side */
  .fm-canvas.fm-stack { overflow-x:visible; padding:14px 12px }
  .fm-stack .fm-stage { min-width:0 }
  .fm-stack .fm-hubrow { position:static; width:100% }
  .fm-stack .fm-chain { flex-direction:column; align-items:stretch; margin:34px 0 0 26px; gap:0 } .fm-stack .fm-chain.tree { gap:12px }
  .fm-stack .fm-node { width:auto }
  .fm-stack .fm-note { min-height:1.45em }
  .fm-stack .fm-bridge { width:auto; flex-direction:row; justify-content:center; gap:10px; padding:4px 0 }
  .fm-stack .fm-bridge svg { width:14px; height:34px }
  /* editing: the grip and the x on a card, "+ Add model", the lines under the map */
  .fm-nh { display:flex; align-items:center; gap:7px; min-width:0 } .fm-nh .fm-role { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .fm-grip, .fm-x { font:inherit; background:transparent; border:0; border-radius:5px; color:var(--muted); line-height:1; padding:3px 5px; cursor:pointer }
  .fm-grip { cursor:grab; letter-spacing:-2px; margin-left:-5px } .fm-x { margin-left:auto; margin-right:-5px; font-size:1rem }
  .fm-grip:hover, .fm-x:hover { background:color-mix(in srgb, var(--text) 10%, transparent); color:var(--text) }
  .fm-node[draggable="true"] { cursor:grab; user-select:none; -webkit-user-select:none }
  .fm-node.fm-dragging { opacity:0.5 } .fm-node.fm-over { border-color:var(--accent); box-shadow:0 0 0 1px var(--accent) }
  .fm-add { width:140px; flex:none; margin-left:16px; display:flex; flex-direction:column; justify-content:center; gap:7px; text-align:center }
  .fm-chain.tree .fm-add { margin-left:0 }
  .fm-add button, .fm-add button:hover { flex:1; min-height:74px; font:inherit; font-size:0.86rem; background:transparent; border:1px dashed var(--line2, var(--line)); border-radius:10px; color:var(--muted); cursor:pointer }
  .fm-add button:hover:not(:disabled) { color:var(--text); border-color:var(--accent) } .fm-add button:disabled { cursor:default; opacity:0.6 }
  .fm-add small { color:var(--muted); font-size:0.74rem; line-height:1.4 }
  .fm-add.fm-alone { margin:14px auto 0; width:180px } .fm-add.fm-alone button { min-height:44px; flex:none }
  .fm-stack .fm-add { width:auto; margin:12px 0 0 }
  .fm-compact .fm-add { width:120px }
  .fm-seg > button:disabled { cursor:default; opacity:0.6 }
  .fm-gone { display:flex; flex-direction:column; align-items:flex-start; gap:2px; margin-top:4px } .fm-gone button { padding:3px 10px; font-size:0.78rem } .fm-gone small { color:var(--muted); font-size:0.7rem }
  #fmAdd:not(:empty) { border-top:1px solid var(--line); padding:10px 16px 12px }
  #fmAdd .qs-table { min-width:0; width:100% } #fmAdd .qs-table tr.qs-pick td { background:transparent; padding:0 }
  .fm-foot label { display:inline-flex; align-items:center; gap:8px; flex-wrap:wrap }
  .fm-foot select { font:inherit; font-size:0.82rem; padding:3px 8px }
  .fm-unsaved { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; padding:11px 16px; border-top:1px solid var(--line); font-size:0.86rem; color:var(--body) }
  .fm-unsaved .fm-why { display:block; color:var(--muted); font-size:0.78rem }
  .fm-stick { position:sticky; bottom:0; z-index:20; background:var(--panel); border-radius:0 0 9px 9px }          /* Save and Undo are always in view */
  .fm-err { padding:0 16px 12px; font-size:0.85rem; overflow-wrap:anywhere }
  .fm-under { display:flex; align-items:center; gap:10px 14px; flex-wrap:wrap; font-size:0.86rem; color:var(--body); margin:0 0 14px }
  .fm-sr { position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap }
  /* the Copy flow pop-up: its size never changes with its text */
  #fmModal .vc-dialog { box-sizing:border-box; max-width:100% }
  .fm-copy { height:min(520px, 85vh) }
  .fm-copy input[type=search] { width:100%; box-sizing:border-box }
  .fm-copylist { flex:1; min-height:0; overflow-y:auto; border-top:1px solid var(--line); border-bottom:1px solid var(--line) }
  .fm-copylist label { display:flex; align-items:center; gap:9px; padding:6px 2px; font-size:0.88rem; border-bottom:1px solid var(--line) }
  .fm-copylist label:last-child { border-bottom:0 }
  .fm-copylist b { font-weight:500; flex:none; max-width:55%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
  .fm-copylist small { margin-left:auto; min-width:0; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis }
  .fm-copysum { height:1.5em; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; font-size:0.85rem; color:var(--body) }
  @media (prefers-reduced-motion:reduce) { .fm-wire, .fm-bridge .ln { animation:none !important } }
""" + routing_custom_ui.CSS          # custom routes ride with the map (its picker, card and pop-ups)

JS = r"""// ---------------- Routing > Flow map (routing_map_ui.py) ----------------
const FM_ROLE = { order: ['Primary', n => 'Backup ' + n], turns: n => 'Turn ' + n, fastest: 'Model' };
const FM_STAND_TAG = ' · standing in', FM_SKIP_TAG = ' · skipped';
const FM_STATE = { ready: 'Ready', loading: 'Starting', stopped: 'Stopped', offline: 'Device off', unavailable: 'Not available', unknown: 'Not checked yet' };
const FM_RESTING = 'Not answering', FM_ANSWERING = 'Answering now', FM_TRIAL = 'Ready to try';
const FM_NOTE_NONE = '';          // the plain role lines ("Answers first.", "Steps in if … fails.", "Takes its turn.") went: the role label and the arrows say it (director, 2026-12-04)
const FM_NOTE_QUICKEST = 'Fastest right now. ', FM_NOTE_LATELY = s => 'First word lately: ' + s + '\u00a0s', FM_NOTE_NO_TIME = 'No first word time yet.';
const FM_NOTE_RESTING = t => 'Skipped for now · Trying again in ' + t + '.';          // (Gemini, 2026-12-04: the warning notes on a model card are "Lead-in · details", drawn by fmNoteHtml)
const FM_NOTE_ALL_RESTING = t => 'Resting, still trying · Rest ends in ' + t + '.';
const FM_NOTE_PAST = 'Requests skip it', FM_NOTE_TRIAL = 'One request tries it first. If that works, it is back.';
const FM_COUNT_WORDS = ['', 'one', 'two', 'three', 'four', 'five'];
const FM_NOTE_STANDING = n => 'Answering for the ' + (n === 1 ? 'one' : FM_COUNT_WORDS[n] || n) + ' above.';
const FM_DEAD_WHY = { stopped: 'Stopped.', offline: 'Its device is off.', unavailable: 'Not available.', unknown: 'Not answering.', ready: 'Not answering.', loading: 'Starting.' };
const FM_DEAD_NEXT = ' Passed on.', FM_DEAD_LAST = ' No model left to try.', FM_DEAD_LEAD_NEXT = 'Model skipped · ', FM_DEAD_LEAD_LAST = 'No model left · ';
const FM_NOTE_TWICE = role => 'Model already listed · This model is already in the list (' + role + ').';
const FM_SAY_STANDING = role => 'Backup covering · ' + role + ' is standing in.';          // (Gemini, 2026-12-04: the task heading's line, one mpWarn line)
const FM_SAY_SKIPPING = n => 'Skipping resting models · Skipping ' + n + ' resting model' + (n === 1 ? '' : 's') + '.';
const FM_SAY_ALL_RESTING = 'All models resting · All models are resting, but MultiProxy is still trying them.';
const FM_SAY_DEAD = name => 'No model can answer · No model can answer ' + name + '.';
const FM_SAY_DEAD_SKYRIMNET = 'No model can answer · No model in MultiProxy can answer right now.';
const FM_SAY_NO_MODEL = 'No model picked';
const FM_USES_EE = 'Uses Everything else', FM_EE_COUNTS = 'Its requests are counted under Everything else.';
const FM_EMPTY = 'No model is picked for this task.';
const FM_SUB = { order: (n, pct) => n + (n === 1 ? ' request' : ' requests') + ' · ' + pct + '% by the Primary', turns: n => n + (n === 1 ? ' request' : ' requests') + ' · taking turns',
  fastest: n => n + (n === 1 ? ' request' : ' requests') + ' · Fastest right now' };
const FM_SUB_NONE = { today: 'No requests answered yet today', week: 'No requests answered in the last 7 days' };
const FM_ANSWERED = { today: 'answered today', week: 'answered in 7 days' };
const FM_PASSED = n => n + ' passed on';
const FM_SINCE = d => 'Counted since ' + d + ', when version 5.0 was installed.';
const FM_TRY = 'Try now', FM_TRY_ALL = 'for every task', FM_START = 'Start', FM_STARTING = 'Starting…';
const FM_SLOW = 'Pass on if there is no first word after:';
const FM_TEST = 'Test this flow', FM_EDIT_EE = 'Edit in Quick Switch';
const FM_ADD = '+ Add model', FM_ADD_HEAD = name => 'Add a model to ' + name;
const FM_TOO_MANY = max => 'Model limit reached · A task can have up to ' + max + ' models.';
const FM_TWICE = 'Model already listed · That model is already in the list.', FM_NO_BACKUP = 'No backup AI · This task has no backup. Use **+ Add model** to add one.';
const FM_MOVE_LABEL = m => 'Move ' + m + '. Use the arrow keys.', FM_REMOVE_LABEL = m => 'Remove ' + m;
const FM_MOVED = (m, role) => m + ' is now ' + role + '.', FM_REMOVED = m => 'Removed ' + m + '. Not saved yet.', FM_ADDED = m => 'Added ' + m + '. Not saved yet.';
const FM_SLOWS = [0, 5, 8, 10, 15];
const FM_UNSAVED = 'Unsaved changes · You have unsaved changes.',          // (a plain status, Gemini 2026-12-04: its lead-in bold, no amber)
      FM_UNSAVED_WHY = 'Save or undo them to test, copy or switch back.', FM_ALSO = names => 'Also changes: ' + names + '.';
const FM_NEEDS_MODEL = 'Model needed · Choose at least one model.', FM_NEEDS_FIX = 'Fix marked box · Fix the marked box first.';
const FM_SAVE = 'Save', FM_UNDO = 'Undo', FM_SAVING = 'Saving…';
const FM_CARD_UNSAVED = 'Not saved yet';          // where a card says its state, for one that was added or moved
const FM_SAVE_FAILED = "Couldn't save · Check that MultiProxy is still running.", FM_FAILED = "Action failed · That didn't work. Check that MultiProxy is still running.";
const FM_LEAVE_TITLE = name => 'Save your changes to ' + name + '?', FM_KEEP_EDITING = 'Keep editing', FM_DISCARD = "Don't save";
const FM_SWITCH_BACK = 'Switch back to Quick Switch', FM_SWITCH_BACK_TIP = 'Quick Switch can change this task again. It asks before removing backups and task settings made here.';
const FM_SWITCH_ALL = 'Switch all back to Quick Switch', FM_SWITCH_ALL_TIP = 'Sends every task back to Quick Switch. It asks before removing backups and task settings made here.';
const FM_SWITCH_GO = 'Switch back', FM_SWITCH_ALL_GO = 'Switch all back';
const FM_REMOVES_BACKUPS = names => (names.length === 1 ? 'the backup (' : 'the backups (') + names.join(', ') + ')';
const FM_REMOVES_SLOW = s => 'the ' + s + ' slow limit', FM_REMOVES_SETTINGS = 'its task settings';
const FM_ASK_BACK = (name, gone, first) => 'Switch ' + name + ' back to Quick Switch?\nKeeps: ' + first + (gone.length ? '\nRemoves:' + gone.map(g => '\n- ' + g).join('') : '');          // (lines and "- " bullets: ownAsk draws them)
const FM_ASK_ALL = names => 'Switch ' + names.length + (names.length === 1 ? ' task' : ' tasks') + ' back to Quick Switch?\n' + names.join(', ') +
  (names.length === 1 ? "\n- Keeps the task's first model.\n- Removes its backups, slow limits and task settings." : "\n- Keeps each task's first model.\n- Removes their backups, slow limits and task settings.");
const FM_GONE_LINE = (model, words) => 'Model no longer offered · `' + model + '`: ' + words + '.', FM_GONE_USE = name => 'Use ' + name + ' instead', FM_GONE_ALL = 'in every task not Set in Routing';
const FM_FORGET = "Go back to SkyrimNet's model name", FM_FORGET_TIP = "Removes this task's saved models so SkyrimNet's own choice answers it again. You can undo this.";
const FM_DONE = { forget: names => fmNames(names) + (names.length === 1 ? ' uses' : ' use') + " SkyrimNet's model name again.", 'settings-removed': names => 'Removed the task settings for ' + fmNames(names) + '.', 'switch-back': names => fmNames(names) + (names.length === 1 ? ' is' : ' are') + ' back on Quick Switch.',
  'switch-all': names => (names.length === 1 ? '1 task is' : names.length + ' tasks are') + ' back in Quick Switch.', copy: names => 'Copied the flow to ' + fmNames(names) + '.' };
const FM_COPY = 'Copy flow to other tasks…', FM_COPY_TITLE = 'Copy this flow to other tasks';
const FM_COPY_FROM = (name, what) => 'From ' + name + ': ' + what + '.';
const FM_COPY_NOTE = 'Copies the models, rule and slow limit. Each ticked task becomes Set in Routing.';
const FM_COPY_NOW = what => 'Now: ' + what, FM_COPY_NONE = 'No model picked', FM_COPY_EE = 'Uses Everything else';
const FM_AND_MORE = (first, n) => first + (n ? ' and ' + n + ' more' : ''), FM_COPY_SLOW = s => s + ' slow limit';
const FM_COPY_SUM = names => names.length ? 'Replaces the setup of ' + names.length + (names.length === 1 ? ' task: ' : ' tasks: ') + names.join(', ') : 'Tick the tasks to copy to.';
const FM_COPY_GO = n => n ? 'Copy to ' + n + (n === 1 ? ' task' : ' tasks') : 'Copy', FM_CANCEL = 'Cancel', FM_COPY_SEARCH = 'Search tasks…';
const FM_LEGEND = { standing: ['stand', 'Going to the stand-in now'], past: { today: ['past', 'Passed on earlier today'], week: ['past', 'Passed on in the last 7 days'] }, direct: ['', 'Answered directly'],
  unused: ['unused', 'Unused'], dead: ['dead', 'No model answering'] };
const FM_NO_MATCH = 'No tasks match.', FM_CHANGED = 'Has changed settings';
const FM_HEAD = 'Routing', FM_HEAD_CUSTOM = 'Custom routing';          // the label before the task picker (a custom route: the second)
const FM_NOT_SET_UP = "SkyrimNet not set up · SkyrimNet isn't set up to use MultiProxy yet.",          // (Gemini's "Press Set it up." is the link right after it)
      FM_SET_UP = 'Set it up';
const FM_LOAD_FAILED = "Couldn't load Routing · Couldn't load your Routing settings. Check that MultiProxy is still running.";
function fmErrLine(text) { return mpWarn(text, { err: true, cls: 'lm-err' }); }          // a red warning line (a lead-in, then the details)
// A model card's note: the warning notes (resting, skipped, dead, listed twice) are "Lead-in · details", the lead-in amber (red for a dead model); the others are plain words.
function fmNoteHtml(text, warn, dead) { return warn ? mpWarnText(text, dead) : esc(text); }
// The Test line: a failure is one red warning line; an answer is plain, any model it passed over after it as its own warning words.
function fmTestHtml(test) {
  if (!test.ok) return mpWarn(test.line, { err: true });
  const parts = String(test.line).split(/ (?=Model (?:skipped|didn't answer) · )/);
  return esc(parts[0]) + parts.slice(1).map(p => ' ' + mpWarnText(p)).join('');
}
const FM_DOWN = ['stopped', 'offline', 'unavailable'];

let fm = { view: 'map', sub: 'tasks', data: null, at: 0, text: '', task: null, period: 'today', timer: null, tick: null, loading: false, open: false, active: -1, shown: [], cards: [], targets: [],
  busy: {}, flash: {}, test: null, until: [], failed: false, resize: null,
  draft: null, known: {}, adding: false, addWarn: '', drag: null, saving: false, error: '', note: '', focus: null, copy: null, leave: null };
try { fm.task = localStorage.getItem('routing.task'); } catch (e) {}

// ---- which side is showing, and reading ----
// `view`: 'map' or 'advanced'; `page` (Advanced only): 'tasks', 'busy' or 'live'. The map and Task settings are one draft, so going between them keeps it; the other two
// pages ask first.
function fmShow(view, page) {
  const to = view === 'advanced' ? (page || fm.sub) : null;
  const p = fmPending();          // Task settings share a task's draft; the voice is on the map only
  if (to && p && (to !== 'tasks' || !fm.draft)) { fmAsk(() => fmShow('advanced', to)); return; }
  fm.view = view === 'advanced' ? 'advanced' : 'map';
  if (to) fm.sub = to;
  if (fm.view !== 'map') fmAddClose();
  if (typeof faPopClose === 'function') faPopClose();
  if (typeof rpsClose === 'function') { rpsClose(); rps.msg = ''; }
  fm.note = '';
  const map = document.getElementById('fmMap'), adv = document.getElementById('fmAdvanced');
  if (map) map.style.display = fm.view === 'map' ? '' : 'none';
  if (adv) adv.style.display = fm.view === 'advanced' ? '' : 'none';
  for (const [id, v] of [['fmViewMap', 'map'], ['fmViewAdvanced', 'advanced']]) { const b = document.getElementById(id); if (b) b.setAttribute('aria-pressed', fm.view === v ? 'true' : 'false'); }
  fmPickClose();
  if (typeof faPanels === 'function') faPanels();
  if (typeof rtLiveRender === 'function') { rtLiveRender(); rtLiveSync(); }
  fmStart_polling();
  fmPickerPlace();
  fmRender();
  fmLoad(true);
}
function fmStart_polling() {
  if (!fm.timer) fm.timer = setInterval(fmLoad, 2000);
  if (!fm.tick) fm.tick = setInterval(fmTick, 1000);
  if (!fm.resize) {
    fm.resize = () => fmLayout();
    try { window.addEventListener('resize', fm.resize); } catch (e) {}
  }
}
function fmClosed() {
  if (fm.timer) { clearInterval(fm.timer); fm.timer = null; }
  if (fm.tick) { clearInterval(fm.tick); fm.tick = null; }
  fmPickClose();
  fmAddClose();
  if (typeof faPopClose === 'function') faPopClose();
  if (typeof rpsClose === 'function') rpsClose();
}
// There is one task drop-down: it sits in the header of whichever page is on screen.
function fmPickerPlace() {
  const pick = document.getElementById('fmPick'), slot = document.getElementById(fm.view === 'advanced' ? 'faPickSlot' : 'fmPickHome');
  if (pick && slot && slot.appendChild && pick.parentNode !== slot) slot.appendChild(pick);
  const t = fmShownTask(), name = document.getElementById('fmPickName'), btn = document.getElementById('fmPickBtn');
  if (!t) return;
  if (name && name.textContent !== fmName(t)) name.textContent = fmName(t);
  if (btn && btn.setAttribute) { btn.setAttribute('aria-label', 'Task: ' + fmName(t)); btn.title = fmName(t); }
}
function fmShownTask() { return fm.draft ? fmEntry(fm.draft.task) : fmTask(); }          // the task with unsaved changes stays on screen until they are saved or undone
function fmPaneShown() { const p = document.getElementById('paneRouting'); return !!p && p.style.display !== 'none'; }
function fmLiveUrl() {          // with unsaved changes, also ask how they would look; and what the page on screen needs beyond the map
  const d = fm.draft, q = [];
  if (d) q.push('task=' + encodeURIComponent(d.task), 'how=' + encodeURIComponent(d.how), ...fmDraftAis(d).map(a => 'draft=' + encodeURIComponent(a)));
  if (fm.view === 'advanced' && fm.sub === 'tasks') q.push('settings=' + encodeURIComponent(d ? d.task : (fmTask() || {}).id || fm.task || 'dialogue'));
  if (fm.view === 'advanced' && fm.sub === 'busy') q.push('busy=1');
  return '/config/routing/live' + (q.length ? '?' + q.join('&') : '');
}
async function fmLoad(now) {
  if ((fm.loading && !now) || (!now && (document.hidden || !fmPaneShown()))) return;
  fm.loading = true;
  const url = fmLiveUrl(), turn = fm.turn = (fm.turn || 0) + 1;
  try {
    const r = await fetch(url);
    if (!r.ok) throw new Error('live ' + r.status);
    const data = await r.json();
    if (turn !== fm.turn) return;          // a newer read was asked for meanwhile: this one is out of date
    fmTake(data);
    fm.failed = false;
  } catch (e) { if (turn !== fm.turn) return; fm.failed = true; }
  fm.loading = false;
  fmRender();
}
function fmTake(data) {                                     // a fresh answer: the countdowns count from the moment it arrived
  if (data && data.voice === undefined && fm.data) data.voice = fm.data.voice;          // (only the map's own read carries the voice)
  fm.data = data;
  fm.at = Date.now();
  for (const t of (data && data.tasks) || []) for (const m of (t.flow || []).concat((t.draft || {}).flow || [])) fm.known[m.ai] = m;
  if (typeof rtTopDraw === 'function') rtTopDraw(data);
}

// ---- small readers ----
function fmAll() { return (fm.data && fm.data.tasks) || []; }
function fmNames(list) { return list.length < 2 ? list.join('') : list.slice(0, -1).join(', ') + ' and ' + list[list.length - 1]; }
function fmName(t) { return fmNames(t.labels || [t.id]); }
function fmTasks() { return fmAll().filter(t => !t.away).sort((a, b) => fmName(a).localeCompare(fmName(b), undefined, { sensitivity: 'base' })); }
function fmEE() { return fmAll().find(t => t.id === 'everything_else') || null; }
function fmEntry(id) { return fmAll().find(t => t.id === id) || null; }
function fmTask() {
  if (fm.view !== 'advanced' && typeof vbEntry === 'function' && fm.task === VB_ID && vbEntry()) return vbEntry();          // Voice (voice_backups_ui.py): the Flow map only
  const list = fmTasks();
  return list.find(t => t.keys.includes(fm.task)) || list.find(t => t.keys.includes('dialogue')) || list[0] || null;
}
function fmRole(how, i) {
  if (how === 'turns') return FM_ROLE.turns(i + 1);
  if (how === 'fastest') return FM_ROLE.fastest;
  return i === 0 ? FM_ROLE.order[0] : FM_ROLE.order[1](i);
}
function fmClock(s) { const n = Math.max(0, Math.round(s)); return Math.floor(n / 60) + ':' + String(n % 60).padStart(2, '0'); }
function fmCounts(t) { return fm.data && fm.data.history && t.counts && !t.usesEverythingElse ? t.counts[fm.period] : null; }

// ---- the draft: one task's unsaved changes (spec 5). It never affects a request. ----
function fmSaved(t) { return { ais: (t.flow || []).map(m => m.ai), how: t.how || 'order', slow: t.slow_limit_s || 0 }; }
function fmDraftAis(d) { return d.ais || d.saved.ais; }
function fmDraftFor(t) { return fm.draft && t && fm.draft.task === t.id ? fm.draft : null; }
function fmDirty() { return !!fm.draft; }
// Is this card an unsaved one: added, or (where the order counts) in another place than the saved one. The map's cards and the voice's.
function fmNotSaved(saved, id, i, ordered) { return ordered ? saved.indexOf(id) !== i : saved.indexOf(id) < 0; }
// What would be lost by leaving: this task's unsaved changes, or the voice's (voice_backups_ui.py). Every way of leaving asks about it.
function fmPending() {
  const d = fm.draft;
  if (d) return { task: d.task, name: d.name, canSave: fmDraftAis(d).length > 0, save: fmSave, discard: () => { fm.draft = null; fm.error = ''; if (typeof faForget === 'function') faForget(); } };
  return typeof vbPending === 'function' ? vbPending() : null;
}
// Change the open task's draft. A draft that comes back to what is saved is no draft.
function fmChange(t, change) {
  let d = fmDraftFor(t);
  if (!d) { const saved = fmSaved(t); d = { task: t.id, name: fmName(t), version: t.version, savedAis: (t.savedAis || []).slice(), saved: saved, ais: null, how: saved.how, slow: saved.slow }; }
  const next = Object.assign({}, d);
  change(next);
  if (next.ais && JSON.stringify(next.ais) === JSON.stringify(next.saved.ais)) next.ais = null;
  fm.draft = !next.ais && next.how === next.saved.how && next.slow === next.saved.slow && !Object.keys(next.settings || {}).length ? null : next;
  fm.test = null; fm.error = ''; fm.note = '';
  fmRender();
  return fmLoad(true);
}
// The task as the map draws it: with its unsaved changes laid over it. Until the server has said how they look, the models are drawn with what is already known about them.
function fmDrawn(t) {
  const d = fmDraftFor(t);
  if (!d) return t;
  const ais = fmDraftAis(d), seen = t.draft;
  let flow = seen && seen.how === d.how && JSON.stringify(seen.ais) === JSON.stringify(ais) ? seen : null;
  if (!flow) {
    const first = {};
    flow = { standingIn: null, skippingResting: 0, allResting: false, nothingCanAnswer: false, nextPick: null, flow: ais.map((a, i) => {
      const m = Object.assign({ ai: a, model: a, service: '', state: 'unknown', resting: null, start: null, trial: false, firstWord: null, trouble: null }, fm.known[a] || {});
      m.duplicateOf = a in first ? first[a] : null;
      if (!(a in first)) first[a] = i;
      return m;
    }) };
  }
  return Object.assign({}, t, { flow: flow.flow, how: d.how, slow_limit_s: d.slow || null, standingIn: flow.standingIn, skippingResting: flow.skippingResting, allResting: flow.allResting,
    nothingCanAnswer: flow.flow.length ? flow.nothingCanAnswer : true, nextPick: flow.nextPick, usesEverythingElse: false, hasRoute: flow.flow.length > 0 });
}

// What the map shows for one task: its own flow, or Everything else's (with Everything else's states) when it uses that.
function fmModel(t) {
  const src = t.usesEverythingElse ? fmEE() : t;
  const flow = (src && src.flow) || [], how = (src && src.how) || 'order';
  const dead = flow.length > 0 && t.nothingCanAnswer, counts = fmCounts(t);
  const up = m => !m.resting && !FM_DOWN.includes(m.state);
  const draft = fmDraftFor(t);
  const standing = !dead && how === 'order' && t.standingIn != null ? t.standingIn : null;
  const cards = flow.map((m, i) => {
    const down = FM_DOWN.includes(m.state), resting = !!m.resting, stand = standing === i;
    const twice = m.duplicateOf != null;
    let cls = '', tag = '', dot = 'green', state = FM_STATE[m.state] || FM_STATE.unknown, note = null, rest = false, warn = false;
    if (dead) {
      cls = 'dead'; dot = m.state === 'stopped' ? 'grey' : 'red';
      if (resting) state = FM_RESTING;
      note = (i === flow.length - 1 ? FM_DEAD_LEAD_LAST + FM_DEAD_WHY[m.state] + FM_DEAD_LAST : FM_DEAD_LEAD_NEXT + FM_DEAD_WHY[m.state] + FM_DEAD_NEXT); warn = true;
    } else if (resting) {
      cls = 'skip'; tag = t.allResting ? '' : FM_SKIP_TAG; dot = 'amber'; state = FM_RESTING; rest = true;
      note = t.allResting ? FM_NOTE_ALL_RESTING : FM_NOTE_RESTING; warn = true;
    } else if (down) {
      cls = 'skip'; tag = FM_SKIP_TAG; dot = m.state === 'stopped' ? 'grey' : 'amber'; note = FM_NOTE_PAST; warn = true;
    } else {
      dot = m.state === 'ready' ? 'green' : m.state === 'loading' ? 'amber' : 'grey';
      if (stand) { cls = 'stand'; tag = FM_STAND_TAG; state = FM_ANSWERING; note = FM_NOTE_STANDING(i); }
      else if (m.trial) { dot = 'amber'; state = FM_TRIAL; note = FM_NOTE_TRIAL; }
      if (!stand && (how === 'turns' || (how === 'order' && i === 0) || (how === 'fastest' && src.nextPick === i))) cls = 'lit';
    }
    if (note === null) {
      if (how === 'fastest') note = (src.nextPick === i ? FM_NOTE_QUICKEST : '') + (m.firstWord != null ? FM_NOTE_LATELY(m.firstWord.toFixed(1)) : FM_NOTE_NO_TIME);
      else note = FM_NOTE_NONE;          // the line keeps its space (.fm-note min-height), so a note that comes later moves nothing
    }
    let role = fmRole(how, i) + tag;
    if (draft && fmNotSaved(draft.saved.ais, m.ai, i, how !== 'fastest')) {          // not in use as drawn until it is saved
      dot = 'grey'; state = FM_CARD_UNSAVED;
      if (cls === 'stand') { cls = ''; role = fmRole(how, i); note = FM_NOTE_NONE; }
    }
    let stats = null;
    if (counts && !twice) {
      const n = counts.answered[m.ai] || 0;
      stats = { n: n, pct: counts.total ? Math.round(100 * n / counts.total) : null };
    }
    return { i: i, m: m, role: role, cls: cls, dot: dot, state: state, note: note, warn: warn, rest: rest, twice: twice ? FM_NOTE_TWICE(fmRole(how, m.duplicateOf)) : '',
      tryNow: resting, start: m.start && (FM_DOWN.includes(m.state)) ? m.start : null, stats: stats };
  });
  // the arrows between neighbours: only the moves between the two models an arrow joins
  const bridges = how !== 'order' ? [] : cards.slice(1).map((c, k) => {
    const a = flow[k], b = flow[k + 1];
    const plain = a.duplicateOf == null && b.duplicateOf == null;
    const move = counts && plain ? counts.moves.find(x => x.from === a.ai && x.to === b.ai) : null;
    const n = move ? move.n : 0;
    return { cls: dead ? 'dead' : (n > 0 || (standing != null && k + 1 <= standing)) ? 'past' : 'unused', text: counts && plain ? FM_PASSED(n) : '' };
  });
  // where the lines from the task box go
  let targets = [], grey = [];
  if (dead) targets = [{ i: 0, kind: 'dead' }];
  else if (flow.length && t.allResting) targets = (how === 'order' ? [0] : flow.map((m, i) => i)).filter(i => flow[i].resting).map(i => ({ i: i, kind: 'waiting' }));
  else if (how === 'turns') targets = flow.map((m, i) => ({ i: i, kind: 'flow' })).filter(x => up(flow[x.i]));
  else if (how === 'fastest') {
    const pick = src && src.nextPick != null && up(flow[src.nextPick] || { state: 'stopped' }) ? src.nextPick : flow.findIndex(up);
    if (pick >= 0) targets = [{ i: pick, kind: 'flow' }];
    grey = flow.map((m, i) => i).filter(i => i !== pick && up(flow[i]));
  } else if (flow.length) {
    const first = standing != null ? standing : flow.findIndex(up);
    if (first >= 0) targets = [{ i: first, kind: standing != null ? 'stand' : 'flow' }];
  }
  return { how: how, flow: flow, cards: cards, bridges: bridges, targets: targets, grey: grey, dead: dead, standing: standing, counts: counts, editable: !t.usesEverythingElse };
}

// ---- the task box ----
function fmLayerPills(t) {                                    // SkyrimNet's own list for the task, only when it holds something besides MultiProxy (the shared popover)
  const groups = [];
  for (const c of t.skyrimnetChoices || []) {
    const sig = JSON.stringify(c.lines);
    const g = groups.find(x => x.sig === sig);
    if (g) g.names.push(c.label); else groups.push({ sig: sig, names: [c.label], lines: c.lines });
  }
  return groups.map(g => lpLayers('In SkyrimNet (' + g.lines.length + ')' + ((t.keys || []).length > 1 ? ' · ' + fmNames(g.names) : ''),
    g.lines.map(l => l.multiproxy ? { text: 'MultiProxy', strong: true } : { text: l.provider ? l.provider + ': ' + l.model : l.model, grey: true }), { fixed: true, cls: 'fm-lp' })).join('');
}
function fmHubHtml(t, model) {
  const name = fmName(t), pills = fmLayerPills(t);
  let sub = '', say = '', sayCls = '';
  const counts = model.counts;
  if (counts) {
    const first = model.flow.length ? counts.answered[model.flow[0].ai] || 0 : 0;
    sub = counts.total ? FM_SUB[model.how](counts.total, Math.round(100 * first / counts.total)) : FM_SUB_NONE[fm.period];
  }
  if (rcIs(t)) return { html: '<b>' + esc(name) + '</b>' + rcHubLines(t, model) + (sub && model.flow.length ? '<small>' + esc(sub) + '</small>' : ''), pill: 0 };          // a custom route (routing_custom_ui.py)
  if (!model.flow.length) { say = (t.skyrimnetChoices || []).length ? FM_SAY_DEAD_SKYRIMNET : FM_SAY_NO_MODEL; sayCls = ' red'; sub = ''; }
  else if (model.dead) { say = (t.skyrimnetChoices || []).length ? FM_SAY_DEAD_SKYRIMNET : FM_SAY_DEAD(name); sayCls = ' red'; }
  else if (t.allResting) say = FM_SAY_ALL_RESTING;
  else if (model.standing != null) say = FM_SAY_STANDING(fmRole('order', model.standing));
  else if (model.how !== 'order' && t.skippingResting) say = FM_SAY_SKIPPING(t.skippingResting);
  return { html: '<b>' + esc(name) + '</b>' + (t.usesEverythingElse ? '<div class="fm-say plain">' + esc(FM_USES_EE) + '</div><small>' + esc(FM_EE_COUNTS) + '</small>' : '') +
    (sub ? '<small>' + esc(sub) + '</small>' : '') + (say ? mpWarn(say, { err: sayCls === ' red', cls: 'fm-say' + sayCls, attrs: 'role="status"' }) : '<div class="fm-say" role="status"></div>') + (pills ? '<span class="fm-pills">' + pills + '</span>' : ''), pill: pills ? pills.split('class="bm-svc ').length - 1 || 1 : 0 };
}

// ---- the cards ----
function fmNoBackup(c, editable, count) { return editable && count === 1 && !!(c.m.trouble || c.m.resting || FM_DOWN.includes(c.m.state)); }          // one model, and it is failing: nothing to fall back on
function fmCardHtml(c, editable, count) {
  const key = 'c' + c.i;
  let act = '';
  if (c.tryNow) act += '<span class="fm-act"><button type="button" class="ghost" data-fk="try' + c.i + '"' + (fm.busy[key] ? ' disabled' : '') + ' onclick="fmTryNow(' + c.i + ')">' + esc(FM_TRY) + '</button><small>' + esc(FM_TRY_ALL) + '</small></span>';
  else if (c.start) act += '<span class="fm-act"><button type="button" class="ghost" data-fk="start' + c.i + '"' + (fm.busy[key] ? ' disabled' : '') + ' onclick="fmStartModel(' + c.i + ')">' + esc(fm.busy[key] ? FM_STARTING : FM_START) + '</button></span>';
  const note = c.rest ? '<span data-fm-rest="' + c.i + '"></span>' : fmNoteHtml(c.note, c.warn, c.cls === 'dead');
  const move = editable && count > 1;
  const head = editable ? '<div class="fm-nh">' + (move ? '<button type="button" class="fm-grip" data-fk="grip' + c.i + '" aria-label="' + esc(FM_MOVE_LABEL(c.m.model)) + '" title="' + esc(FM_MOVE_LABEL(c.m.model)) + '" onkeydown="fmGripKey(event,' + c.i + ')">\u22ee\u22ee</button>' : '') +
    '<span class="fm-role">' + esc(c.role) + '</span><button type="button" class="fm-x" data-fk="x' + c.i + '" aria-label="' + esc(FM_REMOVE_LABEL(c.m.model)) + '" title="' + esc(FM_REMOVE_LABEL(c.m.model)) + '" onclick="fmRemove(' + c.i + ')">\u00d7</button></div>'
    : '<span class="fm-role">' + esc(c.role) + '</span>';
  const drag = move ? ' draggable="true" ondragstart="fmDragStart(event,' + c.i + ')" ondragover="fmDragOver(event,' + c.i + ')" ondragleave="fmDragLeave(event)" ondrop="fmDrop(event,' + c.i + ')" ondragend="fmDragEnd()"' : '';
  const gone = c.m.gone ? fmGoneHtml(c, editable) : '';
  const trouble = gone || (c.m.trouble ? mpWarn('Model needs a look · `' + c.m.model + '`: ' + c.m.trouble, { cls: 'fm-flash' }) : '');
  return '<li class="fm-node' + (c.cls ? ' ' + c.cls : '') + '" data-fm-card="' + c.i + '"' + drag + '>' + head + '<div class="fm-nm" title="' + esc(c.m.model) + '">' + esc(c.m.model) + '</div>' +
    '<span class="fm-svc" title="' + esc(c.m.service) + '">' + esc(c.m.service) + '</span><div class="fm-state"><span><span class="fm-dot ' + c.dot + '"></span>' + esc(c.state) + '</span>' + act + '</div>' +
    (fm.flash[c.m.ai] ? '<div class="fm-flash" role="status">' + esc(fm.flash[c.m.ai]) + '</div>' + gone : trouble) +
    (c.stats ? '<div class="fm-stats"><strong>' + c.stats.n + '</strong> ' + esc(FM_ANSWERED[fm.period]) + (c.stats.pct != null ? ' · ' + c.stats.pct + '%' : '') + '</div>' : '') +
    (fmNoBackup(c, editable, count) ? mpWarn(FM_NO_BACKUP, { cls: 'fm-flash' }) : '') +
    '<div class="fm-note">' + note + (c.twice ? '<br>' + mpWarnText(c.twice) : '') + '</div></li>';
}
// A model its provider stopped offering. For a task set in Routing (or with unsaved changes) the button swaps it in this task's draft; for any other task it does what it
// always did: it puts the current model everywhere the old one is named, except in tasks set in Routing.
function fmGoneInDraft() { const t = fmShownTask(); return !!(t && (t.setInRouting || fmDraftFor(t))); }
function fmGoneHtml(c, editable) {
  const here = fmGoneInDraft();
  return mpWarn(FM_GONE_LINE(c.m.model, c.m.gone.words), { cls: 'fm-flash', after: editable ? '<span class="fm-gone"><button type="button" class="ghost" data-fk="gone' + c.i + '"' + (fm.busy['g' + c.i] ? ' disabled' : '') + ' onclick="fmUseInstead(' + c.i + ')">' + esc(FM_GONE_USE(c.m.gone.use.name)) + '</button>' +
    (here ? '' : '<small>' + esc(FM_GONE_ALL) + '</small>') + '</span>' : '' });
}
async function fmUseInstead(i) {
  const c = fm.cards[i];
  if (!c || !c.m.gone || fm.busy['g' + i]) return;
  const use = c.m.gone.use;
  if (fmGoneInDraft()) {
    const e = fmEditing();
    if (!e) return;
    const ais = fmList(e.drawn);
    if (ais.includes(use.ai)) { fm.error = FM_TWICE; fmRender(); return; }
    ais[i] = use.ai;
    if (!fm.known[use.ai]) fm.known[use.ai] = { ai: use.ai, model: use.name, service: c.m.service, state: 'unknown', resting: null };
    fm.focus = 'grip' + i;
    return fmChange(e.entry, d => { d.ais = ais; });
  }
  fm.busy['g' + i] = true; fm.error = ''; fm.note = ''; fmRender();
  try { const r = await lmPost('/config/routing/replace-model', { old: c.m.ai, new: use.ai }); if (r && r.lockNote) fm.note = r.lockNote; await fmLoad(true); }
  catch (e) { fm.error = e.status ? e.message : FM_FAILED; }
  delete fm.busy['g' + i];
  fmRender();
}
function fmBridgeHtml(b, stacked) {
  const arrow = stacked ? '<svg viewBox="0 0 14 34" aria-hidden="true"><path class="ln" d="M7 0 V22"/><path class="hd" d="M1 20 L7 33 L13 20 Z"/></svg>'
    : '<svg viewBox="0 0 92 14" preserveAspectRatio="none" aria-hidden="true"><path class="ln" d="M0 7 H80"/><path class="hd" d="M78 1 L91 7 L78 13 Z"/></svg>';
  return '<li class="fm-bridge ' + b.cls + '"><span>' + esc(b.text) + '</span>' + arrow + '</li>';
}
function fmMax() { return (fm.data && fm.data.maxModels) || 5; }
function fmAddButtonHtml(count, primary) {
  const full = count >= fmMax();
  return '<button type="button" data-fk="add"' + (primary ? ' class="rc-primary"' : '') + ' aria-expanded="' + !!fm.adding + '"' + (full ? ' disabled' : '') + ' onclick="fmAddOpen()">' + esc(primary ? RC_ADD_PRIMARY : FM_ADD) + '</button>' + (full ? '<small>' + mpWarnText(FM_TOO_MANY(fmMax())) + '</small>' : '');
}
function fmChainHtml(model, stacked) {          // a task that uses Everything else shows its cards as they are: "+ Add model" gives the task a list of its own
  const own = model.editable ? model.flow.length : 0;
  if (!model.flow.length && rcIs(fmShownTask())) return '<div class="fm-add fm-alone">' + fmAddButtonHtml(0, true) + '</div>';          // a custom route with no models yet: its card says so
  if (!model.flow.length) return '<p class="lm-muted" style="text-align:center;margin:28px 0 0">' + esc(FM_EMPTY) + '</p><div class="fm-add fm-alone">' + fmAddButtonHtml(0) + '</div>';
  let h = '<ol class="fm-chain' + (model.how === 'order' ? '' : ' tree') + '" aria-label="Models">';
  model.cards.forEach((c, i) => { if (i && model.how === 'order') h += fmBridgeHtml(model.bridges[i - 1], stacked); h += fmCardHtml(c, model.editable, model.cards.length); });
  return h + '<li class="fm-add">' + fmAddButtonHtml(own) + '</li></ol>';
}

// ---- the lines under the map: the legend (while something is wrong in an ordered flow), the counting note, the foot ----
function fmNotesHtml(t, model) {
  let h = '';
  const plain = t.plainNames || {}, key = [fm.task].concat(t.keys || []).find(k => plain[k]);          // one line: the picked task's, else the first of the entry's
  if (key) h += '<div class="lm-warn mp-plainline">' + mpPlainName(plain[key]) + '</div>';
  // An entry that stands for several tasks because SkyrimNet gives them one MultiProxy name: the short amber line (task_choices.name_clashes; the long one is on Quick Switch).
  // (Plain `multiproxy` already has its own line above when one shows.)
  const keys = t.keys || [];
  for (const c of (fm.data && fm.data.nameClashes) || []) {
    if (c.keys.filter(k => keys.includes(k)).length < 2 || (key && c.name === 'multiproxy')) continue;
    h += mpWarn(c.short, { cls: 'lm-warn fm-clash' });
  }
  const inside = fm.data && fm.data.countsStartedInside;
  if (model.counts && inside && inside[fm.period] && fm.data.countsSince) {
    let day = '';
    try { day = new Date(fm.data.countsSince * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'long' }); } catch (e) {}
    if (day) h += '<p class="lm-muted">' + esc(FM_SINCE(day)) + '</p>';
  }
  return h;
}
function fmLegendHtml(model) {
  if (model.how !== 'order' || !(model.dead || model.standing != null)) return '';
  const items = model.dead ? [FM_LEGEND.dead, FM_LEGEND.direct, FM_LEGEND.unused] : [FM_LEGEND.standing, FM_LEGEND.past[fm.period], FM_LEGEND.direct, FM_LEGEND.unused];
  return '<div class="fm-leg">' + items.map(x => '<span><i class="' + x[0] + '"></i>' + esc(x[1]) + '</span>').join('') + '</div>';
}
function fmSlowText(s) { return s ? (Math.round(s * 10) / 10) + ' s' : 'Off'; }
function fmAlso(t) {                                          // the other tasks of an entry that move with the one that was picked (spec 2)
  const keys = t.keys || [], labels = t.labels || [];
  if (keys.length < 2) return '';
  const picked = Math.max(0, keys.indexOf(fm.task));
  return fmNames(labels.filter((x, i) => i !== picked));
}
function fmSlowSelectHtml(slow) {
  const values = FM_SLOWS.slice();
  if (values.indexOf(slow || 0) < 0) values.push(slow);          // another saved value is kept and shown as itself
  return '<label>' + esc(FM_SLOW) + ' <select data-fk="slow" onchange="fmSlowSet(this.value)">' + values.map(v => '<option value="' + v + '"' + (v === (slow || 0) ? ' selected' : '') + '>' + esc(fmSlowText(v)) + '</option>').join('') + '</select></label>';
}
function fmFootHtml(t, model) {          // `t`: the task as drawn (with any unsaved changes)
  const ee = t.id === 'everything_else', dirty = !!fmDraftFor(t), saved = fmEntry(t.id) || t;
  const test = fm.test && fm.test.task === t.id ? fm.test : null;
  const off = dirty ? ' disabled' : '';
  const edits = model.editable && model.flow.length > 0;
  const slow = edits ? fmSlowSelectHtml(t.slow_limit_s) : '';
  const buttons = (ee ? '<button type="button" class="ghost" data-fk="edit" onclick="fmEditQuickSwitch()">' + esc(FM_EDIT_EE) + '</button>' : '') +
    (saved.hasRoute && !saved.setInRouting && !ee && !rcIs(saved) ? '<button type="button" class="ghost" data-fk="forget" title="' + esc(FM_FORGET_TIP) + '" onclick="fmForget()"' + off + '>' + esc(FM_FORGET) + '</button>' : '') +
    (saved.setInRouting && !rcIs(saved) ? '<button type="button" class="ghost" data-fk="back" title="' + esc(FM_SWITCH_BACK_TIP) + '" onclick="fmSwitchBack()"' + off + '>' + esc(FM_SWITCH_BACK) + '</button>' : '') +
    (saved.hasRoute ? '<button type="button" class="ghost" data-fk="test" onclick="fmTestFlow()"' + (dirty || (test && test.busy) ? ' disabled' : '') + '>' + esc(FM_TEST) + '</button>' +
      '<button type="button" class="ghost" data-fk="copy" onclick="fmCopyOpen()"' + off + '>' + esc(FM_COPY) + '</button>' : '');
  let h = fmLegendHtml(model) + (slow || buttons ? '<div class="fm-foot"><span>' + slow + '</span><span class="fm-grp">' + buttons + '</span></div>' : '');          // (no empty bar)
  if (test) h += '<div class="fm-test" role="status">' + (test.busy ? esc(typeof RT_TEST_BUSY === 'string' ? RT_TEST_BUSY : 'Testing…') : fmTestHtml(test)) + '</div>';
  const err = fm.error ? '<div class="fm-err lm-warn" role="alert">' + mpWarnBody(fm.error) + '</div>' : '';
  return h + (dirty ? fmStickHtml(fmUnsavedHtml(t, !model.flow.length || !model.editable) + err) : err);
}
function fmStickHtml(inner) { return '<div class="fm-stick">' + inner + '</div>'; }
// The unsaved bar, for a task and for the voice: `also` follows the sentence, `why` (HTML) sits under it.
function fmBarHtml(also, why, undo, save, saving, off) {
  const un = mpWarnParts(FM_UNSAVED);
  return '<div class="fm-unsaved"><span><b>' + esc(un.lead) + '</b> ' + esc(un.rest) + also + '<span class="fm-why">' + why + '</span></span><span class="fm-grp">' +
    '<button type="button" class="ghost" data-fk="undo" onclick="' + undo + '()"' + (saving ? ' disabled' : '') + '>' + esc(FM_UNDO) + '</button>' +
    '<button type="button" class="primary" data-fk="save" onclick="' + save + '()"' + (saving || off ? ' disabled' : '') + '>' + esc(saving ? FM_SAVING : FM_SAVE) + '</button></span></div>';
}
function fmUnsavedHtml(t, empty, invalid) {
  const also = fmAlso(t);
  return fmBarHtml(also ? ' ' + esc(FM_ALSO(also)) : '', empty ? mpWarnText(FM_NEEDS_MODEL) : invalid ? mpWarnText(FM_NEEDS_FIX) : esc(FM_UNSAVED_WHY),
    'fmDiscard', 'fmSave', fm.saving, empty || invalid || !fm.draft);
}
function fmRuleHtml(model) {
  const hows = (fm.data && fm.data.hows) || [];
  const can = model.editable && model.flow.length > 0;
  return '<span class="fm-seg" role="group" aria-label="Rule">' + hows.map((h, i) => '<button type="button" data-fk="how' + i + '" aria-pressed="' + (can && h.id === model.how) + '"' + (can ? '' : ' disabled') + ' onclick="fmHowSet(' + i + ')">' + esc(h.label) + '</button>').join('') + '</span>';
}
// Under the map: what was just switched back or copied, with its Undo. ("Switch all back to Quick Switch" is in Manage presets, routing_presets_ui.py.)
function fmLocked() { return fmAll().filter(t => t.setInRouting && !rcIs(t)); }
function fmUnderHtml() {
  const step = fm.data && fm.data.undo, dirty = fmDirty();
  let h = '';
  if (fm.note) h += '<div class="lm-warn" role="status" style="margin:0 0 10px">' + mpWarnBody(fm.note) + '</div>';
  if (step && FM_DONE[step.kind]) h += '<div class="fm-under" role="status"><span>' + esc(FM_DONE[step.kind](step.names)) + '</span><button type="button" class="ghost" data-fk="stepundo" onclick="fmStepUndo()"' + (dirty || fm.saving ? ' disabled' : '') + '>' + esc(FM_UNDO) + '</button></div>';
  return h;
}

// ---- drawing: only what changed is rewritten, and the button in use keeps the focus ----
function fmSet(id, html) {
  const el = document.getElementById(id);
  if (!el || el._h === html) return false;
  const a = document.activeElement;
  const key = a && el.contains && el.contains(a) && a.getAttribute ? a.getAttribute('data-fk') : null;
  el._h = html;
  el.innerHTML = html;
  if (key && el.querySelector) { const again = el.querySelector('[data-fk="' + key + '"]'); if (again && again.focus) again.focus(); }
  return true;
}
function fmStacked() { const c = document.getElementById('fmCanvas'); return !!c && c.clientWidth > 0 && c.clientWidth < 640; }
function fmCompact(count, ordered) {
  const c = document.getElementById('fmCanvas');
  if (!c || !c.clientWidth || count < 2) return false;
  const room = c.clientWidth - 32, between = (count - 1);          // (156 and 136: "+ Add model" after the last card)
  return count * 222 + between * (ordered ? 92 : 14) + 156 > room && count * 190 + between * (ordered ? 72 : 14) + 136 <= room;
}
function fmRender() {
  if (typeof rpsDraw === 'function') rpsDraw();          // the Routing preset bar (it hides itself where it has no part)
  if (fm.view !== 'map') {
    fmNotSetUpDraw();
    if (fm.draft && fm.data && !fmEntry(fm.draft.task)) fm.draft = null;
    if (fm.open) fmPickList();
    if (typeof faRender === 'function') faRender();
    fmFocusAfter('faTasks');
    return;
  }
  fmNotSetUpDraw();
  if (!fm.data) { if (fm.failed) fmSet('fmHub', fmErrLine(FM_LOAD_FAILED)); return; }
  if (typeof vbOn === 'function') { if (vbOn()) { vbRender(); return; } vbLeave(); }
  if (fm.drag !== null) return;                              // a card being dragged would be cut off by a redraw
  const entry = fm.draft ? fmEntry(fm.draft.task) : fmTask();          // the task with unsaved changes stays on screen until they are saved or undone
  if (fm.draft && !entry) { fm.draft = null; return fmRender(); }
  if (!entry) return;
  if (fm.test && fm.test.task !== entry.id && !fm.test.busy) fm.test = null;
  const t = fmDrawn(entry);
  const model = fmModel(t), stacked = fmStacked();
  fm.cards = model.cards; fm.targets = model.targets; fm.grey = model.grey || [];
  fm.until = model.cards.map(c => (c.rest ? { until: fm.at + c.m.resting.secondsLeft * 1000, note: c.note } : null));
  const name = document.getElementById('fmPickName');
  if (name && name.textContent !== fmName(t)) name.textContent = fmName(t);
  const btn = document.getElementById('fmPickBtn');
  if (btn) { btn.setAttribute('aria-label', 'Task: ' + fmName(t)); btn.title = fmName(t); }
  fmSet('fmRule', fmRuleHtml(model));
  fmSet('fmCustomBar', rcBarHtml(t));
  const ct = document.getElementById('fmCt'), head = rcIs(t) ? FM_HEAD_CUSTOM : FM_HEAD;
  if (ct && ct.textContent !== head) ct.textContent = head;
  for (const [id, p] of [['fmToday', 'today'], ['fmWeek', 'week']]) { const b = document.getElementById(id); if (b) b.setAttribute('aria-pressed', fm.period === p ? 'true' : 'false'); }
  const hub = fmHubHtml(t, model), box = document.getElementById('fmHub');
  if (box && box.classList) box.classList.toggle('fm-haspill', !!hub.pill);
  if (box && box.style && box.style.setProperty) box.style.setProperty('--fm-pillroom', (14 + 54 * Math.max(1, hub.pill)) + 'px');
  fmSet('fmHub', hub.html);
  const canvas = document.getElementById('fmCanvas');
  if (canvas && canvas.classList) { canvas.classList.toggle('fm-stack', stacked); canvas.classList.toggle('fm-compact', !stacked && fmCompact(model.cards.length, model.how === 'order')); }
  fmSet('fmChain', fmChainHtml(model, stacked));
  fmSet('fmNotes', fmNotesHtml(t, model));
  fmSet('fmFoot', fmFootHtml(t, model));
  fmSet('fmUnder', fmUnderHtml());
  fmFocusAfter('fmMap');
  if (fm.open) fmPickList();
  fmTick();
  fmWires();
}
function fmFocusAfter(rootId) {          // after a move, a removal or a pop-up the keyboard goes back to where it was working
  if (!fm.focus) return;
  const el = document.getElementById(rootId), again = el && el.querySelector ? el.querySelector('[data-fk="' + fm.focus + '"]') : null;
  fm.focus = null;
  if (again && again.focus) again.focus();
}
function fmNotSetUpDraw() {
  const off = !!(fm.data && fm.data.skyrimnetNotSetUp);
  fmSet('fmNotSetUp', off ? mpWarn(FM_NOT_SET_UP, { cls: 'lm-warn', attrs: 'style="margin:0 0 12px"', after: '<a class="lm-link" role="button" tabindex="0" data-fk="setup" onclick="fmSetUp()" onkeydown="if(event.key===\'Enter\'||event.key===\' \'){event.preventDefault();fmSetUp();}">' + esc(FM_SET_UP) + '</a>' }) : '');
}
function fmSetUp() { if (typeof wcOpen === 'function') wcOpen('again'); }
function fmTick() {                                           // the countdowns, from what was left when the answer arrived
  const root = document.getElementById('fmChain');
  if (!root || !root.querySelectorAll) return;
  root.querySelectorAll('[data-fm-rest]').forEach(el => {
    const u = fm.until[Number(el.getAttribute('data-fm-rest'))];
    if (u) { const text = u.note(fmClock((u.until - Date.now()) / 1000)); if (el.getAttribute('data-t') !== text) { el.setAttribute('data-t', text); el.innerHTML = mpWarnText(text); } }
  });
}
function fmLayout() {
  if (!fmPaneShown() || fm.view !== 'map') return;
  if (typeof vbOn === 'function' && vbOn()) { fmWires(); return; }
  const canvas = document.getElementById('fmCanvas');
  const how = (fm.cards.length && fmTask()) ? fmModel(fmDrawn(fmTask())).how : 'order';
  if (canvas && canvas.classList && (canvas.classList.contains('fm-stack') !== fmStacked() || canvas.classList.contains('fm-compact') !== (!fmStacked() && fmCompact(fm.cards.length, how === 'order')))) fmRender();
  else fmWires();
}
// The lines from the task box to the cards, measured where they really are on screen (so zoom, a scrolled row and a stacked list all come out right).
function fmWires() {
  const svg = document.getElementById('fmWiresSvg'), stage = document.getElementById('fmStage'), hub = document.getElementById('fmHub'), canvas = document.getElementById('fmCanvas');
  if (!svg || !stage || !hub || !hub.getBoundingClientRect) return;
  // The task box's row is as wide as the room, never a fraction wider: clientWidth rounds up at some display scalings, and a third of a pixel is enough for a sideways scrollbar.
  if (canvas && stage.style && canvas.clientWidth) stage.style.setProperty && stage.style.setProperty('--fm-view', (Math.floor(canvas.getBoundingClientRect().width) - (fmStacked() ? 24 : 32)) + 'px');
  const st = stage.getBoundingClientRect(), hb = hub.getBoundingClientRect();
  const nodes = stage.querySelectorAll ? Array.from(stage.querySelectorAll('[data-fm-card]')) : [];
  if (!nodes.length || !st.width) { svg.innerHTML = ''; return; }
  const stacked = fmStacked();
  const x0 = hb.left + hb.width / 2 - st.left, y0 = hb.bottom - st.top;
  const path = (i, kind, withHead) => {
    const nd = nodes[i];
    if (!nd) return '';
    const r = nd.getBoundingClientRect();
    let d, head;
    if (stacked) {
      const gutter = 12, x = r.left - st.left, y = r.top - st.top + 22;
      d = 'M' + x0 + ' ' + y0 + ' V' + (y0 + 16) + ' H' + gutter + ' V' + y + ' H' + (x - 1);
      head = 'M' + (x - 11) + ' ' + (y - 7) + ' L' + (x - 1) + ' ' + y + ' L' + (x - 11) + ' ' + (y + 7) + ' Z';
    } else {
      const x = r.left + r.width / 2 - st.left, y = r.top - st.top;
      d = 'M' + x0 + ' ' + y0 + ' V' + (y0 + 28) + ' H' + x + ' V' + (y - 1);
      head = 'M' + (x - 7) + ' ' + (y - 11) + ' L' + x + ' ' + (y - 1) + ' L' + (x + 7) + ' ' + (y - 11) + ' Z';
    }
    return '<path class="fm-wire ' + kind + '" d="' + d + '"/>' + (withHead ? '<path class="fm-head-' + kind + '" d="' + head + '"/>' : '');
  };
  svg.innerHTML = (fm.grey || []).map(i => path(i, 'base', false)).join('') + (fm.targets || []).map(x => path(x.i, x.kind, true)).join('');
}

// ---- the task drop-down ----
function fmPickToggle(ev) { if (ev) ev.stopPropagation(); if (fm.open) fmPickClose(true); else fmPickOpen(); }
function fmPickBtnKey(ev) { if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); fmPickOpen(); } }
function fmPickOpen() {
  const pop = document.getElementById('fmPop'), q = document.getElementById('fmSearch'), btn = document.getElementById('fmPickBtn');
  if (!pop || !fm.data) return;
  fm.open = true; pop.hidden = false; q.value = '';
  btn.setAttribute('aria-expanded', 'true');
  const cur = fmTask();
  fm.activeId = cur ? cur.id : null;
  fmPickList();
  q.focus();
}
function fmPickClose(refocus) {
  const was = fm.open;
  fm.open = false;
  const pop = document.getElementById('fmPop'), btn = document.getElementById('fmPickBtn');
  if (pop) pop.hidden = true;
  if (btn && btn.setAttribute) btn.setAttribute('aria-expanded', 'false');
  if (was && refocus && btn && btn.focus) btn.focus();
}
function fmMatches() {          // SkyrimNet's tasks, then the CUSTOM group (routing_custom_ui.py), then "+ New custom route…"
  const q = String((document.getElementById('fmSearch') || {}).value || '').trim().toLowerCase();
  const voice = fm.view !== 'advanced' && typeof vbEntry === 'function' ? vbEntry() : null;
  const hit = fmTasks().concat(voice ? [voice] : []).filter(t => !q || fmName(t).toLowerCase().includes(q))
    .sort((a, b) => fmName(a).localeCompare(fmName(b), undefined, { sensitivity: 'base' }));
  return hit.filter(t => !rcIs(t)).concat(hit.filter(t => rcIs(t)), [{ id: '__new', newCustom: true, keys: [], labels: [RC_NEW] }]);
}
function fmPickList() {
  fm.shown = fmMatches();
  if (!fm.shown.some(t => t.id === fm.activeId)) fm.activeId = fm.shown.length ? fm.shown[0].id : null;
  const cur = fmTask();
  const firstCustom = fm.shown.findIndex(t => rcIs(t) || t.newCustom);
  const none = fm.shown.every(t => t.newCustom) ? '<div class="fm-none lm-muted">' + esc(FM_NO_MATCH) + '</div>' : '';          // (the new-route line is always there)
  fmSet('fmList', none + fm.shown.map((t, i) => (i === firstCustom ? '<div class="rc-grp" role="presentation">' + esc(RC_GROUP) + '</div>' : '') +
    '<div class="fm-opt' + (t.id === fm.activeId ? ' cur' : '') + (t.newCustom ? ' rc-new' : '') + '" role="option" id="fmOpt' + i + '" aria-selected="' + (!!cur && cur.id === t.id) + '" onmousedown="event.preventDefault()" onclick="fmPickChoose(' + i + ')">' +
    (t.newCustom ? esc(RC_NEW) : rcIs(t) && fm.view !== 'advanced' ? rcOptHtml(t) : fm.view === 'advanced' ? '<span class="fm-optname">' + esc(fmName(t)) + '</span>' + (t.changed ? '<span class="fm-chgdot" role="img" aria-label="' + FM_CHANGED + '" title="' + FM_CHANGED + '"></span>' : '')
      : '<span class="fm-dot ' + t.dot + '"></span><span class="fm-optname">' + esc(fmName(t)) + '</span>' + (t.word ? '<small>' + esc(t.word) + '</small>' : '')) + '</div>').join('') || '<div class="fm-none lm-muted">' + esc(FM_NO_MATCH) + '</div>');
  fmPickMark(false);
}
function fmPickMark(scroll) {
  const q = document.getElementById('fmSearch'), i = fm.shown.findIndex(t => t.id === fm.activeId);
  if (q && q.setAttribute) q.setAttribute('aria-activedescendant', i >= 0 ? 'fmOpt' + i : '');
  fm.shown.forEach((t, k) => { const el = document.getElementById('fmOpt' + k); if (el && el.classList) el.classList.toggle('cur', k === i); });
  const el = document.getElementById('fmOpt' + i);
  if (scroll && el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
}
function fmSearchInput() { fm.activeId = null; fmPickList(); }
function fmPickKey(ev) {
  const n = fm.shown.length, i = fm.shown.findIndex(t => t.id === fm.activeId);
  if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); fmPickClose(true); return; }
  if (ev.key === 'Tab') { fmPickClose(); return; }
  if (!n) return;
  let to = null;
  if (ev.key === 'ArrowDown') to = Math.min(n - 1, i + 1);
  else if (ev.key === 'ArrowUp') to = Math.max(0, i - 1);
  else if (ev.key === 'PageDown') to = Math.min(n - 1, i + 8);
  else if (ev.key === 'PageUp') to = Math.max(0, i - 8);
  else if (ev.key === 'Enter') { ev.preventDefault(); if (i >= 0) fmPickChoose(i); return; }
  if (to === null) return;
  ev.preventDefault();
  fm.activeId = fm.shown[to].id;
  fmPickMark(true);
}
function fmPickChoose(i) {
  const t = fm.shown[i];
  if (!t) return;
  fmPickClose(true);
  if (t.newCustom) { rcOpen('new'); return; }
  const p = fmPending();
  if (p && p.task !== t.id) { fmAsk(() => fmSetTask(t.keys[0])); return; }
  fmSetTask(t.keys[0]);
}
function fmSetTask(key) {
  fm.task = key; fm.flash = {}; fm.test = null; fm.error = ''; fm.note = '';
  fmAddClose();
  if (typeof faForget === 'function') { faForget(); fa.about = {}; }
  try { localStorage.setItem('routing.task', key); } catch (e) {}
  const canvas = document.getElementById('fmCanvas');
  if (canvas) canvas.scrollLeft = 0;
  fmRender();
  if (fm.view === 'advanced') fmLoad(true);          // Task settings are read for the task on screen
}
function fmOpenTask(key) {          // a link from another page: that task's flow map
  const p = fmPending();
  if (p) { const d = fmEntry(p.task); if (d ? !d.keys.includes(key) : p.task !== key) { fmAsk(() => fmOpenTask(key)); return; } }
  fm.view = 'map'; fmSetTask(key); fmShow('map');
}
function fmPeriod(p) { fm.period = p === 'week' ? 'week' : 'today'; fmRender(); }
try { document.addEventListener('click', ev => { if (fm.open && !(ev.target && ev.target.closest && ev.target.closest('#fmPick'))) fmPickClose(); }); } catch (e) {}
try { document.addEventListener('visibilitychange', () => { if (!document.hidden && fm.timer) fmLoad(); }); } catch (e) {}

// ---- the buttons that act ----
function fmFail(ai, text) { fm.flash[ai] = text; setTimeout(() => { delete fm.flash[ai]; fmRender(); }, 8000); }
async function fmTryNow(i) {
  const c = fm.cards[i], key = 'c' + i;
  if (!c || fm.busy[key]) return;
  fm.busy[key] = true; fmRender();
  try { fmTake(await lmPost('/config/routing/try-now', { model: c.m.ai })); }
  catch (e) { fmFail(c.m.ai, e.message); }
  delete fm.busy[key];
  fmRender();
}
async function fmStartModel(i) {
  const c = fm.cards[i], key = 'c' + i;
  if (!c || !c.start || fm.busy[key]) return;
  fm.busy[key] = true; delete fm.flash[c.m.ai]; fmRender();
  try {
    const r = await lmPost(c.start.url, c.start.body);
    if (r && r.status === 'failed' && r.message) fmFail(c.m.ai, r.message);
    await fmLoad(true);
  } catch (e) { fmFail(c.m.ai, e.message); }
  delete fm.busy[key];
  fmRender();
}
async function fmTestFlow() {
  const t = fmTask();
  if (!t || !t.hasRoute || fm.draft || (fm.test && fm.test.busy)) return;
  fm.test = { task: t.id, busy: true };
  fmRender();
  let done;
  try { const r = await lmPost('/config/routing/test', { job: t.id }); done = { task: t.id, ok: !!r.ok, line: r.line || 'No reply came back.' }; }
  catch (e) { done = { task: t.id, ok: false, line: e.message || "Test failed · MultiProxy couldn't run the test." }; }
  if (fm.test && fm.test.task === t.id) fm.test = done;
  fmRender();
}
function fmEditQuickSwitch() { showMainTab('qswitch'); }          // Everything else can also be changed there while it is not set in Routing

// ---- editing: reorder, remove, the rule, the slow limit ----
function fmEditing() { const t = fm.draft ? fmEntry(fm.draft.task) : fmTask(); return t ? { entry: t, drawn: fmDrawn(t) } : null; }
function fmSayNow(text) { const el = document.getElementById('fmSay'); if (el) el.textContent = text; }
function fmList(drawn) { return drawn.usesEverythingElse ? [] : (drawn.flow || []).map(m => m.ai); }
function fmMoveTo(from, to) {
  const e = fmEditing();
  if (!e) return;
  const ais = fmList(e.drawn);
  if (from < 0 || from >= ais.length || to < 0 || to >= ais.length || from === to) return;
  const name = (e.drawn.flow[from] || {}).model || ais[from];
  const [one] = ais.splice(from, 1);
  ais.splice(to, 0, one);
  fm.focus = 'grip' + to;
  fmSayNow(FM_MOVED(name, fmRole(e.drawn.how, to)));
  return fmChange(e.entry, d => { d.ais = ais; });
}
function fmGripKey(ev, i) {
  const step = ev.key === 'ArrowLeft' || ev.key === 'ArrowUp' ? -1 : ev.key === 'ArrowRight' || ev.key === 'ArrowDown' ? 1 : 0;
  if (!step) return;
  ev.preventDefault();
  return fmMoveTo(i, i + step);
}
function fmRemove(i) {
  const e = fmEditing();
  if (!e) return;
  const ais = fmList(e.drawn);
  if (i < 0 || i >= ais.length) return;
  const name = (e.drawn.flow[i] || {}).model || ais[i];
  ais.splice(i, 1);
  fm.focus = ais.length ? 'x' + Math.min(i, ais.length - 1) : 'add';
  fmSayNow(FM_REMOVED(name));
  return fmChange(e.entry, d => { d.ais = ais; });
}
function fmDragStart(ev, i) {
  fm.drag = i;
  try { ev.currentTarget.classList.add('fm-dragging'); ev.dataTransfer.setData('text/plain', String(i)); ev.dataTransfer.effectAllowed = 'move'; } catch (e) {}
}
function fmDragOver(ev, i) {
  if (fm.drag === null) return;
  ev.preventDefault();
  if (i !== fm.drag) { try { ev.currentTarget.classList.add('fm-over'); } catch (e) {} }
}
function fmDragLeave(ev) { const el = ev.currentTarget; if (el && !(ev.relatedTarget && el.contains && el.contains(ev.relatedTarget)) && el.classList) el.classList.remove('fm-over'); }
function fmDragClear() { try { document.querySelectorAll('.fm-over, .fm-dragging').forEach(e => e.classList.remove('fm-over', 'fm-dragging')); } catch (e) {} }
function fmDrop(ev, i) {
  if (fm.drag === null) return;
  ev.preventDefault();
  const from = fm.drag;
  fm.drag = null;
  fmDragClear();
  return fmMoveTo(from, i);
}
function fmDragEnd() { if (fm.drag === null) return; fm.drag = null; fmDragClear(); fmRender(); }
function fmHowSet(i) {
  const e = fmEditing(), how = ((fm.data && fm.data.hows) || [])[i];
  if (!e || !how || e.drawn.usesEverythingElse || !(e.drawn.flow || []).length || e.drawn.how === how.id) return;
  return fmChange(e.entry, d => { d.how = how.id; });
}
function fmSlowSet(v) { const e = fmEditing(); if (e) return fmChange(e.entry, d => { d.slow = Number(v) || 0; }); }

// ---- "+ Add model": the picker the app already has (quick_switch_ui.py), drawn under the map ----
function fmAddKey() { return qs.open && String(qs.open.key).indexOf('r:') === 0 ? qs.open.key : null; }
function fmAddOpen() {
  const e = fmEditing();
  if (!e || typeof qs === 'undefined') return;
  if (fm.adding) { fmAddClose(); return; }
  const list = fmList(e.drawn);
  if (list.length >= fmMax()) return;
  qsDismissOthers('pick');
  const key = 'r:' + e.entry.id;
  delete qs.prep[key];
  qs.open = { key: key, ri: -1, which: 'service', q: '', hl: 0, head: FM_ADD_HEAD(fmName(e.entry)), skip: list };
  fm.adding = true; fm.addWarn = '';
  fmRender();
  fmAddDraw();
  qsEnsureOptions(e.entry.id);
  qsFocusSoon();
}
function fmAddClose(refocus) {
  if (!fm.adding) return;
  fm.adding = false; fm.addWarn = '';
  if (typeof qs !== 'undefined' && fmAddKey()) { qs.open = null; qs.items = []; }
  if (refocus) fm.focus = 'add';
  fmAddDraw();
  fmRender();
}
function fmAddDraw() {          // also called by the picker when it closes or reads again
  const box = typeof document !== 'undefined' ? document.getElementById('fmAdd') : null;
  if (!box) return;
  const open = typeof qs !== 'undefined' && fmAddKey();
  if (fm.adding && !open) { fm.adding = false; fm.focus = 'add'; setTimeout(fmRender, 0); }
  let h = '';
  if (fm.adding && open) h = (fm.addWarn ? mpWarn(fm.addWarn, { cls: 'lm-warn', attrs: 'role="alert"' }) : '') + '<table class="ov-table qs-table"><tbody>' + qsPickRow(1, null) + '</tbody></table>';
  box._h = h;
  box.innerHTML = h;
}
function fmAddPick(i) {
  const o = qs.open, it = qs.items[i], e = fmEditing();
  if (!o || !it || !e) return;
  if (o.which === 'service') {          // choosing a service only prepares; the model adds
    qs.prep[o.key] = it.id;
    qs.open = { key: o.key, ri: -1, which: 'model', q: '', hl: 0, head: o.head, skip: o.skip };
    fmAddDraw();
    qsFocusSoon();
    return;
  }
  const entry = (qs.opts[qsOptKey(o.key)] || {}).data, svc = entry && entry.services.find(s => s.service === qs.prep[o.key]);
  const chosen = { ai: it.id, name: it.name, service: svc ? svc.shown : '' };
  qs.open = null;
  return fmAddModel(chosen);
}
function fmAddModel(chosen) {
  const e = fmEditing();
  if (!e) return;
  const ais = fmList(e.drawn);
  fm.adding = false; fm.addWarn = '';
  fmAddDraw();
  if (ais.includes(chosen.ai)) { fm.error = FM_TWICE; fmRender(); return; }
  if (ais.length >= fmMax()) { fm.error = FM_TOO_MANY(fmMax()); fmRender(); return; }
  if (!fm.known[chosen.ai]) fm.known[chosen.ai] = { ai: chosen.ai, model: chosen.name, service: chosen.service, state: 'unknown', resting: null };
  ais.push(chosen.ai);
  fm.focus = 'add';
  fmSayNow(FM_ADDED(chosen.name));
  return fmChange(e.entry, d => {
    d.ais = ais;
  });
}

// ---- Save, Undo, and asking before unsaved changes are left behind ----
function fmDiscard() {
  fm.draft = null; fm.error = '';
  fmAddClose();
  if (typeof faForget === 'function') faForget();
  fmRender();
  return fmLoad(true);
}
// Sends one write. On a refusal because the saved setup moved on, the newer one is read and shown (spec 4). -> true when it was done.
async function fmWrite(url, body, failed) {
  try { fmTake(await lmPost(url, body)); fm.turn = (fm.turn || 0) + 1; fm.loading = false; return true; }
  catch (e) {
    if (e.code === 'stale') { fm.draft = null; fm.note = e.message; if (typeof faForget === 'function') faForget(); await fmLoad(true); }
    else fm.error = e.status ? e.message : failed;
    return false;
  }
}
async function fmSave() {
  const d = fm.draft;
  if (!d || fm.saving || !fmDraftAis(d).length) return false;
  fm.saving = true; fm.error = ''; fm.note = '';
  fmRender();
  // (when only the rule or the slow limit changed, the saved list is sent as it is written, so a line that names several models stays one line)
  const body = { task: d.task, version: d.version, ais: d.ais || d.savedAis, how: d.how, slow_limit_s: d.slow || null };
  if (d.settings && Object.keys(d.settings).length) body.task_settings = d.settings;          // only the services that were changed: every other one keeps what applies to it
  const done = await fmWrite('/config/routing/task', body, FM_SAVE_FAILED);
  fm.saving = false;
  if (done) { fm.draft = null; if (typeof faForget === 'function') faForget(); fmLoad(true); }
  fmRender();
  return done;
}
// Ask Save / Discard / Keep editing, then carry on with `go` (not when the person keeps editing, or the save is refused).
function fmAsk(go) {
  const d = fmPending(), box = document.getElementById('fmModal');
  if (!d) { go(); return; }
  fm.leave = go;
  fmAddClose();
  if (!box) return;
  box.innerHTML = '<div class="vc-dialog" role="alertdialog" aria-modal="true" aria-labelledby="fmLeaveTitle" tabindex="-1"><h3 id="fmLeaveTitle">' + esc(FM_LEAVE_TITLE(d.name)) + '</h3>' +
    '<div class="vc-ft"><button type="button" class="ghost" id="fmLeaveKeep" onclick="fmLeaveAnswer(\'keep\')">' + esc(FM_KEEP_EDITING) + '</button><button type="button" class="ghost" id="fmLeaveDiscard" onclick="fmLeaveAnswer(\'discard\')">' + esc(FM_DISCARD) + '</button>' +
    '<button type="button" class="primary" id="fmLeaveSave" onclick="fmLeaveAnswer(\'save\')"' + (d.canSave ? '' : ' disabled') + '>' + esc(FM_SAVE) + '</button></div></div>';
  box.style.display = 'flex';
  const k = document.getElementById('fmLeaveKeep');
  if (k && k.focus) k.focus();
}
function fmModalClose() { const box = document.getElementById('fmModal'); if (box) { box.style.display = 'none'; box.innerHTML = ''; box._h = null; } }
async function fmLeaveAnswer(answer) {
  const go = fm.leave, p = fmPending();
  fm.leave = null;
  fmModalClose();
  if (answer === 'keep') return;
  if (answer === 'save' && p && !(await p.save())) return;
  if (answer === 'discard' && p) p.discard();
  if (go) go();
}
// showMainTab asks this before it leaves the Routing tab (multiproxy.py).
function fmLeaveBlocked(which) {
  if (which === 'routing' || !fmPending() || !fmPaneShown()) return false;
  fmAsk(() => showMainTab(which));
  return true;
}
try { window.addEventListener('beforeunload', ev => { if (fmPending()) { ev.preventDefault(); ev.returnValue = ''; } }); } catch (e) {}
try { document.addEventListener('keydown', ev => { if (ev.key !== 'Escape') return; if (fm.leave) fmLeaveAnswer('keep'); else if (fm.copy) fmCopyClose(); }); } catch (e) {}

// ---- Switch back to Quick Switch, one task or all (spec 8): asks first, naming what goes ----
function fmBackQuestion(t) {
  const flow = t.flow || [], gone = [];
  if (flow.length > 1) gone.push(FM_REMOVES_BACKUPS(flow.slice(1).map(m => m.model)));
  if (t.slow_limit_s) gone.push(FM_REMOVES_SLOW(fmSlowText(t.slow_limit_s)));
  if (t.hasTaskSettings) gone.push(FM_REMOVES_SETTINGS);
  const also = fmAlso(t);
  return FM_ASK_BACK(fmName(t), gone, flow.length ? flow[0].model : '') + (also ? '\n' + FM_ALSO(also) : '');
}
async function fmSwitch(body, question, go) {
  if (fm.saving || fm.draft) return;
  if (!(await ownAsk(question, go, { lines: true }))) return;
  fm.saving = true; fm.error = ''; fm.note = ''; fm.test = null;
  await fmWrite('/config/routing/switch-back', body, FM_FAILED);
  fm.saving = false;
  fmRender();
}
function fmSwitchBack() { const t = fmTask(); if (t && t.setInRouting) return fmSwitch({ task: t.id, version: t.version }, fmBackQuestion(t), FM_SWITCH_GO); }
function fmSwitchAll() {
  const list = fmLocked();
  if (!list.length) return;
  const versions = {};
  for (const t of list) versions[t.id] = t.version;
  return fmSwitch({ all: true, tasks: versions }, FM_ASK_ALL(list.map(fmName)), FM_SWITCH_ALL_GO);
}
async function fmForget() {
  const t = fmTask();
  if (!t || fm.saving || fm.draft || t.setInRouting || !t.hasRoute) return;
  fm.saving = true; fm.error = ''; fm.note = ''; fm.test = null;
  await fmWrite('/config/routing/forget', { task: t.id, version: t.version }, FM_FAILED);
  fm.saving = false;
  fmRender();
}
async function fmStepUndo() {
  const step = fm.data && fm.data.undo;
  if (!step || fm.saving || fm.draft) return;
  fm.saving = true; fm.error = ''; fm.note = ''; fm.test = null;
  await fmWrite('/config/routing/undo', { id: step.id }, FM_FAILED);
  fm.saving = false;
  fmRender();
}

// ---- Copy flow to other tasks ----
function fmWhatNow(t) {
  if (t.usesEverythingElse) return FM_COPY_EE;
  return (t.flow || []).length ? FM_AND_MORE(t.flow[0].model, t.flow.length - 1) : FM_COPY_NONE;
}
function fmCopyOpen() {
  const t = fmTask();
  if (!t || !t.hasRoute || fm.draft) return;
  const hows = (fm.data && fm.data.hows) || [], rule = (hows.find(h => h.id === t.how) || {}).label || t.how;
  const targets = fmTasks().filter(x => x.id !== t.id).map(x => ({ id: x.id, name: fmName(x), now: fmWhatNow(x), version: x.version }));          // (the versions the person was shown)
  fm.copy = { from: t.id, version: t.version, targets: targets, ticked: {}, busy: false, error: '',
    what: fmWhatNow(t) + ' · ' + rule + (t.slow_limit_s ? ' · ' + FM_COPY_SLOW(fmSlowText(t.slow_limit_s)) : ''), name: fmName(t) };
  const box = document.getElementById('fmModal');
  if (!box) return;
  box.innerHTML = '<div class="vc-dialog fm-copy" role="dialog" aria-modal="true" aria-labelledby="fmCopyTitle" tabindex="-1"><h3 id="fmCopyTitle">' + esc(FM_COPY_TITLE) + '</h3>' +
    '<div class="fm-copysum" title="' + esc(FM_COPY_FROM(fm.copy.name, fm.copy.what)) + '">' + esc(FM_COPY_FROM(fm.copy.name, fm.copy.what)) + '</div><div class="lm-muted">' + esc(FM_COPY_NOTE) + '</div>' +
    '<input type="search" id="fmCopySearch" aria-label="' + esc(FM_COPY_SEARCH) + '" placeholder="' + esc(FM_COPY_SEARCH) + '" autocomplete="off" oninput="fmCopyFilter(this.value)"><div class="fm-copylist" id="fmCopyList">' +
    targets.map((x, i) => '<label id="fmCopyRow' + i + '"><input type="checkbox" onchange="fmCopyTick(' + i + ', this.checked)"><b title="' + esc(x.name) + '">' + esc(x.name) + '</b><small title="' + esc(FM_COPY_NOW(x.now)) + '">' + esc(FM_COPY_NOW(x.now)) + '</small></label>').join('') +
    '</div><div class="fm-copysum" id="fmCopySum" role="status"></div><div class="vc-ft"><button type="button" class="ghost" onclick="fmCopyClose()">' + esc(FM_CANCEL) + '</button><button type="button" class="primary" id="fmCopyGo" onclick="fmCopyApply()"></button></div></div>';
  box.style.display = 'flex';
  fmCopyDraw();
  const q = document.getElementById('fmCopySearch');
  if (q && q.focus) q.focus();
}
function fmCopyChosen() { return fm.copy.targets.filter((x, i) => fm.copy.ticked[i]); }
function fmCopyDraw() {          // only the summary and the button change: the list and the focus stay as they are
  if (!fm.copy) return;
  const chosen = fmCopyChosen(), sum = document.getElementById('fmCopySum'), go = document.getElementById('fmCopyGo');
  const words = fm.copy.error || FM_COPY_SUM(chosen.map(x => x.name));
  if (sum) { if (fm.copy.error) sum.innerHTML = mpWarn(words, { tag: 'span' }); else sum.textContent = words; sum.title = fm.copy.error ? mpWarnPlain(words) : words; sum.className = 'fm-copysum'; }
  if (go) { go.textContent = FM_COPY_GO(chosen.length); go.disabled = !chosen.length || fm.copy.busy; }
}
function fmCopyTick(i, on) { if (!fm.copy) return; fm.copy.ticked[i] = !!on; fm.copy.error = ''; fmCopyDraw(); }
function fmCopyFilter(v) {
  if (!fm.copy) return;
  const q = String(v || '').trim().toLowerCase();
  fm.copy.targets.forEach((x, i) => { const row = document.getElementById('fmCopyRow' + i); if (row && row.style) row.style.display = !q || x.name.toLowerCase().includes(q) ? '' : 'none'; });
}
function fmCopyClose() { fm.copy = null; fmModalClose(); fm.focus = 'copy'; fmRender(); }
async function fmCopyApply() {
  const c = fm.copy;
  if (!c || c.busy) return;
  const to = {};
  for (const x of fmCopyChosen()) to[x.id] = x.version;
  if (!Object.keys(to).length) return;
  c.busy = true; fmCopyDraw();
  try {
    fmTake(await lmPost('/config/routing/copy', { from: c.from, version: c.version, to: to }));
    fm.turn = (fm.turn || 0) + 1; fm.loading = false; fm.error = ''; fm.note = '';
    fmCopyClose();
  } catch (e) {
    c.busy = false;
    if (e.code === 'stale') { fm.note = e.message; fmCopyClose(); return fmLoad(true); }
    c.error = e.status ? e.message : FM_FAILED;
    fmCopyDraw();
  }
}
""" + routing_custom_ui.JS
