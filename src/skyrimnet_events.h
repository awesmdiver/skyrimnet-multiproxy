#pragma once
// Turns SkyrimNet's public events into the messages MultiProxy takes on the local channel
// (POST /local/skyrim/spoke, /place, /session, /companions, /followers; contract: the dev repo's
// local_channel.py). Plain C++ with no SkyrimNet or game types, so tools/skyrimnet-link-test can
// test it on its own.
//
// SkyrimNet's event shapes come from its public, MIT-licensed plugin SDK and docs
// (github.com/FatelessAI/SkyrimNet-ExamplePlugin: sdk/cpp/PublicAPI.h, docs/modding/WORKFLOW_TRIGGERS.md).

#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <mutex>
#include <string>
#include <vector>

namespace sn {

// One message for MultiProxy: the channel path and its JSON body.
struct Message {
    const char* path = "";
    std::string body;
};

// The SkyrimNet event types the mod listens to for "who is talking". Never "*": hits and spell
// casts would flood the channel. Names from SkyrimNet's documented event list.
inline constexpr const char* kSpokenEvents[] = {
    "dialogue",                   // an NPC's AI line
    "player_thoughts",            // the player's thoughts, voiced
    "direct_narration",           // the narrator
    "dialogue_player",            // the player's own lines, however they were made
    "dialogue_player_text",
    "dialogue_player_stt",
    "dialogue_player_monologue",
    "dialogue_player_telepathy",
};
inline constexpr const char* kPlaceEvent = "location_change";

// The player's form id in every Skyrim.
inline constexpr std::uint32_t kPlayerFormId = 0x14;

// A raw event as SkyrimNet handed it over, copied so SkyrimNet's thread can return at once.
struct RawEvent {
    const char* type = "";  // one of the names above (a string literal, never freed)
    std::string json;
};

// "spoke" from a dialogue / thoughts / narration event. False when the event has no words.
bool SpokeFromEvent(const char* registeredType, const std::string& eventJson, Message& out);

// The player's new place from a location_change event. False when it is not the player's, or not readable.
bool PlaceFromEvent(const std::string& eventJson, std::string& location);

Message PlaceMessage(const std::string& location);
Message SessionMessage(const std::string& saveId, bool vr);

// "companions" from PublicGetActorEngagement's JSON array. uuidOf may be null (then uuid is "").
// At most 10 actors, highest score first. False when the text is not an array.
bool CompanionsFromEngagement(const std::string& engagementJson, std::uint64_t (*uuidOf)(std::uint32_t), Message& out);

// An actor from PublicGetActorEngagement's array: the ones worth asking "is this a real follower?".
struct Candidate {
    std::uint32_t formId = 0;
    std::string name;
    const char* kind = nullptr;  // once asked: "companion" or "following" (see FollowerKind)
};

// What SeverActions' busy bits (SAAPI_GetBusyReasons) say about the actor: "companion" when it is on
// SeverActions' roster (1024); else "following" when SeverActions leads them with its follow package
// (1: a casual follower, someone a mod or SkyrimNet made tag along); else nullptr. Both = "companion".
const char* FollowerKind(std::uint32_t busyBits);

// Every named, non-player actor with a form id, in SkyrimNet's order, at most maxCount.
std::vector<Candidate> CandidatesFromEngagement(const std::string& engagementJson, std::size_t maxCount);

// "followers": the player's real followers right now (the whole list each time; empty = none), and
// where that came from ("severactions"). Each actor carries its "kind" when it has one (an older
// MultiProxy ignores it). uuidOf may be null (then uuid is "").
Message FollowersMessage(const std::vector<Candidate>& followers, std::uint64_t (*uuidOf)(std::uint32_t), const char* source);

// A capped queue between SkyrimNet's threads and the mod's worker: Push never waits for anything
// but a short lock; when full, the oldest entry goes.
class Inbox {
public:
    explicit Inbox(std::size_t capacity = 50) : capacity_(capacity) {}

    void Push(RawEvent e);
    // Waits up to timeoutMs for an entry. False on timeout or once stopped.
    bool WaitPop(RawEvent& out, int timeoutMs);
    // Wakes a waiting WaitPop without adding anything.
    void Wake();
    void Stop();
    bool Stopped();
    std::size_t Size();
    // How many were dropped because the queue was full, since the last call (then reset).
    std::size_t TakeDropped();

private:
    std::mutex mutex_;
    std::condition_variable cv_;
    std::deque<RawEvent> items_;
    std::size_t capacity_;
    std::size_t dropped_ = 0;
    bool stopped_ = false;
    bool woken_ = false;
};

}  // namespace sn
