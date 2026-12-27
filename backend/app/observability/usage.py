"""Request-local accounting for assistant replies. Never collect model prompts or raw replies."""
from contextlib import contextmanager
from contextvars import ContextVar
from math import isfinite
from time import perf_counter


_calls = ContextVar("assistant_calls", default=None)


@contextmanager
def capture_calls():
    calls = []
    token = _calls.set(calls)
    try:
        yield calls
    finally:
        _calls.reset(token)


@contextmanager
def model_call(provider, model, purpose):
    """Only copy allowlisted numeric usage fields, including on parsing failures."""
    calls = _calls.get()
    usage = {}
    start = perf_counter()
    success = False
    try:
        yield usage
        success = True
    finally:
        if calls is not None:
            call = dict(provider=provider, model=model, purpose=purpose, success=success,
                        duration_ms=round((perf_counter() - start) * 1000))
            for name, key in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"),
                              ("total_tokens", "total_tokens"), ("cost_usd", "cost")):
                value = usage.get(key, usage.get(name))
                if type(value) in (int, float) and isfinite(value) and value >= 0:
                    call[name] = value
            calls.append(call)
