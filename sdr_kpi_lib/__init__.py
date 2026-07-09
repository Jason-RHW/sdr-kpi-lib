"""
sdr_kpi_lib — the single source of truth for "what does this Aircall call
count as."

This package exists for one reason: sdr-daily-report (the daily PDF/email)
and quote-portal (the live dashboard) both need to independently fetch from
Aircall and compute the same KPIs, on different schedules, without ever
producing two different answers for the same day. The parts of the
computation that encode actual business judgment — what counts as
"connected" vs "voicemail," how a call span gets bucketed into 15-minute
active/idle chunks — live here, exactly once. Both repos import this
instead of maintaining their own copy.

What's deliberately NOT here: Aircall HTTP fetching (each repo keeps its
own — different credentials, different deployment, and there's no
business-judgment risk in "GET this URL with these params" the way there is
in "is this call connected"), and anything Sheet/sample-related (samples
don't come from Aircall at all in either repo now).

Roster/tag config (AIRCALL_USER_MAP, CONNECTED_TAGS, TERMINATED_SDRS) is
passed in as arguments, not imported from a config file — this package
doesn't assume which repo is calling it or where that repo keeps its
config. See each repo's own config for the actual values; they need to
stay in sync with each other, which this package cannot enforce by itself
— see the README for the current recommendation on that.
"""
from .compute import (
    compute_sdr_kpis,
    compute_active_hours,
    call_type,
    normalize_sdr_name,
    determine_active_roster,
)

__all__ = [
    "compute_sdr_kpis",
    "compute_active_hours",
    "call_type",
    "normalize_sdr_name",
    "determine_active_roster",
]

__version__ = "0.2.0"
