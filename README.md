# sdr-kpi-lib

Shared Aircall call-classification logic for `sdr-daily-report` (the daily PDF/email) and `quote-portal` (the live SDR Performance dashboard).

## Why this exists

Both systems independently fetch from Aircall and compute the same KPIs, on different schedules. Without this package, that means two copies of "what counts as connected" — and if one copy gets a bug fix and the other doesn't, the PDF and the dashboard silently start disagreeing about the same day's numbers. This package is the one place that logic lives; both repos import it instead of maintaining their own copy.

## What's in here / what isn't

**In here:** call classification (connected / voicemail / other), the 15-minute active/idle bucketing, SDR name normalization, active-roster determination. This is the part that encodes actual business judgment.

**Not in here, on purpose:**
- Aircall HTTP fetching — each repo keeps its own (different credentials, different deployment; no business-judgment risk in "fetch this URL," so duplicating ~60 lines of plumbing is a much smaller risk than duplicating classification logic).
- Sample/Sheet handling (`merge_samples` in `sdr-daily-report`) — samples don't come from Aircall in either system now.

## Install

```
pip install git+https://github.com/Jason-RHW/sdr-kpi-lib.git
```

(Requires this package to actually be pushed to that repo first — see the integration notes for the step-by-step.)

## Usage

```python
from sdr_kpi_lib import compute_sdr_kpis, determine_active_roster

kpis_by_sdr = compute_sdr_kpis(
    calls,                # raw Aircall call records
    aircall_user_map,     # {raw Aircall user name: canonical SDR name}
    connected_tags,       # set of tag names that count as "connected"
    terminated_sdrs,      # set of departed SDR names
)
```

## ⚠️ The one thing this package can't guarantee by itself

The *code* is now shared. The *config* — `AIRCALL_USER_MAP`, `CONNECTED_TAGS`, `TERMINATED_SDRS` — is still duplicated, once in each repo, because this package takes them as arguments rather than owning them. If Aircall adds a new tag, or a new SDR joins, or someone leaves, and only one repo's config gets updated, the two systems will disagree again — just via config drift instead of logic drift. That's a smaller, less silent risk (tag lists change rarely, and a genuinely new/unmapped name shows up as a visible "Unassigned (...)" bucket rather than a wrong number), but it's real. Worth revisiting if this becomes a recurring problem: `quote-portal`'s `sdrs` table (already the shared roster source between Quote Portal and the Sample Management Portal) could be extended with an `aircall_user_name` column and become the single source for the name-mapping piece of this config too — not done yet, just the natural next step if config drift ever actually bites.
