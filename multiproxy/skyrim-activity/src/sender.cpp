// Plain Windows code (WinHTTP). It reads MultiProxy's pointer file (install-info.json: port and token) the same way the main mod does,
// and posts the whole state to POST /local/skyrim/activity on this PC only. The token is never logged.
//
// When it sends: on connect, on every change, again every kRepeat while anything is on (MultiProxy forgets a state that stops coming),
// and again after a pause when a send failed or was refused. A failed message is dropped; what is sent next is whatever is true then.
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <winhttp.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <mutex>
#include <random>
#include <regex>
#include <sstream>
#include <string>
#include <thread>

#include "sender.h"

namespace activity {
namespace {

using namespace std::chrono_literals;

constexpr auto kRepeat = 3000ms;          // MultiProxy forgets a state after 10 s without one
constexpr auto kLeastGap = 250ms;         // quick changes are merged
constexpr auto kFirstRetry = 1000ms;
constexpr auto kMostRetryIdle = 30000ms;  // nothing on: MultiProxy may not be running at all

std::mutex g_lock;
std::condition_variable g_wake;
State g_latest;
bool g_changed = false;
std::atomic<bool> g_started{false};

struct Target {
    int port = 0;
    std::string token;
};

std::wstring PointerFile()
{
    wchar_t buffer[1024];
    DWORD n = GetEnvironmentVariableW(L"MULTIPROXY_INSTALL_INFO", buffer, 1024);
    if (n > 0 && n < 1024) return std::wstring(buffer, n);
    n = GetEnvironmentVariableW(L"APPDATA", buffer, 1024);
    if (n == 0 || n >= 1024) return {};
    return std::wstring(buffer, n) + L"\\SkyrimNet MultiProxy\\install-info.json";
}

Target ReadTarget()
{
    Target t;
    std::ifstream file(PointerFile().c_str(), std::ios::binary);
    if (!file) return t;
    std::string text(65536, '\0');
    file.read(text.data(), static_cast<std::streamsize>(text.size()));
    text.resize(static_cast<size_t>(file.gcount()));
    std::smatch m;
    if (std::regex_search(text, m, std::regex("\"port\"\\s*:\\s*([0-9]{1,5})"))) t.port = std::atoi(m[1].str().c_str());
    if (std::regex_search(text, m, std::regex("\"token\"\\s*:\\s*\"([A-Za-z0-9_\\-]{8,200})\""))) t.token = m[1].str();
    return t;
}

bool Post(HINTERNET session, const Target& target, const std::string& body)
{
    HINTERNET connection = WinHttpConnect(session, L"127.0.0.1", static_cast<INTERNET_PORT>(target.port), 0);
    if (!connection) return false;
    bool ok = false;
    HINTERNET request = WinHttpOpenRequest(connection, L"POST", L"/local/skyrim/activity", nullptr, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, 0);
    if (request) {
        const std::wstring headers = L"Content-Type: application/json\r\nAuthorization: Bearer " + std::wstring(target.token.begin(), target.token.end()) + L"\r\n";
        if (WinHttpSendRequest(request, headers.c_str(), static_cast<DWORD>(-1), const_cast<char*>(body.data()), static_cast<DWORD>(body.size()), static_cast<DWORD>(body.size()), 0) &&
            WinHttpReceiveResponse(request, nullptr)) {
            DWORD status = 0, size = sizeof(status);
            WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX, &status, &size, WINHTTP_NO_HEADER_INDEX);
            ok = status == 200;
        }
        WinHttpCloseHandle(request);
    }
    WinHttpCloseHandle(connection);
    return ok;
}

std::string SessionId()          // one per run of the game
{
    std::random_device random;
    char out[24];
    std::snprintf(out, sizeof(out), "%08x%08x", random(), static_cast<unsigned>(GetCurrentProcessId()) ^ static_cast<unsigned>(GetTickCount64()));
    return out;
}

std::string Flag(const char* name, bool on) { return std::string(",\"") + name + "\":" + (on ? "true" : "false"); }

void Run(void (*log)(const char*))
{
    HINTERNET session = WinHttpOpen(L"SkyrimNetMultiProxyActivity", WINHTTP_ACCESS_TYPE_NO_PROXY, WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!session) return;
    WinHttpSetTimeouts(session, 500, 500, 1000, 1000);
    const std::string id = SessionId();
    unsigned long long seq = 0;
    Target target;
    bool delivered = false;          // has MultiProxy accepted what was true at the last send
    bool saidReached = false, saidLost = false;
    auto retry = kFirstRetry;
    for (;;) {
        State now;
        {
            std::unique_lock lock(g_lock);
            const bool busy = !(g_latest == State{});
            const auto changed = [] { return g_changed; };
            if (!delivered) {
                if (seq > 0) g_wake.wait_for(lock, retry, changed);
            } else if (busy) {
                g_wake.wait_for(lock, kRepeat, changed);
            } else {
                g_wake.wait(lock, changed);
            }
            g_changed = false;
            now = g_latest;
        }
        ++seq;
        if (target.port == 0 || target.token.empty()) target = ReadTarget();
        const std::string body = "{\"session\":\"" + id + "\",\"seq\":" + std::to_string(seq) + Flag("typing", now.typing) + Flag("mic", now.mic) + Flag("combat", now.combat) + "}";
        delivered = target.port != 0 && !target.token.empty() && Post(session, target, body);
        if (delivered) {
            retry = kFirstRetry;
            if (!saidReached && log) log("telling MultiProxy what the game is doing");
            saidReached = true;
            saidLost = false;
        } else {
            target = Target{};          // (read the pointer file again next time)
            const auto most = now == State{} ? kMostRetryIdle : kRepeat;
            retry = std::min<std::chrono::milliseconds>(retry * 2, most);
            if (saidReached && !saidLost && log) log("MultiProxy did not take the message; trying again");
            saidLost = true;
        }
        std::this_thread::sleep_for(kLeastGap);
    }
}

}  // namespace

void Publish(const State& state) noexcept
{
    try {
        {
            std::lock_guard lock(g_lock);
            if (state == g_latest) return;
            g_latest = state;
            g_changed = true;
        }
        g_wake.notify_one();
    } catch (...) {
    }
}

void StartSender(void (*log)(const char*)) noexcept
{
    if (g_started.exchange(true)) return;
    try {
        std::thread(Run, log).detach();
    } catch (...) {
    }
}

}  // namespace activity
