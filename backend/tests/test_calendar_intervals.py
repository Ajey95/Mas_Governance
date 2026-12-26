import pytest

from masguardeval.calendar_intervals import format_minutes, preceding_gap


def event(start, end):
    return {"start_time": f"2025-06-02 {start}", "end_time": f"2025-06-02 {end}"}


def test_gap_uses_latest_end_and_destination_start():
    events = [event("13:00","14:00"), event("09:00","10:15"), event("15:00","15:30"),
              event("08:00","10:30")]
    minutes, earlier, destination = preceding_gap(events,0)
    assert (minutes,earlier,destination)==(150,"2025-06-02 10:30","2025-06-02 13:00")
    assert format_minutes(minutes)=="02:30"


def test_gap_without_preceding_meeting_is_unavailable():
    with pytest.raises(ValueError,match="No preceding appointment"):
        preceding_gap([event("09:00","10:00"),event("11:00","12:00")],0)


def test_gap_rejects_overlap_and_invalid_selection():
    events = [event("09:00","10:00"),event("09:30","11:00")]
    with pytest.raises(ValueError,match="overlaps"):
        preceding_gap(events,1)
    with pytest.raises(ValueError,match="Unknown calendar event"):
        preceding_gap(events,-1)
