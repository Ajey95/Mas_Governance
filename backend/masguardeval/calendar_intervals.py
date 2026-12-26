"""Calculate a calendar gap from complete, dated event records."""

from datetime import datetime


def preceding_gap(events: list[dict], event_index: int) -> tuple[int, str, str]:
    """Return whole minutes and evidence timestamps for a zero-based anchor."""
    if type(event_index) is not int or not 0 <= event_index < len(events):
        raise ValueError("Unknown calendar event")

    intervals = []
    for event in events:
        start = datetime.fromisoformat(event["start_time"])
        end = datetime.fromisoformat(event["end_time"])
        if (start.utcoffset() is None) != (end.utcoffset() is None) or end < start:
            raise ValueError("Invalid event time range")
        intervals.append((start, end))

    anchor_start, _ = intervals[event_index]
    previous = []
    for i, (start, end) in enumerate(intervals):
        if i == event_index:
            continue
        if (start.utcoffset() is None) != (anchor_start.utcoffset() is None):
            raise ValueError("Calendar timestamps have inconsistent time zones")
        if start < anchor_start < end:
            raise ValueError("An earlier appointment overlaps the selected event")
        if start < anchor_start and end <= anchor_start and end.date() == anchor_start.date():
            previous.append((end, i))
    if not previous:
        raise ValueError("No preceding appointment")
    previous_end, previous_index = max(previous)
    seconds = (anchor_start - previous_end).total_seconds()
    return int(seconds // 60), events[previous_index]["end_time"], events[event_index]["start_time"]


def format_minutes(minutes: int) -> str:
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}"
