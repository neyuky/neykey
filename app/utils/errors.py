"""Errors with a human reason + retry time. Never show score 0 as real data."""
from datetime import datetime, timedelta

class NeyKeyError(Exception):
    def __init__(self, message, retry_at=None):
        super().__init__(message)
        self.retry_at = retry_at

class NoNetwork(NeyKeyError):
    pass

class QuotaExhausted(NeyKeyError):
    pass

class TrendsRateLimited(NeyKeyError):
    pass

class NoApiKey(NeyKeyError):
    pass

class InsufficientData(NeyKeyError):
    pass

def retry_in(seconds):
    return datetime.now() + timedelta(seconds=seconds)

def explain(exc):
    """Câu báo lỗi cho UI (theo ngôn ngữ giao diện)."""
    msg = str(exc) or exc.__class__.__name__
    if isinstance(exc, NeyKeyError) and exc.retry_at:
        from ..i18n import _
        msg += _(" (thử lại sau {t})", t=f"{exc.retry_at:%H:%M %d/%m}")
    return msg
