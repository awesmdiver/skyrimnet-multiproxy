// Sends the game's state to MultiProxy from its own thread. Plain Windows: no game headers here.
#pragma once

namespace activity {

struct State {
    bool typing = false;
    bool mic = false;
    bool combat = false;
    bool operator==(const State&) const = default;
};

// The state now. Never touches the network, never blocks beyond a short lock, never throws. Quick changes are merged: the latest wins.
void Publish(const State& state) noexcept;

// Start the sending thread (once). `log` gets a line when MultiProxy is first reached and first lost; never the token.
void StartSender(void (*log)(const char*)) noexcept;

}  // namespace activity
