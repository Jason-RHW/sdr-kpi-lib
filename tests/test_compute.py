"""
Regression test: sdr_kpi_lib must produce identical output to the original
sdr-daily-report/compute_kpis.py for the same input, AND correctly handle
departure dates (added after the original extraction — see
test_call_before_departure_date_attributes_to_real_name and its
neighbors). If any of these ever fail after a change, that change broke
either the "PDF and dashboard never disagree" property or the "historical
backfill shows real activity from before someone left" property.
"""
from datetime import date
from sdr_kpi_lib import compute_sdr_kpis, determine_active_roster, normalize_sdr_name

AIRCALL_USER_MAP = {
    "Lhoreto Bamiano": "Lhoreto Bamiano",
    "Maria Gladys Palmares": "Maria Gladys Palmares",
    "Basilio Asuncion": "Basilio Asuncion",
    "Stephanie Ong": "Stephanie Ong",
    "Harhel Grace Manansala": "Harhel Grace Manansala",
    "Grace Manansala": "Harhel Grace Manansala",
    "Harhel Manansala": "Harhel Grace Manansala",
}
CONNECTED_TAGS = {
    "Send Sample", "Reception/Gatekeeper", "Spoke with Contact",
    "Customer hang up", "Callback/Follow up", "DNC", "Not Interested",
    "Interested New Lead",
}
# Departure dates, not a blanket ban — a call before this date attributes
# normally; on/after, it reroutes to Unassigned.
TERMINATED_SDRS = {
    "Lhoreto Bamiano": date(2026, 6, 22),
    "Stephanie Ong": date(2026, 6, 22),
}

BASE = 1783440000  # July 7, 2026, 09:00 PST — after both departures


def _call(user_name, tags, start_offset_min, duration_min, base=BASE):
    start = base + start_offset_min * 60
    end = start + duration_min * 60
    return {
        "user": {"name": user_name} if user_name else None,
        "tags": [{"name": t} for t in tags],
        "started_at": start, "answered_at": start, "ended_at": end,
    }


CALLS = [
    _call("Basilio Asuncion", ["Spoke with Contact"], 0, 4),
    _call("Basilio Asuncion", ["Voicemail Left"], 20, 1),
    _call("Basilio Asuncion", ["Not Interested"], 40, 2),
    _call("Basilio Asuncion", [], 90, 1),
    _call("Basilio Asuncion", ["Send Sample"], 150, 5),
    _call("Maria Gladys Palmares", ["Interested New Lead"], 0, 3),
    _call("Maria Gladys Palmares", ["DNC"], 30, 1),
    _call("Grace Manansala", ["Callback/Follow up"], 0, 2),
    _call("Lhoreto Bamiano", ["Spoke with Contact"], 0, 3),
    _call("Someone New Not In Map", ["Spoke with Contact"], 0, 2),
]

EXPECTED = {
    "Basilio Asuncion": {
        "total_calls": 5, "connection_rate": 0.6,
        "call_types": {"connected": 3, "voicemail": 1, "other": 1},
        "call_span_hrs": 2.58, "active_hrs": 1.25,
        "span_start": 1783440000, "span_end": 1783449300,
        "active_chunks": [True, True, True, False, False, False, True, False, False, False, True],
    },
    "Maria Gladys Palmares": {
        "total_calls": 2, "connection_rate": 1.0,
        "call_types": {"connected": 2, "voicemail": 0, "other": 0},
        "call_span_hrs": 0.52, "active_hrs": 0.5,
        "span_start": 1783440000, "span_end": 1783441860,
        "active_chunks": [True, False, True],
    },
    "Harhel Grace Manansala": {
        "total_calls": 1, "connection_rate": 1.0,
        "call_types": {"connected": 1, "voicemail": 0, "other": 0},
        "call_span_hrs": 0.03, "active_hrs": 0.25,
        "span_start": 1783440000, "span_end": 1783440120,
        "active_chunks": [True],
    },
    "Unassigned (misattributed to departed SDR: Lhoreto Bamiano)": {
        "total_calls": 1, "connection_rate": 1.0,
        "call_types": {"connected": 1, "voicemail": 0, "other": 0},
        "call_span_hrs": 0.05, "active_hrs": 0.25,
        "span_start": 1783440000, "span_end": 1783440180,
        "active_chunks": [True],
    },
    "Unassigned (Someone New Not In Map)": {
        "total_calls": 1, "connection_rate": 1.0,
        "call_types": {"connected": 1, "voicemail": 0, "other": 0},
        "call_span_hrs": 0.03, "active_hrs": 0.25,
        "span_start": 1783440000, "span_end": 1783440120,
        "active_chunks": [True],
    },
}


