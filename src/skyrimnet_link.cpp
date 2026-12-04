// See skyrimnet_link.h. Pure Win32 + the standard library: no game library, no Address Library.
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <windows.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <string_view>
#include <thread>
#include <utility>
#include <vector>

#include "skyrimnet_link.h"

namespace sn {

namespace {

using Clock = std::chrono::steady_clock;

struct Link {
    Api api;
    mp::InstallInfo info;
    Roster roster;
    bool vr = false;
    mp::LogFn log = nullptr;
    PostFn post = nullptr;
    LinkOptions opt;
    Inbox inbox;
    std::thread worker;
    std::vector<std::uint64_t> callbackIds;
    std::atomic<bool> stopping{false};
    std::atomic<bool> loadPending{false};

    explicit Link(std::size_t capacity) : inbox(capacity) {}
};

// Leaked on purpose: SkyrimNet may still hold our callbacks while the process ends.
Link* g_link = nullptr;
std::atomic<bool> g_exiting{false};
// MultiProxy took "started" (set from the start-up thread, which may finish before or after Start).
std::atomic<bool> g_channelReady{false};

void Say(int level, const std::string& text)
{
    if (g_link && g_link->log) g_link->log(level, text.c_str());
}

// What SkyrimNet calls, on its own thread pool: copy, queue, return. Nothing else.
void OnEvent(const char* type, const char* json)
{
    if (g_exiting.load(std::memory_order_relaxed)) return;
    Link* link = g_link;
    if (!link || link->stopping.load(std::memory_order_relaxed)) return;
    link->inbox.Push(RawEvent{type, json ? std::string(json) : std::string()});
}

// Logs at most once per failureLogEveryMs; the words and names are never part of it.
class RateLimitedLog {
public:
    void Maybe(int everyMs, int level, const std::string& text)
    {
        const auto now = Clock::now();
        if (last_ && now - *last_ < std::chrono::milliseconds(everyMs)) return;
        last_ = now;
        Say(level, text);
    }

private:
    std::optional<Clock::time_point> last_;
};

// Asks SeverActions, on the game thread, which candidates are its companions and which it has
// following the player (FollowerKind). False when the game thread didn't answer in time (a menu or a
// load can hold it): then nothing is sent this round.
bool AskRoster(Link& link, const std::vector<Candidate>& candidates, std::vector<Candidate>& onRoster)
{
    struct Answer {
        std::mutex mutex;
        std::condition_variable cv;
        bool done = false;
        std::vector<std::uint32_t> bits;
    };
    auto answer = std::make_shared<Answer>();
    std::vector<std::uint32_t> ids;
    for (const Candidate& c : candidates) ids.push_back(c.formId);
    auto busy = link.roster.busyReasons;
    const bool queued = link.roster.onGameThread([answer, ids, busy] {
        std::vector<std::uint32_t> bits;
        bits.reserve(ids.size());
        for (const std::uint32_t id : ids) bits.push_back(busy(id));
        std::lock_guard<std::mutex> lock(answer->mutex);
        answer->bits = std::move(bits);
        answer->done = true;
        answer->cv.notify_all();
    });
    if (!queued) return false;

    std::unique_lock<std::mutex> lock(answer->mutex);
    const auto end = Clock::now() + std::chrono::milliseconds(link.opt.rosterWaitMs);
    while (!answer->done) {
        if (link.stopping.load() || g_exiting.load() || Clock::now() >= end) return false;
        answer->cv.wait_for(lock, std::chrono::milliseconds(200));
    }
    onRoster.clear();
    for (std::size_t i = 0; i < candidates.size() && i < answer->bits.size(); ++i) {
        if (const char* kind = FollowerKind(answer->bits[i])) {
            onRoster.push_back(candidates[i]);
            onRoster.back().kind = kind;
        }
    }
    return true;
}

void WorkerLoop(Link& link)
{
    RateLimitedLog sendFailed, queueFull, rosterLate;
    std::optional<Clock::time_point> nextCompanions;
    bool sessionPending = false;
    Clock::time_point sessionStarted{}, nextSessionTry{};
    std::optional<std::string> lastPlace;

    auto alive = [&] { return !link.stopping.load() && !g_exiting.load(); };
    auto send = [&](const Message& m) {
        if (!link.post(link.info, m)) {
            sendFailed.Maybe(link.opt.failureLogEveryMs, 1,
                             std::string("MultiProxy did not take a message from SkyrimNet's events (") + m.path +
                                 "); dropped it. Is MultiProxy still running?");
        }
    };

    while (alive()) {
        if (!g_channelReady.load()) {
            std::this_thread::sleep_for(std::chrono::milliseconds(200));
            continue;
        }
        auto now = Clock::now();

        if (link.loadPending.exchange(false)) {
            sessionPending = true;
            sessionStarted = nextSessionTry = now;
            lastPlace.reset();  // a different playthrough: say where the player is again
        }

        if (sessionPending && now >= nextSessionTry) {
            std::string saveId;
            if (link.api.getSaveUniqueId) {
                try { saveId = link.api.getSaveUniqueId(); } catch (...) { saveId.clear(); }
            }
            if (!saveId.empty()) {
                send(SessionMessage(saveId, link.vr));
                sessionPending = false;
                nextCompanions = now;
            } else if (!link.api.getSaveUniqueId) {
                sessionPending = false;  // an older SkyrimNet: no playthrough id to send
                nextCompanions = now;
            } else if (now - sessionStarted >= std::chrono::milliseconds(link.opt.sessionGiveUpMs)) {
                sessionPending = false;
                nextCompanions = now;
                Say(0, "SkyrimNet had no id for this playthrough yet; it will be sent after the next load");
            } else {
                nextSessionTry = now + std::chrono::milliseconds(link.opt.sessionRetryMs);
            }
        }

        if (nextCompanions && now >= *nextCompanions && link.api.getActorEngagement) {
            nextCompanions = now + std::chrono::milliseconds(link.opt.companionsEveryMs);
            bool memoryReady = true;
            if (link.api.isMemorySystemReady) {
                try { memoryReady = link.api.isMemorySystemReady(); } catch (...) { memoryReady = false; }
            }
            if (memoryReady) {
                std::string engagement;
                try { engagement = link.api.getActorEngagement(10, true, true, 300.0, 3600.0); } catch (...) { engagement.clear(); }
                Message m;
                if (CompanionsFromEngagement(engagement, link.api.formIdToUuid, m)) send(m);

                // Real followers, from SeverActions' roster: asked about a wider slice of the same list.
                if (link.roster.Usable()) {
                    std::string wide;
                    try {
                        wide = link.api.getActorEngagement(link.opt.followerCandidates, true, true, 300.0, 3600.0);
                    } catch (...) {
                        wide.clear();
                    }
                    mp::Json probe;
                    if (mp::ParseJson(wide, probe) && probe.type == mp::Json::Type::Array) {
                        const auto candidates = CandidatesFromEngagement(wide, static_cast<std::size_t>(link.opt.followerCandidates));
                        std::vector<Candidate> onRoster;
                        if (AskRoster(link, candidates, onRoster)) {
                            send(FollowersMessage(onRoster, link.api.formIdToUuid, "severactions"));
                        } else if (alive()) {
                            rosterLate.Maybe(link.opt.failureLogEveryMs, 0,
                                             "The game was busy; your companions and who is following you (from SeverActions) will be sent next time");
                        }
                    }
                }
            }
        }

        // Wait for an event, but no longer than the next timer needs.
        int waitMs = 1000;
        auto until = [&](Clock::time_point t) {
            const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(t - Clock::now()).count();
            waitMs = std::clamp(static_cast<int>(std::max<long long>(ms, 0)), 0, waitMs);
        };
        if (sessionPending) until(nextSessionTry);
        if (nextCompanions && link.api.getActorEngagement) until(*nextCompanions);

        RawEvent e;
        if (link.inbox.WaitPop(e, std::max(waitMs, 1))) {
            if (std::string_view(e.type) == kPlaceEvent) {
                std::string place;
                if (PlaceFromEvent(e.json, place) && (!lastPlace || *lastPlace != place)) {
                    lastPlace = place;
                    send(PlaceMessage(place));
                }
            } else {
                Message m;
                if (SpokeFromEvent(e.type, e.json, m)) send(m);
            }
        }

        if (const std::size_t dropped = link.inbox.TakeDropped()) {
            queueFull.Maybe(link.opt.failureLogEveryMs, 1,
                            "SkyrimNet sent events faster than MultiProxy took them; dropped " + std::to_string(dropped) +
                                " of the oldest");
        }
    }
}

}  // namespace

bool FindSeverActions(Roster& roster)
{
    roster.busyReasons = nullptr;
    HMODULE dll = GetModuleHandleW(L"SeverActionsNative.dll");
    if (!dll) return false;
    auto getVersion = reinterpret_cast<int (*)()>(GetProcAddress(dll, "SAAPI_GetVersion"));
    if (!getVersion || getVersion() < 1) return false;
    roster.busyReasons = reinterpret_cast<decltype(roster.busyReasons)>(GetProcAddress(dll, "SAAPI_GetBusyReasons"));
    return roster.busyReasons != nullptr;
}

bool FindSkyrimNet(Api& api)
{
    api = Api{};
    HMODULE dll = GetModuleHandleW(L"SkyrimNet.dll");
    if (!dll) return false;
    auto getVersion = reinterpret_cast<int (*)()>(GetProcAddress(dll, "PublicGetVersion"));
    if (!getVersion) return false;
    api.version = getVersion();

    // Only what the reported version should have, as SkyrimNet's own FindFunctions() does; a
    // pointer can still be null if an export is missing, so callers check the pointer.
    if (api.version >= 3) {
        api.getActorEngagement = reinterpret_cast<decltype(api.getActorEngagement)>(GetProcAddress(dll, "PublicGetActorEngagement"));
        api.formIdToUuid = reinterpret_cast<decltype(api.formIdToUuid)>(GetProcAddress(dll, "PublicFormIDToUUID"));
        api.isMemorySystemReady = reinterpret_cast<decltype(api.isMemorySystemReady)>(GetProcAddress(dll, "PublicIsMemorySystemReady"));
    }
    if (api.version >= 5) {
        api.registerEventCallback = reinterpret_cast<decltype(api.registerEventCallback)>(GetProcAddress(dll, "PublicRegisterEventCallback"));
        api.unregisterEventCallback = reinterpret_cast<decltype(api.unregisterEventCallback)>(GetProcAddress(dll, "PublicUnregisterEventCallback"));
    }
    if (api.version >= 7) {
        api.getSaveUniqueId = reinterpret_cast<decltype(api.getSaveUniqueId)>(GetProcAddress(dll, "PublicGetSaveUniqueID"));
    }
    return true;
}

bool PostOverChannel(const mp::InstallInfo& info, const Message& m)
{
    int status = 0;
    return mp::HttpCall(info, "POST", m.path, m.body, 2000, &status) && status == 200;
}

bool Start(const Api& api, const mp::InstallInfo& info, bool vr, mp::LogFn log, PostFn post, const LinkOptions& options,
           const Roster& roster)
{
    if (g_link) return false;  // once per game
    auto say = [log](int level, const std::string& text) { if (log) log(level, text.c_str()); };

    if (api.version <= 0) {
        say(0, "SkyrimNet is not loaded; not listening for who is talking");
        return false;
    }
    if (api.version < kMinimumApiVersion || !api.registerEventCallback) {
        say(1, "SkyrimNet's API is v" + std::to_string(api.version) + "; who is talking needs v" + std::to_string(kMinimumApiVersion) +
                   " or newer. Not listening.");
        return false;
    }

    auto* link = new Link(options.queueCapacity);
    link->api = api;
    link->info = info;
    link->roster = roster;
    link->vr = vr;
    link->log = log;
    link->post = post ? post : PostOverChannel;
    link->opt = options;
    g_link = link;

    std::vector<const char*> types(std::begin(kSpokenEvents), std::end(kSpokenEvents));
    types.push_back(kPlaceEvent);
    int registered = 0;
    for (const char* type : types) {
        std::uint64_t id = 0;
        try {
            id = api.registerEventCallback(type, [type](const char* json) { OnEvent(type, json); });
        } catch (...) {
            id = 0;
        }
        if (id) {
            link->callbackIds.push_back(id);
            ++registered;
        }
    }
    if (registered == 0) {
        g_link = nullptr;
        say(1, "SkyrimNet (API v" + std::to_string(api.version) + ") would not take any event listener; not listening");
        return false;
    }

    link->worker = std::thread([link] { WorkerLoop(*link); });

    std::string what = "who is talking, where you are";
    if (api.getSaveUniqueId) what += ", which playthrough";
    if (api.getActorEngagement) what += ", who you spend time with";
    if (api.getActorEngagement && roster.Usable()) what += ", your companions and who is following you (from SeverActions)";
    say(0, "Listening to SkyrimNet (API v" + std::to_string(api.version) + ", " + std::to_string(registered) + " of " +
               std::to_string(types.size()) + " events) and passing on " + what);
    return true;
}

void ChannelReady()
{
    g_channelReady.store(true);  // the worker looks every 200 ms until this is set
}

void GameLoaded()
{
    if (!g_link) return;
    g_link->loadPending.store(true);
    g_link->inbox.Wake();
}

void StopAtExit()
{
    // Flags only. SkyrimNet's callbacks are NOT unregistered here: its thread pool is already gone
    // and a lock it held could never be released, so calling into it now could hang the game on exit.
    g_exiting.store(true);
    if (g_link) g_link->stopping.store(true);
}

void Shutdown()
{
    g_channelReady.store(false);
    Link* link = g_link;
    if (!link) return;
    link->stopping.store(true);
    if (link->api.unregisterEventCallback) {
        for (const std::uint64_t id : link->callbackIds) {
            try { link->api.unregisterEventCallback(id); } catch (...) {}
        }
    }
    link->callbackIds.clear();
    link->inbox.Stop();
    if (link->worker.joinable()) link->worker.join();
    g_link = nullptr;  // the Link itself is leaked on purpose (see g_link)
}

void DeliverForTest(const char* type, const char* json) { OnEvent(type, json); }

std::size_t QueuedForTest() { return g_link ? g_link->inbox.Size() : 0; }

}  // namespace sn
