"""A fake clock and a fake engine for the Zonos lifecycle tests (zonos_lifecycle.py). The fake engine is driven by `tick()`: nothing happens by itself, so a test moves the clock and ticks."""


class FakeClock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeEngine:
    """Makes lines of a settable length, loads models in a settable time, can refuse to be interrupted, can fail, and 'uses' graphics memory so admission can be tested."""

    def __init__(self, clock):
        self.clock = clock
        self.online = True
        self.device = "MSI"
        self.memory_total_mb = 16000
        self.memory_per_model = {"hybrid": 4000, "transformer": 4500}
        self.load_s = {"hybrid": 5.0, "transformer": 6.0}
        self.unload_s = 0.5
        self.line_s = lambda model, request: 2.0            # how long a line really takes (the test sets it)
        self.estimate_factor = 1.0                         # the estimate the engine gives = real time x this
        self.interruptible = True
        self.fail_load = None                              # a reason: the next load fails with it
        self.fail_next_line = False
        self.loaded = None
        self.ops = []                                      # (due, kind, payload)
        self.running = None                                # (job_id, due)
        self.started, self.cancelled, self.calls = [], [], []
        self.both_loaded_ever = False

    # ---- the interface
    def status(self):
        used = self.memory_per_model.get(self.loaded, 0) if self.loaded else 0
        return {"online": self.online, "memory_free_mb": self.memory_total_mb - used, "device": self.device}

    def model_memory_mb(self, model):
        return self.memory_per_model.get(model, 4000)

    def load_seconds(self, model):
        return self.load_s.get(model, 5.0)

    def estimate_seconds(self, model, request):
        return self.line_s(model, request) * self.estimate_factor

    def remaining_seconds(self, job_id):
        return max(0.0, self.running[1] - self.clock()) if self.running and self.running[0] == job_id else 0.0

    def can_interrupt(self, job_id):
        return self.interruptible and self.running is not None and self.running[0] == job_id

    def cancel_line(self, job_id):
        if self.running and self.running[0] == job_id and self.interruptible:
            self.running = None
            self.cancelled.append((job_id, self.clock()))
            self.ops = [o for o in self.ops if not (o[1] == "line" and o[2][0] == job_id)]
            return True
        return False

    def start_line(self, job_id, model, request, done):
        assert self.running is None, "the engine was asked to make two lines at once"
        assert self.loaded == model, f"a line for {model} was started while {self.loaded} is loaded"
        self.started.append(job_id)
        dur = self.line_s(model, request)
        self.running = (job_id, self.clock() + dur)
        self.ops.append((self.clock() + dur, "line", (job_id, done)))

    def unload(self, done):
        self.calls.append("unload")
        assert self.running is None, "unloaded while a line was running"
        self.ops.append((self.clock() + self.unload_s, "unload", done))

    def load(self, model, done):
        self.calls.append("load:" + model)
        assert self.loaded is None, "a load began while another model was still loaded"
        self.ops.append((self.clock() + self.load_s.get(model, 5.0), "load", (model, done)))

    # ---- time
    def tick(self):
        due = sorted([o for o in self.ops if o[0] <= self.clock()], key=lambda o: o[0])
        for o in due:
            if o not in self.ops:
                continue
            self.ops.remove(o)
            kind, payload = o[1], o[2]
            if kind == "line":
                job_id, done = payload
                self.running = None
                if self.fail_next_line:
                    self.fail_next_line = False
                    done(False, "the engine broke")
                else:
                    done(True, "audio:" + job_id)
            elif kind == "unload":
                self.loaded = None
                payload(True, "")
            elif kind == "load":
                model, done = payload
                if self.fail_load:
                    reason, self.fail_load = self.fail_load, None
                    done(False, reason)
                else:
                    self.loaded = model
                    done(True, "")


def run(mgr, eng, clock, seconds, step=0.1):
    """Move the clock `seconds` forward in small steps, ticking the engine and the manager each time (the way the endpoint's pump does)."""
    end = clock.t + seconds
    while clock.t < end - 1e-9:
        clock.t = min(end, clock.t + step)
        eng.tick()
        mgr.tick()
