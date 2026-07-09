"""
Pure KPI computation from raw Aircall call records. No I/O, no network,
no database — every function here takes plain data in and returns plain
data out, so it's trivially testable and safe to import from a serverless
function, a GitHub Actions job, or anywhere else.

KPI definitions (unchanged from sdr-daily-report's original compute_kpis.py
— this is a structural refactor, not a redefinition):
  - total_calls:      all call records attributed to the SDR that day
  - connection_rate:  calls carrying any tag in connected_tags / total_calls
                       (tag-based, not answered_at)
  - call_types:       partitions total_calls into connected / voicemail / other
                       (voicemail = any tag containing "voicemail", checked
                       before connected tags since it's a distinct outcome)
  - call_span_hrs:    hours between the SDR's first call start and last call end
  - active_hrs:       call_span broken into 15-min chunks; a chunk counts as
                       active if any call overlaps it; sum of active chunks
  - active_chunks:    the raw per-chunk active/idle mask (for the clock chart)
"""
from collections import defaultdict

CHUNK_SECONDS = 15 * 60


def _call_tags(call):
    return {t.get("name") for t in (call.get("tags") or [])}


def normalize_sdr_name(call, aircall_user_map, terminated_sdrs):
    """Normalize Aircall's raw user name to the canonical SDR name.
    Anything not in aircall_user_map falls into 'Unassigned (...)' so it's
    visible instead of silently mis-bucketed. Calls attributed to a
    terminated SDR also get rerouted here — a safety net, not a fix; if
    this is firing, the Aircall user's calls need reassigning upstream."""
    user = call.get("user") or {}
    raw_name = user.get("name")
    if not raw_name:
        return "Unassigned"
    canonical = aircall_user_map.get(raw_name, f"Unassigned ({raw_name})")
    if canonical in terminated_sdrs:
        return f"Unassigned (misattributed to departed SDR: {canonical})"
    return canonical


def call_type(call, connected_tags):
    """Partitions a call into exactly one of: connected / voicemail / other."""
    tags = _call_tags(call)
    if any("voicemail" in t.lower() for t in tags):
        return "voicemail"
    if tags & connected_tags:
        return "connected"
    return "other"


def compute_active_hours(calls, span_start, span_end):
    """Break [span_start, span_end] into 15-min chunks. A chunk is active if
    any call's occupied window (started_at/answered_at -> ended_at) overlaps
    it. Returns (active_hrs, active_chunks_mask)."""
    n_chunks = int((span_end - span_start) // CHUNK_SECONDS) + 1
    active = [False] * n_chunks

    for c in calls:
        c_start = c.get("started_at") or c.get("answered_at")
        c_end = c.get("ended_at") or c_start
        if not c_start:
            continue
        first_chunk = int((c_start - span_start) // CHUNK_SECONDS)
        last_chunk = int((c_end - span_start) // CHUNK_SECONDS)
        for i in range(max(0, first_chunk), min(n_chunks, last_chunk + 1)):
            active[i] = True

    active_hrs = round(sum(active) * CHUNK_SECONDS / 3600, 2)
    return active_hrs, active


def compute_sdr_kpis(calls, aircall_user_map, connected_tags, terminated_sdrs):
    """Returns {sdr_name: {kpi_name: value, ...}, ...}.

    aircall_user_map: {raw Aircall user name: canonical SDR name}
    connected_tags: set of Aircall tag names that count as "connected"
    terminated_sdrs: set of canonical SDR names no longer active — calls
        attributed to them get rerouted to an "Unassigned" bucket instead
        of silently counting toward someone who's left.
    """
    by_sdr = defaultdict(list)
    for call in calls:
        by_sdr[normalize_sdr_name(call, aircall_user_map, terminated_sdrs)].append(call)

    results = {}
    for sdr, sdr_calls in by_sdr.items():
        total = len(sdr_calls)

        type_counts = {"connected": 0, "voicemail": 0, "other": 0}
        for c in sdr_calls:
            type_counts[call_type(c, connected_tags)] += 1

        starts = [c.get("started_at") for c in sdr_calls if c.get("started_at")]
        ends = [c.get("ended_at") for c in sdr_calls if c.get("ended_at")]

        if starts and ends:
            span_start = min(starts)
            span_end = max(ends)
            call_span_hrs = round((span_end - span_start) / 3600, 2)
            active_hrs, active_chunks = compute_active_hours(sdr_calls, span_start, span_end)
        else:
            span_start = span_end = None
            call_span_hrs = 0.0
            active_hrs = 0.0
            active_chunks = []

        results[sdr] = {
            "total_calls": total,
            "connection_rate": round(type_counts["connected"] / total, 3) if total else 0.0,
            "call_types": type_counts,
            "call_span_hrs": call_span_hrs,
            "active_hrs": active_hrs,
            "span_start": span_start,
            "span_end": span_end,
            "active_chunks": active_chunks,
        }
    return results


def determine_active_roster(kpis_by_sdr, terminated_sdrs, extra_names=frozenset()):
    """Who counts as active today: anyone with computed KPIs OR named in
    extra_names (e.g. sdr-daily-report also considers Sheet sample
    submitters active even with zero calls), EXCLUDING the "Unassigned
    (...)" catch-all buckets — those are a data-quality signal to look
    into, not a person. Deliberately not a static roster list, so someone
    who's left stops appearing once they have no activity, without anyone
    needing to remember to update a file."""
    all_names = set(kpis_by_sdr) | set(extra_names)
    active = sorted(
        n for n in all_names
        if not n.startswith("Unassigned") and n not in terminated_sdrs
    )
    unassigned = [n for n in all_names if n.startswith("Unassigned")]
    return active, unassigned
