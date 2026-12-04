// See skyrimnet_events.h. Pure C++ apart from the JSON helpers in multiproxy_channel.cpp.
#include "skyrimnet_events.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <utility>
#include <vector>

#include "multiproxy_channel.h"

namespace sn {

namespace {

// SkyrimNet sends an event as {"type": ..., "data": "<JSON text>", "originatingActorFormId": ...};
// "data" is JSON inside a string. Accept an object there too, in case that ever changes.
bool ReadEvent(const std::string& eventJson, mp::Json& outer, mp::Json& data)
{
    if (!mp::ParseJson(eventJson, outer) || outer.type != mp::Json::Type::Object) return false;
    const mp::Json* d = outer.Find("data");
    if (!d) return false;
    if (d->type == mp::Json::Type::Object) {
        data = *d;
        return true;
    }
    if (d->type == mp::Json::Type::String) {
        return mp::ParseJson(d->text, data) && data.type == mp::Json::Type::Object;
    }
    return false;
}

std::string TextOf(const mp::Json& obj, const char* key)
{
    const mp::Json* v = obj.Find(key);
    return v && v->type == mp::Json::Type::String ? v->text : std::string();
}

bool HasText(const std::string& s)
{
    return s.find_first_not_of(" \t\r\n") != std::string::npos;
}

bool TrueFlag(const mp::Json& obj, const char* key)
{
    const mp::Json* v = obj.Find(key);
    return v && v->type == mp::Json::Type::Bool && v->boolean;
}

std::string NumberText(double v)
{
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%.2f", v);
    return buf;
}

}  // namespace

bool SpokeFromEvent(const char* registeredType, const std::string& eventJson, Message& out)
{
    mp::Json outer, data;
    if (!ReadEvent(eventJson, outer, data)) return false;

    // SkyrimNet names the words differently per event: "dialogue" for dialogue, "narration" for
    // narration, "line" for some of its own outputs; "text" is the SDK header's example.
    std::string words;
    for (const char* key : {"dialogue", "text", "narration", "line", "content"}) {
        words = TextOf(data, key);
        if (HasText(words)) break;
    }
    if (!HasText(words)) return false;

    std::string kind = TextOf(outer, "type");
    if (kind.empty()) kind = registeredType ? registeredType : "";

    const bool narration = kind == "direct_narration" || TrueFlag(data, "narration") || TrueFlag(data, "is_narration") ||
                           TrueFlag(data, "isNarration");

    std::string speaker = TextOf(data, "speaker");
    if (!HasText(speaker) && narration) speaker = "Narrator";
    if (!HasText(speaker)) return false;  // MultiProxy needs a name; nothing to say without one

    out.path = "/local/skyrim/spoke";
    out.body = "{\"speaker\":\"" + mp::JsonEscape(speaker) + "\",\"words\":\"" + mp::JsonEscape(words) + "\",\"kind\":\"" +
               mp::JsonEscape(kind) + "\",\"narration\":" + (narration ? "true" : "false") + "}";
    return true;
}

bool PlaceFromEvent(const std::string& eventJson, std::string& location)
{
    mp::Json outer, data;
    if (!ReadEvent(eventJson, outer, data)) return false;
    const mp::Json* who = outer.Find("originatingActorFormId");
    if (!who || who->type != mp::Json::Type::Number || static_cast<std::uint32_t>(who->number) != kPlayerFormId) return false;
    const mp::Json* to = data.Find("to_location");
    if (!to || to->type != mp::Json::Type::String) return false;
    location = to->text;
    return true;
}

Message PlaceMessage(const std::string& location)
{
    return {"/local/skyrim/place", "{\"location\":\"" + mp::JsonEscape(location) + "\"}"};
}

Message SessionMessage(const std::string& saveId, bool vr)
{
    return {"/local/skyrim/session", "{\"saveId\":\"" + mp::JsonEscape(saveId) + "\",\"vr\":" + (vr ? "true" : "false") + "}"};
}

bool CompanionsFromEngagement(const std::string& engagementJson, std::uint64_t (*uuidOf)(std::uint32_t), Message& out)
{
    mp::Json root;
    if (!mp::ParseJson(engagementJson, root) || root.type != mp::Json::Type::Array) return false;

    struct Actor {
        std::string name;
        std::string uuid;
        double score = 0;
    };
    std::vector<Actor> actors;
    for (const mp::Json& item : root.items) {
        if (item.type != mp::Json::Type::Object) continue;
        Actor a;
        a.name = TextOf(item, "name");
        if (!HasText(a.name)) continue;
        if (const mp::Json* f = item.Find("formId"); f && f->type == mp::Json::Type::Number && f->number > 0) {
            const auto formId = static_cast<std::uint32_t>(f->number);
            if (formId == kPlayerFormId) continue;
            if (uuidOf) {
                const std::uint64_t id = uuidOf(formId);
                if (id != 0) a.uuid = std::to_string(id);
            }
        }
        // The score: how many events this actor shared with the player in the last game hour,
        // plus how much those memories mattered (SkyrimNet's own importance numbers).
        double score = 0;
        if (const mp::Json* v = item.Find("recentEventCountMedium"); v && v->type == mp::Json::Type::Number) score += v->number;
        if (const mp::Json* v = item.Find("recentMemoryImportanceMedium"); v && v->type == mp::Json::Type::Number) score += v->number;
        a.score = score;
        actors.push_back(std::move(a));
    }
    std::stable_sort(actors.begin(), actors.end(), [](const Actor& x, const Actor& y) { return x.score > y.score; });
    if (actors.size() > 10) actors.resize(10);

    std::string body = "{\"actors\":[";
    for (std::size_t i = 0; i < actors.size(); ++i) {
        if (i) body += ',';
        body += "{\"name\":\"" + mp::JsonEscape(actors[i].name) + "\",\"uuid\":\"" + mp::JsonEscape(actors[i].uuid) +
                "\",\"score\":" + NumberText(actors[i].score) + "}";
    }
    body += "]}";
    out.path = "/local/skyrim/companions";
    out.body = std::move(body);
    return true;
}

std::vector<Candidate> CandidatesFromEngagement(const std::string& engagementJson, std::size_t maxCount)
{
    std::vector<Candidate> out;
    mp::Json root;
    if (!mp::ParseJson(engagementJson, root) || root.type != mp::Json::Type::Array) return out;
    for (const mp::Json& item : root.items) {
        if (out.size() >= maxCount) break;
        if (item.type != mp::Json::Type::Object) continue;
        Candidate c;
        c.name = TextOf(item, "name");
        if (!HasText(c.name)) continue;
        const mp::Json* f = item.Find("formId");
        if (!f || f->type != mp::Json::Type::Number || f->number <= 0) continue;
        c.formId = static_cast<std::uint32_t>(f->number);
        if (c.formId == kPlayerFormId) continue;
        out.push_back(std::move(c));
    }
    return out;
}

const char* FollowerKind(std::uint32_t busyBits)
{
    if (busyBits & 1024u) return "companion";
    if (busyBits & 1u) return "following";
    return nullptr;
}

Message FollowersMessage(const std::vector<Candidate>& followers, std::uint64_t (*uuidOf)(std::uint32_t), const char* source)
{
    std::string body = "{\"actors\":[";
    for (std::size_t i = 0; i < followers.size(); ++i) {
        std::string uuid;
        if (uuidOf) {
            const std::uint64_t id = uuidOf(followers[i].formId);
            if (id != 0) uuid = std::to_string(id);
        }
        if (i) body += ',';
        body += "{\"name\":\"" + mp::JsonEscape(followers[i].name) + "\",\"uuid\":\"" + mp::JsonEscape(uuid) + "\"";
        if (followers[i].kind) body += ",\"kind\":\"" + mp::JsonEscape(followers[i].kind) + "\"";
        body += '}';
    }
    body += "],\"source\":\"" + mp::JsonEscape(source ? source : "") + "\"}";
    return {"/local/skyrim/followers", std::move(body)};
}

// ---- Inbox ------------------------------------------------------------------------------------

void Inbox::Push(RawEvent e)
{
    {
        std::lock_guard<std::mutex> lock(mutex_);
        if (stopped_) return;
        while (capacity_ > 0 && items_.size() >= capacity_) {
            items_.pop_front();
            ++dropped_;
        }
        items_.push_back(std::move(e));
    }
    cv_.notify_one();
}

bool Inbox::WaitPop(RawEvent& out, int timeoutMs)
{
    std::unique_lock<std::mutex> lock(mutex_);
    cv_.wait_for(lock, std::chrono::milliseconds(timeoutMs), [this] { return stopped_ || woken_ || !items_.empty(); });
    woken_ = false;
    if (stopped_ || items_.empty()) return false;
    out = std::move(items_.front());
    items_.pop_front();
    return true;
}

void Inbox::Wake()
{
    {
        std::lock_guard<std::mutex> lock(mutex_);
        woken_ = true;
    }
    cv_.notify_all();
}

void Inbox::Stop()
{
    {
        std::lock_guard<std::mutex> lock(mutex_);
        stopped_ = true;
        items_.clear();
    }
    cv_.notify_all();
}

bool Inbox::Stopped()
{
    std::lock_guard<std::mutex> lock(mutex_);
    return stopped_;
}

std::size_t Inbox::Size()
{
    std::lock_guard<std::mutex> lock(mutex_);
    return items_.size();
}

std::size_t Inbox::TakeDropped()
{
    std::lock_guard<std::mutex> lock(mutex_);
    return std::exchange(dropped_, 0);
}

}  // namespace sn
