"""API-level rate limiting (gap 6).

slowapi attaches a Limiter to the app and decorates endpoints with per-route
budgets. Limits apply per remote IP. Locally this is mostly cosmetic; on a
public deploy it prevents a runaway script from draining your LLM budget.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address


# A single shared limiter. Import this from routers to decorate endpoints.
api_limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])
