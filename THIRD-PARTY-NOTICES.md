# Third-party notices — the Skyrim mod

The Skyrim mod (`SkyrimNetMultiProxy.dll`) is MIT licensed, like the rest of this repository (see `LICENSE`).
It no longer uses CommonLibSSE-NG and needs no Address Library. The only third-party code in it is a small port
from SkyrimNet's MIT-licensed plugin SDK (below).

## SKSE (Skyrim Script Extender)

The mod is loaded by SKSE and talks to it through the plugin interface SKSE documents. The layout of the
few interface structures (`SKSEPluginVersionData`, `PluginInfo`, `SKSEInterface`) in `src/skse_plugin_api.h`
follows the comments in SKSE64's public `PluginAPI.h`; the structures are written out again there and no SKSE
code is linked into the mod.

SKSE is by Ian Patterson, Stephen Abel, Paul Connelly, Adam Rippon and Brendan Borthwick —
https://skse.silverlock.org/ (source: https://github.com/ianpatt/skse64).

## SkyrimNet's plugin SDK (MIT)

The mod listens to SkyrimNet's public events. How it finds SkyrimNet's API at run time, and the signatures of
the few functions it calls (`PublicGetVersion`, `PublicRegisterEventCallback`, `PublicUnregisterEventCallback`,
`PublicGetSaveUniqueID`, `PublicGetActorEngagement`, `PublicFormIDToUUID`, `PublicIsMemorySystemReady`),
are ported from SkyrimNet's MIT-licensed example plugin and SDK header (`src/skyrimnet_link.h` and `.cpp`).

- Source: https://github.com/FatelessAI/SkyrimNet-ExamplePlugin (`sdk/cpp/PublicAPI.h`,
  `examples/03-cpp-native/src/SkyrimNetBridge.cpp`), read 2026-12-04.
- Copyright (c) 2025-2026 Fateless.Ai (SDK header); Copyright (c) 2026 MinLL (repository).
- Licence: MIT.

> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
> documentation files (the "Software"), to deal in the Software without restriction, including without limitation
> the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and
> to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of
> the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
> THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
> CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
> IN THE SOFTWARE.

SkyrimNet itself is not open source and none of its code is in the mod; the mod only calls it when it is installed.

## Earlier releases

Earlier mod builds (up to the 4.0.0 Skyrim 1.7 build) were built with CommonLibSSE-NG (MIT for the
CharmedBaryon version, GPL-3.0-or-later with a modding exception for the alandtse version). Their licence
files ship with those builds only.
