from datetime import date
import pandas as pd
from messaging_coverage import assignment_coverage

START, END = date(2026, 12, 7), date(2026, 12, 13)

def work():
    return pd.DataFrame([
        {"User: Full Name":"Agent A","Accept Date":"07/12/2026 09:00","Agent Work ID":"FIRST","Messaging Session Name":"S1"},
        {"User: Full Name":"Agent A","Accept Date":"13/12/2026 09:00","Agent Work ID":"SECOND","Messaging Session Name":"S1"},
        {"User: Full Name":"Agent B","Accept Date":"13/12/2026 09:00","Agent Work ID":"THIRD","Messaging Session Name":"S1"},
    ])

def details():
    return pd.DataFrame([
        {"Agent Work ID":"FIRST","Messaging Session Name":"S1","Response Status":"responded","First Response Seconds":25,"Accepted At UTC":"2026-12-07T07:00:00Z"},
        {"Agent Work ID":"SECOND","Messaging Session Name":"S1","Response Status":"no_recorded_reply","First Response Seconds":None,"Accepted At UTC":"2026-12-13T07:00:00Z"},
    ])

def test_full_coverage_counts_no_reply_as_verified():
    c = assignment_coverage(work(), details(), "Agent A", START, END)
    assert (c.accepted, c.verified, c.complete) == (2, 2, True)

def test_partial_coverage_does_not_treat_unmatched_as_no_reply():
    c = assignment_coverage(work(), details().iloc[:1], "Agent A", START, END)
    assert (c.accepted, c.verified, c.complete) == (2, 1, False)

def test_stale_or_missing_export():
    d = details().assign(**{"Agent Work ID": ["OLD1","OLD2"], "Accepted At UTC":"2026-11-30T07:00:00Z"})
    c = assignment_coverage(work(), d, "Agent A", START, END)
    assert (c.accepted, c.verified, c.complete) == (2, 0, False)
    assert "30 Nov 2026" in c.export_latest_utc
    assert assignment_coverage(work(), pd.DataFrame(), "Agent A", START, END).verified == 0

def test_ambiguous_and_invalid_records_are_unverified():
    d = details()
    d.loc[1, "Response Status"] = "responded"
    d = pd.concat([d, d.iloc[:1]], ignore_index=True)
    assert assignment_coverage(work(), d, "Agent A", START, END).verified == 0

def test_other_agent_and_no_work():
    assert assignment_coverage(work(), details(), "Agent B", START, END).verified == 0
    c = assignment_coverage(work(), details(), "Agent C", START, END)
    assert (c.accepted, c.verified, c.complete) == (0, 0, False)
