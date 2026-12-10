// SkyrimNet MultiProxy Activity: tells MultiProxy when the player is typing, has the mic on or is fighting, so background voice work gets out of the way.
// Optional, and separate from the main mod: whatever happens here, the main mod still loads and starts MultiProxy.
// It reads three states and changes nothing in the game. No words, names or key presses are looked at or sent.
#include <RE/Skyrim.h>
#include <SKSE/SKSE.h>

#include <atomic>
#include <chrono>
#include <filesystem>
#include <format>
#include <string>
#include <thread>

#include "sender.h"

namespace {

constexpr auto kTick = std::chrono::milliseconds(250);
constexpr int kGiveUpTicks = 20;          // a script call that never answered (the game was paused) may be asked again after this many ticks

std::atomic<bool> g_mic{false};
std::atomic<int> g_waiting{0};            // ticks since SkyrimNet was asked, 0 = nothing out
std::atomic<unsigned> g_generation{0};    // goes up at a load: an answer from before it is ignored
std::atomic<bool> g_tickQueued{false};
bool g_skyrimNet = false;
bool g_saidCannotAsk = false;

// SkyrimNet has no C++ call for "is it recording": its script function is asked.
class Answer : public RE::BSScript::IStackCallbackFunctor {
public:
    explicit Answer(unsigned generation) : generation_(generation) {}
    void operator()(RE::BSScript::Variable result) override
    {
        g_waiting.store(0);
        if (generation_ == g_generation.load() && result.IsBool()) g_mic.store(result.GetBool());
    }
    void SetObject(const RE::BSTSmartPointer<RE::BSScript::Object>&) override {}

private:
    unsigned generation_;
};

void AskMic()
{
    if (g_waiting.load() > 0 && ++g_waiting < kGiveUpTicks) return;
    auto* vm = RE::BSScript::Internal::VirtualMachine::GetSingleton();
    if (!vm) return;
    g_waiting.store(1);
    RE::BSTSmartPointer<RE::BSScript::IStackCallbackFunctor> callback(new Answer(g_generation.load()));
    auto* args = RE::MakeFunctionArguments();
    const bool sent = vm->DispatchStaticCall("SkyrimNetApi", "IsRecordingInput", args, callback);
    delete args;
    if (!sent) {
        g_waiting.store(0);
        if (!g_saidCannotAsk) SKSE::log::warn("SkyrimNetApi.IsRecordingInput could not be called");
        g_saidCannotAsk = true;
    }
}

void Reset()          // a save loading, a new game or the main menu: nothing is on, and the mic is asked about afresh
{
    ++g_generation;
    g_mic.store(false);
    g_waiting.store(0);
    activity::Publish({});
}

void Tick()          // on the game's own thread
{
    g_tickQueued.store(false);
    auto* player = RE::PlayerCharacter::GetSingleton();
    auto* ui = RE::UI::GetSingleton();
    if (!player || !player->Is3DLoaded() || (ui && ui->IsMenuOpen(RE::MainMenu::MENU_NAME))) {
        Reset();
        return;
    }
    if (g_skyrimNet) AskMic();
    activity::State state;
    state.combat = player->IsInCombat();
    if (auto* controls = RE::ControlMap::GetSingleton()) state.typing = controls->GetRuntimeData().textEntryCount > 0;          // a text box has the keyboard
    state.mic = g_mic.load();
    activity::Publish(state);
}

void Watch()
{
    for (;;) {
        std::this_thread::sleep_for(kTick);
        if (g_tickQueued.exchange(true)) continue;          // the last one has not run yet: the game is busy
        SKSE::GetTaskInterface()->AddTask(Tick);
    }
}

void OnMessage(SKSE::MessagingInterface::Message* message)
{
    switch (message->type) {
        case SKSE::MessagingInterface::kDataLoaded:
            g_skyrimNet = REX::W32::GetModuleHandleW(L"SkyrimNet.dll") != nullptr;
            activity::StartSender([](const char* line) { SKSE::log::info("{}", line); });
            std::thread(Watch).detach();
            SKSE::log::info("watching (SkyrimNet {})", g_skyrimNet ? "found" : "not found");
            break;
        case SKSE::MessagingInterface::kPreLoadGame:
        case SKSE::MessagingInterface::kNewGame:
            Reset();
            break;
        default:
            break;
    }
}

// Whether this plugin can run here at all. The game library ENDS THE GAME with an error box when its Address Library file is missing or the
// game is one it does not know, so both are looked at first and this plugin then simply does nothing.
bool CanRun(const REL::Version& runtime)
{
    if (runtime.major() != 1 || runtime.minor() > 6) return false;          // 1.7 and later: not covered by this library
    const std::string name = runtime.minor() == 4   ? std::format("version-{}.csv", runtime.string())          // VR Address Library
                             : runtime.minor() == 6 ? std::format("versionlib-{}.bin", runtime.string())
                                                    : std::format("version-{}.bin", runtime.string());
    std::error_code error;
    return std::filesystem::exists(std::filesystem::path("Data/SKSE/Plugins") / name, error);
}

}  // namespace

SKSEPluginLoad(const SKSE::LoadInterface* skse)
{
    if (!CanRun(skse->RuntimeVersion())) return true;          // (true: no "a plugin failed to load" box; nothing was started)
    SKSE::Init(skse);
    SKSE::GetMessagingInterface()->RegisterListener(OnMessage);
    return true;
}
