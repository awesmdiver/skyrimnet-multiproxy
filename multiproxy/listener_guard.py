"""A listening port survives a connection that was dropped before it could be accepted (Windows).

Windows' own asyncio loop (the proactor, Python 3.14.10 `proactor_events._start_serving`) treats ANY error from accepting a connection as the end of the listener: it logs
"Accept failed on a socket" and closes the listening socket for good. A caller that gives up while a busy server has not yet picked it up is enough (WinError 64), and from then on
the program runs but nothing can reach it (seen 2026-12-09 on port 8000).

`install()` makes the accept itself try again while the listening socket is open, so the loop never sees the error. It covers every listener in the process (the web server, the
interceptor, the doors for other devices, the Courier's) because they all accept through the same call. Elsewhere than Windows it does nothing.
"""
import asyncio
import logging
import sys

_log = logging.getLogger("asyncio")
LOG_EVERY = 60          # a port that keeps failing says so on the first failure and then every this many


def install(log: logging.Logger = None) -> None:
    global _log
    if log is not None:
        _log = log
    if sys.platform != "win32":
        return
    from asyncio import windows_events
    proactor, loop_class = windows_events.IocpProactor, asyncio.base_events.BaseEventLoop
    if getattr(proactor.accept, "_keeps_listening", False):
        return
    accept_once, report = proactor.accept, loop_class.call_exception_handler

    class _Accept(asyncio.Future):
        inner = None

        def cancel(self, msg=None):          # stopping the server: the accept waiting underneath is given up too, now
            if self.inner is not None:
                self.inner.cancel()
            return super().cancel(msg=msg)

    def accept(self, listener):
        loop = self._loop
        outer = _Accept(loop=loop)
        failed = 0

        def attempt():
            if outer.done():
                return
            try:
                outer.inner = accept_once(self, listener)
            except OSError as exc:
                again(exc)
                return
            outer.inner.add_done_callback(done)

        def again(exc):
            nonlocal failed
            if listener.fileno() == -1 or loop.is_closed():          # closed on purpose: nothing to keep open
                outer.set_exception(exc)
                return
            if failed % LOG_EVERY == 0:
                try:
                    port = listener.getsockname()[1]
                except OSError:
                    port = "?"
                _log.warning(f"A connection to port {port} was dropped before it could be answered; still listening ({exc}).")
            failed += 1
            loop.call_later(0 if failed == 1 else min(0.05 * failed, 1.0), attempt)

        def done(inner):
            if outer.done():
                if not inner.cancelled() and inner.exception() is None:
                    inner.result()[0].close()
                return
            if inner.cancelled():
                outer.cancel()
            elif inner.exception() is None:
                outer.set_result(inner.result())
            elif isinstance(inner.exception(), OSError):
                again(inner.exception())
            else:
                outer.set_exception(inner.exception())

        attempt()
        return outer

    def call_exception_handler(self, context):
        # The accept's own helper task also ends with the error and Python would print it as "never retrieved": the line above already said what happened.
        task = context.get("future")
        if isinstance(context.get("exception"), OSError) and isinstance(task, asyncio.Task):
            if getattr(task.get_coro(), "__qualname__", "").startswith("IocpProactor.accept"):
                return
        report(self, context)

    accept._keeps_listening = True
    proactor.accept = accept
    loop_class.call_exception_handler = call_exception_handler
