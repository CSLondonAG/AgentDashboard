from datetime import date

import pandas as pd

from messaging_kpis import calculate_agent_messaging_snapshot


def test_response_metrics_and_review_use_agent_acceptance_clock():
    work = pd.DataFrame([
        {"User: Full Name": "Agent A", "Accept Date": "2026-11-30 09:00",
         "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S1"},
        {"User: Full Name": "Agent A", "Accept Date": "2026-11-30 10:00",
         "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S2"},
        {"User: Full Name": "Agent B", "Accept Date": "2026-11-30 10:10",
         "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S2"},
    ])
    metrics = pd.DataFrame([
        {"Messaging Session Name": name, "Messaging Session Metric Type": kind,
         "Messaging Session Metric Value": value}
        for name, kind, value in [
            ("S1", "Service Rep First Response Time", 180),
            ("S1", "Service Rep Accept To First Response Time", 20),
            ("S2", "Service Rep First Response Time", 190),
            ("S2", "Service Rep Accept To First Response Time", 80),
        ]
    ])
    snap = calculate_agent_messaging_snapshot(work, metrics, "Agent A", date(2026, 11, 30), date(2026, 11, 30))
    assert snap.measurable_responses == 1
    assert snap.first_response_within_60_pct == 100
    assert snap.median_first_response_seconds == 20
    assert snap.daily.iloc[0]["Median First Response (s)"] == 20
    assert snap.unassessed_assignments == 1
    assert snap.review_sessions["Messaging Session"].tolist() == ["S2"]
    assert pd.isna(snap.review_sessions.iloc[0]["First Response (s)"])

    transferred = calculate_agent_messaging_snapshot(work, metrics, "Agent B", date(2026, 11, 30), date(2026, 11, 30))
    assert transferred.measurable_responses == 0
    assert transferred.median_first_response_seconds is None


def test_old_metric_alone_does_not_supply_a_first_response():
    work = pd.DataFrame([{"User: Full Name": "Agent A", "Accept Date": "2026-11-30 09:00",
                          "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S1"}])
    metrics = pd.DataFrame([{"Messaging Session Name": "S1", "Messaging Session Metric Type": "Service Rep First Response Time",
                             "Messaging Session Metric Value": 25}])
    snap = calculate_agent_messaging_snapshot(work, metrics, "Agent A", date(2026, 11, 30), date(2026, 11, 30))
    assert snap.measurable_responses == 0
    assert snap.first_response_within_60_pct is None


def test_long_routing_wait_alone_does_not_flag_agent_for_review():
    work = pd.DataFrame([{"User: Full Name": "Agent A", "Accept Date": "2026-11-30 09:00",
                          "Handle Time": 100, "Speed To Answer": 180, "Messaging Session Name": "S1"}])
    metrics = pd.DataFrame([{"Messaging Session Name": "S1",
                             "Messaging Session Metric Type": "Service Rep Accept To First Response Time",
                             "Messaging Session Metric Value": 20}])
    snap = calculate_agent_messaging_snapshot(work, metrics, "Agent A", date(2026, 11, 30), date(2026, 11, 30))
    assert snap.median_speed_to_answer_seconds == 180
    assert snap.review_sessions.empty


def test_verified_response_is_attributed_only_to_matching_first_agent_work():
    work = pd.DataFrame([{"Agent Work ID": "0Bz123", "User: Full Name": "Agent A", "Accept Date": "2026-11-30 09:00",
                          "Handle Time": 100, "Speed To Answer": 10, "Messaging Session Name": "S1"}])
    metrics = pd.DataFrame([{"Messaging Session Name": "S1", "Messaging Session Metric Type": "Service Rep Accept To First Response Time",
                             "Messaging Session Metric Value": 0}])
    verified = pd.DataFrame([{"Messaging Session Name": "S1", "Agent Work ID": "0Bz123", "First Response Seconds": 44.068}])
    snap = calculate_agent_messaging_snapshot(work, metrics, "Agent A", date(2026, 11, 30), date(2026, 11, 30), verified)
    assert snap.median_first_response_seconds == 44.068
    verified.loc[0, "Agent Work ID"] = "0BzOTHER"
    snap = calculate_agent_messaging_snapshot(work, metrics, "Agent A", date(2026, 11, 30), date(2026, 11, 30), verified)
    assert snap.measurable_responses == 0


