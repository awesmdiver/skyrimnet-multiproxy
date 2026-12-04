#pragma once
// The mod's link to SkyrimNet's public C++ API: it listens to a few of SkyrimNet's events and
// passes them to MultiProxy on the local channel (who is talking, where the player is, which
// playthrough, who the player spends time with). See skyrimnet_events.h for the messages.
//
// SkyrimNet is found at run time by name, the way SkyrimNet's MIT-licensed example plugin does it
// (github.com/FatelessAI/SkyrimNet-ExamplePlugin, sdk/cpp/PublicAPI.h); only the functions used
// here are declared, with plain types and no game library. No SkyrimNet: nothing happens.

#include <cstdint>
#include <functional>
#include <string>

#include "multiproxy_channel.h"
#include "skyrimnet_events.h"

namespace sn {

// The SkyrimNet functions this mod calls. Signatures ported from SkyrimNet's public SDK header
// (sdk/cpp/PublicAPI.h, Copyright (c) 2025-2026 Fateless.Ai, MIT). std::string and std::function
// cross the DLL boundary there, so the mod is built with the same Visual Studio (v143+) toolset.
struct Api {
    int version = 0;
    std::uint64_t (*registerEventCallback)(const char* eventType, std::function<void(const char*)> callback) = nullptr;  // v5
    bool (*unregisterEventCallback)(std::uint64_t callbackId) = nullptr;                                                 // v5
    std::string (*getSaveUniqueId)() = nullptr;                                                                           // v7
    std::string (*getActorEngagement)(int maxCount, bool excludePlayer, bool playerEventsOnly, double shortWindowSeconds,
                                      double mediumWindowSeconds) = nullptr;                                             // v3
    std::uint64_t (*formIdToUuid)(std::uint32_t formId) = nullptr;                                                        // v3
    bool (*isMemorySystemReady)() = nullptr;                                                                              // v3
};

// Event callbacks arrived in SkyrimNet's API v5.
inline constexpr int kMinimumApiVersion = 5;

// SeverActions' companion roster (optional; nothing happens without it). Found by name in
// SeverActionsNative.dll from the C exports its public API docs list (SKSE/Plugins/SeverActions/API/
// NATIVE_API.md, read 2026-12-04). SeverActions has no licence, so these declarations are our own,
// written from those docs; nothing is copied from its headers or code.
struct Roster {
    // SAAPI_GetBusyReasons(formId): bits of what holds the actor; 1024 = on its roster (a
    // companion), 1 = it leads them with its follow package (companion or casual follower).
    // sn::FollowerKind turns them into "companion" / "following". Game thread only, so it is always
    // called through onGameThread.
    std::uint32_t (*busyReasons)(std::uint32_t formId) = nullptr;
    // Runs a function once on the game's main thread (SKSE's task interface). False when it can't.
    bool (*onGameThread)(std::function<void()> fn) = nullptr;

    bool Usable() const { return busyReasons && onGameThread; }
};

// Fills in busyReasons when SeverActionsNative.dll is loaded with API version 1 or newer.
bool FindSeverActions(Roster& roster);

// Finds SkyrimNet.dll among the loaded modules (SKSE has loaded every plugin by kDataLoaded) and
// fills in what its API version has. False when it is not loaded or has no PublicGetVersion.
bool FindSkyrimNet(Api& api);

// Sends one message; true when MultiProxy answered 200. Swappable for the tests.
using PostFn = bool (*)(const mp::InstallInfo& info, const Message& m);
bool PostOverChannel(const mp::InstallInfo& info, const Message& m);

struct LinkOptions {
    int companionsEveryMs = 2 * 60 * 1000;
    int sessionRetryMs = 3000;
    int sessionGiveUpMs = 5 * 60 * 1000;
    int failureLogEveryMs = 60 * 1000;
    std::size_t queueCapacity = 50;
    // Real followers: how many of the engaged actors to ask about, and how long to wait for the game thread.
    int followerCandidates = 50;
    int rosterWaitMs = 5000;
};

// Starts listening (registers the callbacks and starts the worker). Call once, at kDataLoaded.
// Writes one log line either way. False when SkyrimNet is missing or too old: nothing else happens.
// With a usable roster, the real followers are sent too ("followers"), on the companions timer.
bool Start(const Api& api, const mp::InstallInfo& info, bool vr, mp::LogFn log, PostFn post = PostOverChannel,
           const LinkOptions& options = {}, const Roster& roster = {});

// MultiProxy took "started": the worker may send from now on (until then events wait in the capped queue).
void ChannelReady();

// A save finished loading, or a new game started: send the playthrough id, then the companions.
void GameLoaded();

// At process exit, just before "closed": only sets a flag (the loader lock is held and every other
// thread is already gone, so no locks, no joins and no calls into SkyrimNet).
void StopAtExit();

// A full stop: unregisters the callbacks, stops and joins the worker. For the tests; SKSE never
// unloads a plugin, so in the game the exit path is StopAtExit.
void Shutdown();

// For the tests: hands an event to the same function SkyrimNet calls.
void DeliverForTest(const char* type, const char* json);
std::size_t QueuedForTest();

}  // namespace sn
