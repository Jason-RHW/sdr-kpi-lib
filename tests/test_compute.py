"""
Regression test: sdr_kpi_lib must produce identical output to the original
sdr-daily-report/compute_kpis.py for the same input. This is the actual
guarantee this package exists to provide — if this test ever fails after
a change, that change broke the "PDF and dashboard never disagree"
property, not just a unit test.
"""
from sdr_kpi_lib import compute_sdr_kpis, determine_active_roster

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
TERMINATED_SDRS = {"Lhoreto Bamiano", "Stephanie Ong"}

BASE = 1751500000


def _call(user_name, tags, start_offset_min, duration_min):
    start = BASE + start_offset_min * 60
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
        "span_start": 1751500000, "span_end": 1751509300,
        "active_chunks": [True, True, True, False, False, False, True, False, False, False, True],
    },
    "Maria Gladys Palmares": {
        "total_calls": 2, "connection_rate": 1.0,
        "call_types": {"connected": 2, "voicemail": 0, "other": 0},
        "call_span_hrs": 0.52, "active_hrs": 0.5,
        "span_start": 1751500000, "span_end": 1751501860,
        "active_chunks": [True, False, True],
    },
    "Harhel Grace Manansala": {
        "total_calls": 1, "connection_rate": 1.0,
        "call_types": {"connected": 1, "voicemail": 0, "other": 0},
        "call_span_hrs": 0.03, "active_hrs": 0.25,
        "span_start": 1751500000, "span_end": 1751500120,
        "active_chunks": [True],
    },
    "Unassigned (misattributed to departed SDR: Lhoreto Bamiano)": {
        "total_calls": 1, "connection_rate": 1.0,
        "call_types": {"connected": 1, "voicemail": 0, "other": 0},
        "call_span_hrs": 0.05, "active_hrs": 0.25,
        "span_start": 1751500000, "span_end": 1751500180,
        "active_chunks": [True],
    },
    "Unassigned (Someone New Not In Map)": {
        "total_calls": 1, "connection_rate": 1.0,
        "call_types": {"connected": 1, "voicemail": 0, "other": 0},
        "call_span_hrs": 0.03, "active_hrs": 0.25,
        "span_start": 1751500000, "span_end": 1751500120,
        "active_chunks": [True],
    },
}


def test_matches_original_compute_kpis_output():
    result = compute_sdr_kpis(CALLS, AIRCALL_USER_MAP, CONNECTED_TAGS, TERMINATED_SDRS)
    assert result == EXPECTED


def test_departed_sdr_never_appears_in_active_roster():
    result = compute_sdr_kpis(CALLS, AIRCALL_USER_MAP, CONNECTED_TAGS, TERMINATED_SDRS)
    active, unassigned = determine_active_roster(result, TERMINATED_SDRS)
    assert "Lhoreto Bamiano" not in active
    assert "Basilio Asuncion" in active
    assert any("Lhoreto Bamiano" in u for u in unassigned)


def test_empty_calls_produces_empty_result():
    assert compute_sdr_kpis([], AIRCALL_USER_MAP, CONNECTED_TAGS, TERMINATED_SDRS) == {}


def test_voicemail_checked_before_connected_tags():
    # A call tagged BOTH "Spoke with Contact" (connected) and "Voicemail
    # Left" shouldn't happen in practice, but if it does, voicemail wins —
    # matches the original's documented precedence.
    from sdr_kpi_lib import call_type
    call = {"tags": [{"name": "Spoke with Contact"}, {"name": "Voicemail Left"}]}
    assert call_type(call, CONNECTED_TAGS) == "voicemail"
