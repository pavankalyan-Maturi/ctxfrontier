from .base import Backend
from .mock import MockBackend


def make_backend(name: str, **kw) -> Backend:
    if name == "mock":
        return MockBackend(**kw)
    if name == "replay":
        from .replay import ReplayBackend
        return ReplayBackend(**kw)
    if name == "anthropic":
        from .anthropic_backend import AnthropicBackend   # imported lazily: SDK optional for tests
        return AnthropicBackend(**kw)
    raise ValueError(f"unknown backend {name!r}")
