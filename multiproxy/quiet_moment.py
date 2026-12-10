"""Is the game busy talking or fighting? Automatic voices works only in a quiet moment (automatic_voices.py).

Three inputs, all fed from outside; nothing here reads anything:
  * `talk()`: a Dialogue or Combat request from SkyrimNet, a speech-to-text request, or a voice line (multiproxy.py, voice_service.py, stt_capture.py). Quiet again after
    QUIET_SECONDS with none.
  * `combat(source, fighting)`: SkyrimNet's answer on whether there is a fight (`AutomaticVoices.look_for_combat`). A "fighting" that is not renewed lapses after `hold`
    seconds, so a lost "it is over" never stops the work for good.
  * `hold(source, on, seconds)`: the game itself says so (game_activity.py: typing, a fight, someone talking into the mic). Each source lapses on its own and letting one go never
    lets go of another. `game_reason()` answers from these alone, for the work that does not otherwise wait for conversation (Ready voices, getting clips ready): with no
    plugin it is always None. When a hold is let go (not when it lapses), quiet is counted from then, like after talk.
"""
import time
from typing import Callable, Optional

QUIET_SECONDS = 20.0          # no talk for this long: the conversation is over
COMBAT_HOLD_SECONDS = 40.0    # a fight reported and never reported again is forgotten after this long


class QuietMoment:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self._talk_at = -1e9
        self._fights: dict = {}          # source -> until when
        self._game: dict = {}            # source -> (until when, "conversation" | "combat")
        self._let_go_at = -1e9

    def talk(self) -> None:
        self._talk_at = self.clock()

    def combat(self, source: str, fighting: bool, hold: float = COMBAT_HOLD_SECONDS) -> None:
        if fighting:
            self._fights[source] = self.clock() + hold
        else:
            self._fights.pop(source, None)

    def hold(self, source: str, on: bool, seconds: float, kind: str = "conversation") -> None:
        now = self.clock()
        for gone in [s for s, (until, _) in self._game.items() if until <= now]:
            del self._game[gone]
        if on:
            self._game[source] = (now + seconds, kind)
        elif self._game.pop(source, None) is not None:
            self._let_go_at = now

    def drop_game(self) -> None:
        """The game closed: its holds are gone at once, with no quiet time after."""
        self._game.clear()
        self._let_go_at = -1e9

    def game_reason(self) -> Optional[str]:
        """"combat", "conversation" or None, from what the game itself said."""
        now = self.clock()
        live = [kind for until, kind in list(self._game.values()) if until > now]
        if live:
            return "combat" if "combat" in live else "conversation"
        return "conversation" if now - self._let_go_at < QUIET_SECONDS else None

    def reason(self) -> Optional[str]:
        """"combat", "conversation" or None (quiet)."""
        now = self.clock()
        game = self.game_reason()
        if game == "combat" or any(until > now for until in self._fights.values()):
            return "combat"
        return game or ("conversation" if now - self._talk_at < QUIET_SECONDS else None)