def test_transfer_highlights_no_reply_and_measures_later_agent_from_own_acceptance():
    work = pd.DataFrame([
        {"Agent Work ID": "0BzFIRST", "User: Full Name": "John", "Accept Date": "2026-11-30 09:00",
         "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S1"},
        {"Agent Work ID": "0BzSECOND", "User: Full Name": "Agent B", "Accept Date": "2026-11-30 09:03",
         "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S1"},
    ])
    metrics = pd.DataFrame([{"Messaging Session Name": "S1", "Messaging Session Metric Type": "Service Rep Accept To First Response Time", "Messaging Session Metric Value": 0}])
    assignments = pd.DataFrame([
        {"Messaging Session Name": "S1", "Agent Work ID": "0BzFIRST", "Response Status": "no_recorded_reply", "First Response Seconds": None},
        {"Messaging Session Name": "S1", "Agent Work ID": "0BzSECOND", "Response Status": "responded", "First Response Seconds": 30},
    ])
    john = calculate_agent_messaging_snapshot(work, metrics, "John", date(2026, 11, 30), date(2026, 11, 30), None, assignments)
    later = calculate_agent_messaging_snapshot(work, metrics, "Agent B", date(2026, 11, 30), date(2026, 11, 30), None, assignments)
    assert "No agent reply recorded" in john.review_sessions.iloc[0]["Review Reason"]
    assert john.measurable_responses == 0
    assert later.first_response_within_60_pct == 100
    assert later.median_first_response_seconds == 30


def test_same_agent_repeated_session_counts_each_assignment_response():
    work = pd.DataFrame([
        {"Agent Work ID": "FIRST", "User: Full Name": "Nomsa", "Accept Date": "2026-11-30 09:00", "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S1"},
        {"Agent Work ID": "SECOND", "User: Full Name": "Nomsa", "Accept Date": "2026-11-30 10:00", "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S1"},
    ])
    assignments = pd.DataFrame([
        {"Messaging Session Name": "S1", "Agent Work ID": "FIRST", "Response Status": "responded", "First Response Seconds": 30},
        {"Messaging Session Name": "S1", "Agent Work ID": "SECOND", "Response Status": "responded", "First Response Seconds": 75},
    ])
    snap = calculate_agent_messaging_snapshot(work, pd.DataFrame(), "Nomsa", date(2026, 11, 30), date(2026, 11, 30), None, assignments)
    assert snap.sessions_handled == 1
    assert snap.accepted_assignments == 2
    assert snap.measurable_responses == 2
    assert snap.first_response_within_60_pct == 50
    assert snap.median_first_response_seconds == 52.5
    assert snap.daily.iloc[0]["Measurable Responses"] == 2
    assert "First response >60s" in snap.review_sessions.iloc[0]["Review Reason"]


def test_reopened_session_response_is_counted_on_its_acceptance_day():
    work = pd.DataFrame([
        {"Agent Work ID": "FIRST", "User: Full Name": "Nomsa", "Accept Date": "2026-11-29 09:00", "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S1"},
        {"Agent Work ID": "SECOND", "User: Full Name": "Nomsa", "Accept Date": "2026-11-30 10:00", "Handle Time": 100, "Speed To Answer": 5, "Messaging Session Name": "S1"},
    ])
    assignments = pd.DataFrame([
        {"Messaging Session Name": "S1", "Agent Work ID": "FIRST", "Response Status": "responded", "First Response Seconds": 30},
        {"Messaging Session Name": "S1", "Agent Work ID": "SECOND", "Response Status": "responded", "First Response Seconds": 75},
    ])
    snap = calculate_agent_messaging_snapshot(work, pd.DataFrame(), "Nomsa", date(2026, 11, 30), date(2026, 11, 30), None, assignments)
    assert snap.sessions_handled == 1 and snap.measurable_responses == 1
    assert snap.median_first_response_seconds == 75
    assert snap.daily.iloc[0]["Date"] == date(2026, 11, 30)


def test_snapshot_and_intervals_keep_iso_and_uk_calendar_dates():
    from messaging_kpis import calculate_agent_messaging_intervals

    work = pd.DataFrame({
        "Agent Work ID": ["A", "B", "C"],
        "Messaging Session Name": ["S1", "S2", "S3"],
        "User: Full Name": ["Agent"] * 3,
        "Accept Date": ["2026-12-07 10:00", "07/12/2026 11:00", "2026-07-12 10:00"],
        "Close Date": ["2026-12-07 10:05", "07/12/2026 11:05", "2026-07-12 10:05"],
        "Handle Time": [300] * 3,
        "Speed To Answer": [5] * 3,
    })
    metrics = pd.DataFrame({
        "Messaging Session Name": ["S1", "S2", "S3"],
        "Messaging Session Metric Type": ["Service Rep Accept To First Response Time"] * 3,
        "Messaging Session Metric Value": [30, 90, 15],
    })
    day = date(2026, 12, 7)
    snap = calculate_agent_messaging_snapshot(work, metrics, "Agent", day, day)
    assert (snap.accepted_assignments, snap.measurable_responses, snap.first_response_within_60_pct) == (2, 2, 50)
    assert snap.median_first_response_seconds == 60
    assert calculate_agent_messaging_intervals(
        work, "Agent", pd.Timestamp("2026-12-07"), pd.Timestamp("2026-12-08")
    ) == ((pd.Timestamp("2026-12-07 10:00"), pd.Timestamp("2026-12-07 10:05")),
          (pd.Timestamp("2026-12-07 11:00"), pd.Timestamp("2026-12-07 11:05")))
