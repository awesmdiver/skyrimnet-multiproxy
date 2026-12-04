// Tests for src/skyrimnet_events.cpp and src/skyrimnet_link.cpp with a stand-in SkyrimNet and a
// stand-in MultiProxy (no game, no network). Build + run: build.ps1
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <windows.h>

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <functional>
#include <mutex>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include "multiproxy_channel.h"
#include "skyrimnet_events.h"
#include "skyrimnet_link.h"

static int failures = 0;
#define CHECK(cond)                                                                       \
    do {                                                                                  \
        if (!(cond)) { std::printf("FAIL line %d: %s\n", __LINE__, #cond); ++failures; } \
    } while (0)

// ---- stand-in MultiProxy and log -----------------------------------------------------------------

static std::mutex g_mutex;
static std::vector<std::pair<std::string, std::string>> g_posted;  // path, body
static bool g_answer = true;
static std::vector<std::string> g_logLines;

static bool FakePost(const mp::InstallInfo&, const sn::Message& m)
{
    std::lock_guard<std::mutex> lock(g_mutex);
    g_posted.emplace_back(m.path, m.body);
    return g_answer;
}

static void FakeLog(int, const char* text)
{
    std::lock_guard<std::mutex> lock(g_mutex);
    g_logLines.emplace_back(text);
}

static size_t PostedCount()
{
    std::lock_guard<std::mutex> lock(g_mutex);
    return g_posted.size();
}

static std::vector<std::pair<std::string, std::string>> Posted()
{
    std::lock_guard<std::mutex> lock(g_mutex);
    return g_posted;
}

static void ClearAll()
{
    std::lock_guard<std::mutex> lock(g_mutex);
    g_posted.clear();
    g_logLines.clear();
    g_answer = true;
}

static bool WaitFor(const std::function<bool()>& cond, int ms = 3000)
{
    const auto end = std::chrono::steady_clock::now() + std::chrono::milliseconds(ms);
    while (std::chrono::steady_clock::now() < end) {
        if (cond()) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    return cond();
}

// ---- stand-in SkyrimNet ---------------------------------------------------------------------------

static std::vector<std::pair<std::string, std::function<void(const char*)>>> g_callbacks;
static std::vector<std::uint64_t> g_unregistered;
static std::string g_saveId = "save-abc";

static std::uint64_t FakeRegister(const char* type, std::function<void(const char*)> cb)
{
    g_callbacks.emplace_back(type, std::move(cb));
    return g_callbacks.size();
}
static bool FakeUnregister(std::uint64_t id)
{
    g_unregistered.push_back(id);
    return true;
}
static std::string FakeSaveId() { return g_saveId; }
static std::string FakeEngagement(int, bool, bool, double, double)
{
    return R"([{"formId":655544,"name":"Lydia","recentEventCountMedium":3,"recentMemoryImportanceMedium":1.5},
               {"formId":20,"name":"Player","recentEventCountMedium":99},
               {"formId":1234,"name":"Gisli","recentEventCountMedium":7,"recentMemoryImportanceMedium":0}])";
}
static std::uint64_t FakeUuid(std::uint32_t formId) { return 1000000000000ull + formId; }
static bool FakeReady() { return true; }

static sn::Api FakeApi(int version)
{
    sn::Api api;
    api.version = version;
    api.registerEventCallback = FakeRegister;
    api.unregisterEventCallback = FakeUnregister;
    api.getSaveUniqueId = version >= 7 ? FakeSaveId : nullptr;
    api.getActorEngagement = FakeEngagement;
    api.formIdToUuid = FakeUuid;
    api.isMemorySystemReady = FakeReady;
    return api;
}

// SkyrimNet's event shape (sdk/cpp/PublicAPI.h): "data" is JSON inside a string.
static std::string Event(const char* type, const std::string& dataJson, unsigned formId = 1234)
{
    return std::string("{\"type\":\"") + type + "\",\"data\":\"" + mp::JsonEscape(dataJson) +
           "\",\"originatingActorUUID\":1,\"targetActorUUID\":2,\"originatingActorFormId\":" + std::to_string(formId) +
           ",\"targetActorFormId\":20,\"id\":42}";
}

static void TestTranslation()
{
    sn::Message m;
    CHECK(sn::SpokeFromEvent("dialogue", Event("dialogue", R"({"speaker":"Gisli","dialogue":"Say \"hi\", traveller.","listener":"Player"})"), m));
    CHECK(std::string(m.path) == "/local/skyrim/spoke");
    CHECK(m.body == R"({"speaker":"Gisli","words":"Say \"hi\", traveller.","kind":"dialogue","narration":false})");

    // The SDK header's own example uses "text".
    CHECK(sn::SpokeFromEvent("dialogue", Event("dialogue", R"({"text":"Hello.","speaker":"Lydia"})"), m));
    CHECK(m.body == R"({"speaker":"Lydia","words":"Hello.","kind":"dialogue","narration":false})");

    // Narration: no speaker -> "Narrator", narration true.
    CHECK(sn::SpokeFromEvent("direct_narration", Event("direct_narration", R"({"narration":"The wind howls."})"), m));
    CHECK(m.body == R"({"speaker":"Narrator","words":"The wind howls.","kind":"direct_narration","narration":true})");

    // Player lines and thoughts keep their kind.
    CHECK(sn::SpokeFromEvent("dialogue_player_stt", Event("dialogue_player_stt", R"({"speaker":"Dovahkiin","dialogue":"Hi"})"), m));
    CHECK(m.body.find(R"("kind":"dialogue_player_stt","narration":false)") != std::string::npos);

    // Non-ASCII survives as UTF-8.
    CHECK(sn::SpokeFromEvent("dialogue", Event("dialogue", "{\"speaker\":\"J\\u00e4rl\",\"dialogue\":\"Caf\\u00e9\"}"), m));
    CHECK(m.body.find("J\xC3\xA4rl") != std::string::npos && m.body.find("Caf\xC3\xA9") != std::string::npos);

    // Nothing said, no speaker, or broken JSON: no message.
    CHECK(!sn::SpokeFromEvent("dialogue", Event("dialogue", R"({"speaker":"Gisli","dialogue":"  "})"), m));
    CHECK(!sn::SpokeFromEvent("dialogue", Event("dialogue", R"({"dialogue":"Who said this?"})"), m));
    CHECK(!sn::SpokeFromEvent("dialogue", "not json", m));
    CHECK(!sn::SpokeFromEvent("dialogue", R"({"type":"dialogue"})", m));

    // Place: only the player's.
    std::string place;
    CHECK(sn::PlaceFromEvent(Event("location_change", R"({"actor":"Player","from_location":"Whiterun","to_location":"Whiterun, The Bannered Mare"})", 0x14), place));
    CHECK(place == "Whiterun, The Bannered Mare");
    CHECK(sn::PlaceMessage(place).body == R"({"location":"Whiterun, The Bannered Mare"})");
    CHECK(!sn::PlaceFromEvent(Event("location_change", R"({"actor":"Lydia","to_location":"Riverwood"})", 0xA2C94), place));

    CHECK(sn::SessionMessage("save-abc", true).body == R"({"saveId":"save-abc","vr":true})");
    CHECK(std::string(sn::SessionMessage("x", false).path) == "/local/skyrim/session");

    // Companions: player left out, highest score first, uuid as text.
    CHECK(sn::CompanionsFromEngagement(FakeEngagement(0, true, true, 0, 0), FakeUuid, m));
    CHECK(std::string(m.path) == "/local/skyrim/companions");
    CHECK(m.body == R"({"actors":[{"name":"Gisli","uuid":"1000000001234","score":7.00},{"name":"Lydia","uuid":"1000000655544","score":4.50}]})");
    CHECK(sn::CompanionsFromEngagement("[]", nullptr, m) && m.body == R"({"actors":[]})");
    CHECK(!sn::CompanionsFromEngagement("", nullptr, m));

    // Never subscribed to everything.
    for (const char* t : sn::kSpokenEvents) CHECK(std::string(t) != "*");
}

static void TestInbox()
{
    sn::Inbox box(50);
    for (int i = 0; i < 55; ++i) box.Push({"dialogue", std::to_string(i)});
    CHECK(box.Size() == 50);
    CHECK(box.TakeDropped() == 5);
    CHECK(box.TakeDropped() == 0);
    sn::RawEvent e;
    CHECK(box.WaitPop(e, 10) && e.json == "5");  // the oldest five went first
    box.Stop();
    CHECK(!box.WaitPop(e, 10));
}

static void TestMissingSkyrimNet()
{
    ClearAll();
    sn::Api api;
    CHECK(!sn::FindSkyrimNet(api));  // no SkyrimNet.dll in this process
    CHECK(!sn::Start(api, mp::InstallInfo{}, false, FakeLog, FakePost));
    CHECK(g_logLines.size() == 1 && g_logLines[0].find("not loaded") != std::string::npos);

    ClearAll();
    CHECK(!sn::Start(FakeApi(4), mp::InstallInfo{}, false, FakeLog, FakePost));  // too old
    CHECK(g_logLines.size() == 1 && g_logLines[0].find("v4") != std::string::npos);
    CHECK(g_callbacks.empty());
    sn::DeliverForTest("dialogue", Event("dialogue", R"({"speaker":"A","dialogue":"B"})").c_str());
    sn::ChannelReady();
    std::this_thread::sleep_for(std::chrono::milliseconds(300));
    CHECK(PostedCount() == 0);
    sn::Shutdown();
}

static void TestLink()
{
    ClearAll();
    g_callbacks.clear();
    g_unregistered.clear();
    sn::LinkOptions opt;
    opt.failureLogEveryMs = 60 * 1000;
    CHECK(sn::Start(FakeApi(14), mp::InstallInfo{}, true, FakeLog, FakePost, opt));
    CHECK(g_logLines.size() == 1 && g_logLines[0].find("Listening to SkyrimNet") != std::string::npos);

    // Registered exactly the named events, never "*".
    std::vector<std::string> types;
    for (auto& c : g_callbacks) types.push_back(c.first);
    CHECK(types.size() == std::size(sn::kSpokenEvents) + 1);
    CHECK(std::find(types.begin(), types.end(), "location_change") != types.end());
    CHECK(std::find(types.begin(), types.end(), "dialogue") != types.end());
    CHECK(std::find(types.begin(), types.end(), "*") == types.end());
    auto fire = [&](const char* type, const std::string& json) {
        for (auto& c : g_callbacks) if (c.first == type) c.second(json.c_str());
    };

    // Before "started" was taken: events wait in the capped queue, nothing is sent.
    fire("dialogue", Event("dialogue", R"({"speaker":"Gisli","dialogue":"First."})"));
    std::this_thread::sleep_for(std::chrono::milliseconds(300));
    CHECK(PostedCount() == 0);
    CHECK(sn::QueuedForTest() == 1);

    sn::ChannelReady();
    CHECK(WaitFor([] { return PostedCount() == 1; }));
    auto posted = Posted();
    CHECK(posted.size() == 1 && posted[0].first == "/local/skyrim/spoke" &&
          posted[0].second == R"({"speaker":"Gisli","words":"First.","kind":"dialogue","narration":false})");

    // A load: session (with vr), then companions.
    ClearAll();
    sn::GameLoaded();
    CHECK(WaitFor([] { return PostedCount() >= 2; }));
    posted = Posted();
    CHECK(posted.size() >= 2 && posted[0].first == "/local/skyrim/session" && posted[0].second == R"({"saveId":"save-abc","vr":true})");
    CHECK(posted.size() >= 2 && posted[1].first == "/local/skyrim/companions" && posted[1].second.find("\"name\":\"Gisli\"") != std::string::npos);

    // Place: the player's, sent once per change; an NPC's is ignored.
    ClearAll();
    fire("location_change", Event("location_change", R"({"to_location":"Riverwood"})", 0x14));
    fire("location_change", Event("location_change", R"({"to_location":"Riverwood"})", 0x14));
    fire("location_change", Event("location_change", R"({"to_location":"Helgen"})", 0x1234));
    fire("location_change", Event("location_change", R"({"to_location":"Whiterun"})", 0x14));
    CHECK(WaitFor([] { return PostedCount() >= 2; }));
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
    posted = Posted();
    CHECK(posted.size() == 2);
    CHECK(posted.size() == 2 && posted[0].second == R"({"location":"Riverwood"})" && posted[1].second == R"({"location":"Whiterun"})");

    // MultiProxy not answering: each message dropped (tried once), one log line for all of them.
    ClearAll();
    { std::lock_guard<std::mutex> lock(g_mutex); g_answer = false; }
    for (int i = 0; i < 5; ++i) fire("dialogue", Event("dialogue", R"({"speaker":"Gisli","dialogue":"Secret words"})"));
    CHECK(WaitFor([] { return PostedCount() == 5; }));
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
    CHECK(PostedCount() == 5);
    {
        std::lock_guard<std::mutex> lock(g_mutex);
        CHECK(g_logLines.size() == 1);
        for (auto& l : g_logLines) {
            CHECK(l.find("Secret words") == std::string::npos);  // never the words
            CHECK(l.find("Gisli") == std::string::npos);         // nor the names
        }
    }

    sn::Shutdown();
    CHECK(g_unregistered.size() == g_callbacks.size());
}

static void TestFullQueueInLink()
{
    ClearAll();
    g_callbacks.clear();
    CHECK(sn::Start(FakeApi(14), mp::InstallInfo{}, false, FakeLog, FakePost));
    for (int i = 0; i < 60; ++i) {
        sn::DeliverForTest("dialogue", Event("dialogue", "{\"speaker\":\"S\",\"dialogue\":\"line " + std::to_string(i) + "\"}").c_str());
    }
    CHECK(sn::QueuedForTest() == 50);
    sn::ChannelReady();
    CHECK(WaitFor([] { return PostedCount() == 50; }));
    auto posted = Posted();
    CHECK(!posted.empty() && posted.front().second.find("\"line 10\"") != std::string::npos);  // 0..9 dropped
    CHECK(!posted.empty() && posted.back().second.find("\"line 59\"") != std::string::npos);
    CHECK(WaitFor([] {
        std::lock_guard<std::mutex> lock(g_mutex);
        for (auto& l : g_logLines) if (l.find("dropped 10 of the oldest") != std::string::npos) return true;
        return false;
    }));
    sn::Shutdown();
}

// ---- real followers (stand-in SeverActions roster and game thread) --------------------------------

// Gisli: a companion SeverActions also leads (both bits: once, as a companion); Lydia: led as a casual
// follower only (following you); anyone else: nothing.
static std::uint32_t FakeBusy(std::uint32_t formId) { return formId == 1234 ? (1024u | 1u) : formId == 655544 ? 1u : 0u; }
static bool RunOnOtherThread(std::function<void()> fn)
{
    std::thread(std::move(fn)).detach();  // the "game thread" answers a moment later
    return true;
}
static bool NeverRuns(std::function<void()>) { return true; }  // queued, but the game never gets to it

static void TestFollowerTranslation()
{
    const std::string json = R"([{"formId":655544,"name":"Lydia"},{"formId":20,"name":"Player"},{"name":"NoId"},
                                 {"formId":1234,"name":"Gisli"},{"formId":77,"name":""}])";
    auto c = sn::CandidatesFromEngagement(json, 50);
    CHECK(c.size() == 2 && c[0].name == "Lydia" && c[0].formId == 655544 && c[1].name == "Gisli");
    CHECK(sn::CandidatesFromEngagement(json, 1).size() == 1);
    CHECK(sn::CandidatesFromEngagement("not json", 50).empty());

    auto m = sn::FollowersMessage({c[1]}, FakeUuid, "severactions");
    CHECK(std::string(m.path) == "/local/skyrim/followers");
    CHECK(m.body == R"({"actors":[{"name":"Gisli","uuid":"1000000001234"}],"source":"severactions"})");

    // SeverActions' busy bits: roster (1024) = companion, led by its follow package (1) = following,
    // both = companion, told to wait (2) or anything else alone = neither.
    CHECK(std::string(sn::FollowerKind(1024)) == "companion");
    CHECK(std::string(sn::FollowerKind(1024 | 1)) == "companion");
    CHECK(std::string(sn::FollowerKind(1)) == "following");
    CHECK(std::string(sn::FollowerKind(1 | 4)) == "following");
    CHECK(sn::FollowerKind(0) == nullptr && sn::FollowerKind(2) == nullptr && sn::FollowerKind(4 | 256) == nullptr);
    c[0].kind = "following";
    c[1].kind = "companion";
    CHECK(sn::FollowersMessage(c, FakeUuid, "severactions").body ==
          R"({"actors":[{"name":"Lydia","uuid":"1000000655544","kind":"following"},{"name":"Gisli","uuid":"1000000001234","kind":"companion"}],"source":"severactions"})");
    CHECK(sn::FollowersMessage({}, FakeUuid, "severactions").body == R"({"actors":[],"source":"severactions"})");
}

