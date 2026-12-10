# SkyrimNet MultiProxy Activity (the optional second plugin)

Tells MultiProxy when the player is typing, has the mic on or is fighting, so background voice work waits. Part of the mod download, separate from
`SkyrimNetMultiProxy.dll`: this gives **load independence** (whether this one loads has no bearing on the main one), not protection against a crash.

## What it sends (`POST /local/skyrim/activity`)

`{"session": "<hex, one per run>", "seq": 12, "typing": false, "mic": true, "combat": false}`

| Field | Where it comes from (looked at 4 times a second) |
| :--- | :--- |
| `typing` | `ControlMap.textEntryCount > 0`: a text box has the keyboard (the console counts too) |
| `mic` | Papyrus `SkyrimNetApi.IsRecordingInput()` |
| `combat` | `PlayerCharacter.IsInCombat()` |

Sent on connect, on every change, every 3 s while anything is on, and again after a pause when MultiProxy did not take it. All three are reset at a save load,
a new game and the main menu. No words, names or key presses. The game thread never touches the network.

## Where it runs

| Game | Needs | State |
| :--- | :--- | :--- |
| 1.6.x | Address Library (`versionlib-<version>.bin`) | the signals were measured with the timing probe (same calls); this build not yet run in game |
| 1.5.97 | Address Library (`version-<version>.bin`) | not run |
| VR | VR Address Library (`version-1-4-15-0.csv`) | built in, not run |
| 1.7.x and later | | **does nothing**: this game library does not cover it |

Without its Address Library file, or on a game it does not know, it loads and does nothing. That check is made before `SKSE::Init`, because the library
otherwise ends the game with an error box.

## Library and licence

CommonLibSSE-NG, `alandtse/CommonLibVR` branch `ng` (checked: MIT, 4.31.0). The configure step stops on a checkout that is not MIT. The newer
`alandtse/CommonLibSSE-NG`, which covers 1.7, is GPL-3.0-or-later with a modding exception: not used.

## Build

In an x64 developer prompt with `COMMONLIB_SSE_FOLDER` and `VCPKG_ROOT` set:

```
.\skyrim-activity\build.ps1 -BuildDir <folder outside the repo> [-AddTo <path to SkyrimNetMultiProxy.zip>]
```

`-AddTo` puts `SKSE/Plugins/SkyrimNetMultiProxyActivity.dll` and `...-licenses.txt` into the mod zip; `installer/build.py` accepts both or neither.
Its own log: `Documents\My Games\<Skyrim folder>\SKSE\SkyrimNet MultiProxy Activity.log`.
