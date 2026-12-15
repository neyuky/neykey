"""Lifecycle: new -> rising -> peak -> declining -> dormant_seasonal. Transitions use 7d-averaged slopes (via classify_trend)
and, for 'rising', evidence from ≥5 different channels with outlier videos. A 1-day spike never changes the stage."""
MIN_CHANNELS = 5

def next_stage(prev, trend_type, outlier_channels):
    """-> (stage, changed)"""
    prev = prev or "new"
    new = prev
    if trend_type == "seasonal":
        new = "dormant_seasonal"
    elif trend_type in ("climbing", "spike") and (outlier_channels or 0) >= MIN_CHANNELS:
        new = "rising"
    elif trend_type == "peak" and prev == "rising":
        new = "peak"
    elif trend_type == "declining" and prev in ("rising", "peak"):
        new = "declining"
    return new, new != prev