static void TestFollowersInLink()
{
    ClearAll();
    g_callbacks.clear();
    sn::Roster roster;
    roster.busyReasons = FakeBusy;
    roster.onGameThread = RunOnOtherThread;
    CHECK(sn::Start(FakeApi(14), mp::InstallInfo{}, false, FakeLog, FakePost, {}, roster));
    CHECK(!g_logLines.empty() && g_logLines[0].find("your companions and who is following you (from SeverActions)") != std::string::npos);
    sn::ChannelReady();
    sn::GameLoaded();
    auto hasFollowers = [] {
        for (auto& p : Posted()) if (p.first == "/local/skyrim/followers") return true;
        return false;
    };
    CHECK(WaitFor(hasFollowers));
    for (auto& p : Posted()) {
        if (p.first == "/local/skyrim/followers") {
            // Gisli is on the roster (a companion, once, though SeverActions also leads him); Lydia is led as a
            // casual follower (following you); the player never counts.
            CHECK(p.second ==
                  R"({"actors":[{"name":"Lydia","uuid":"1000000655544","kind":"following"},{"name":"Gisli","uuid":"1000000001234","kind":"companion"}],"source":"severactions"})");
        }
    }
    sn::Shutdown();

    // The game thread never answers: no followers message (nothing to drop anyone on), one quiet log line.
    ClearAll();
    g_callbacks.clear();
    roster.onGameThread = NeverRuns;
    sn::LinkOptions opt;
    opt.rosterWaitMs = 300;
    CHECK(sn::Start(FakeApi(14), mp::InstallInfo{}, false, FakeLog, FakePost, opt, roster));
    sn::ChannelReady();
    sn::GameLoaded();
    CHECK(WaitFor([] {
        std::lock_guard<std::mutex> lock(g_mutex);
        for (auto& l : g_logLines) if (l.find("The game was busy") != std::string::npos) return true;
        return false;
    }));
    CHECK(!hasFollowers());
    sn::Shutdown();

    // No SeverActions: nothing about followers at all.
    ClearAll();
    g_callbacks.clear();
    CHECK(sn::Start(FakeApi(14), mp::InstallInfo{}, false, FakeLog, FakePost));
    CHECK(!g_logLines.empty() && g_logLines[0].find("SeverActions") == std::string::npos);
    sn::ChannelReady();
    sn::GameLoaded();
    CHECK(WaitFor([] {
        for (auto& p : Posted()) if (p.first == "/local/skyrim/companions") return true;
        return false;
    }));
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
    CHECK(!hasFollowers());
    sn::Shutdown();
}

int main()
{
    TestTranslation();
    TestInbox();
    TestMissingSkyrimNet();
    TestLink();
    TestFullQueueInLink();
    TestFollowerTranslation();
    TestFollowersInLink();
    if (failures) {
        std::printf("%d check(s) failed\n", failures);
        return 1;
    }
    std::printf("all skyrimnet link checks passed\n");
    return 0;
}