def test_matches_original_compute_kpis_output():
    result = compute_sdr_kpis(CALLS, AIRCALL_USER_MAP, CONNECTED_TAGS, TERMINATED_SDRS)
    assert result == EXPECTED


def test_departed_sdr_excluded_after_departure_date():
    # BASE is July 7, 2026 — after both Lhoreto's and Stephanie's June 22
    # departure date. Their calls must reroute to Unassigned.
    active, unassigned = determine_active_roster(
        compute_sdr_kpis(CALLS, AIRCALL_USER_MAP, CONNECTED_TAGS, TERMINATED_SDRS),
        TERMINATED_SDRS,
    )
    assert "Lhoreto Bamiano" not in active
    assert any("Lhoreto Bamiano" in u for u in unassigned)


def test_call_before_departure_date_attributes_to_real_name():
    # The actual fix: a call from March 19, 2026 — genuinely before the
    # June 22 departure date — must resolve to Lhoreto's real name, not
    # Unassigned. This is what makes historical backfill show real
    # activity from before someone left, instead of hiding it.
    pre_departure_base = 1773936000  # March 19, 2026, 09:00 PST
    calls = [_call("Lhoreto Bamiano", ["Spoke with Contact"], 0, 3, base=pre_departure_base)]
    result = compute_sdr_kpis(calls, AIRCALL_USER_MAP, CONNECTED_TAGS, TERMINATED_SDRS)
    assert "Lhoreto Bamiano" in result
    assert not any(k.startswith("Unassigned") for k in result)


def test_call_on_departure_date_is_excluded():
    # The boundary is inclusive: a call ON the departure date itself
    # counts as already departed, not still active.
    on_departure = 1782111601  # June 22, 2026, 00:00:01 PST
    call = _call("Lhoreto Bamiano", ["Spoke with Contact"], 0, 3, base=on_departure)
    name = normalize_sdr_name(call, AIRCALL_USER_MAP, TERMINATED_SDRS)
    assert name.startswith("Unassigned")


def test_call_day_before_departure_date_attributes_normally():
    day_before = 1782111540  # June 21, 2026, 23:59:00 PST
    call = _call("Lhoreto Bamiano", ["Spoke with Contact"], 0, 3, base=day_before)
    name = normalize_sdr_name(call, AIRCALL_USER_MAP, TERMINATED_SDRS)
    assert name == "Lhoreto Bamiano"


def test_active_sdr_never_affected_by_terminated_sdrs():
    # Basilio isn't in TERMINATED_SDRS at all — must never be touched by
    # any of this logic, at any date.
    result = compute_sdr_kpis(CALLS, AIRCALL_USER_MAP, CONNECTED_TAGS, TERMINATED_SDRS)
    assert "Basilio Asuncion" in result
    assert result["Basilio Asuncion"]["total_calls"] == 5


def test_empty_calls_produces_empty_result():
    assert compute_sdr_kpis([], AIRCALL_USER_MAP, CONNECTED_TAGS, TERMINATED_SDRS) == {}


def test_voicemail_checked_before_connected_tags():
    from sdr_kpi_lib import call_type
    call = {"tags": [{"name": "Spoke with Contact"}, {"name": "Voicemail Left"}]}
    assert call_type(call, CONNECTED_TAGS) == "voicemail"
