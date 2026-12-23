"""Shared quote-provider limits and diagnostics without network dependencies."""
import re
from datetime import timedelta

QUOTE_WAVE_SIZE = 3
QUOTE_WAVE_PAUSE_SECONDS = 1.0
QUOTE_RATE_COOLDOWN = timedelta(minutes=15)

def failure_category(reason):
    reason=reason.lower()
    if 'ratelimit' in reason or 'too many requests' in reason or re.search(r'\b429\b', reason):
        return 'rate_limit'
    if 'incomplete completed-session history' in reason:
        return 'history_gap'
    if 'latest completed session missing' in reason:
        return 'stale_session'
    if 'insufficient price history' in reason or reason.startswith('yfpricesmissingerror:'):
        return 'history_unavailable'
    if any(x in reason for x in ('timeout','connection','dns','resolve host','name resolution','proxy','ssl','curl','http','403','401')):
        return 'provider_error'
    return 'unknown_error'
