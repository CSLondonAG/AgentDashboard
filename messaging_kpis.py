"""Agent-attributed Enhanced Messaging KPI calculations."""

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import pandas as pd
from pandas.errors import EmptyDataError, ParserError
from assignment_response_common import classify_assignment_responses, parse_messaging_datetimes


@dataclass(frozen=True)
class AgentMessagingSnapshot:
    sessions_handled: int = 0
    accepted_assignments: int = 0
    aht_seconds: Optional[float] = None
    total_handle_seconds: float = 0.0
    transfer_involvement: int = 0
    median_speed_to_answer_seconds: Optional[float] = None
    first_response_within_60_pct: Optional[float] = None
    median_first_response_seconds: Optional[float] = None
    measurable_responses: int = 0
    no_recorded_replies: int = 0
    unassessed_assignments: int = 0
    verified_assignments: int = 0
    native_assignments: int = 0
    daily: pd.DataFrame = field(default_factory=pd.DataFrame)
    review_sessions: pd.DataFrame = field(default_factory=pd.DataFrame)


@dataclass(frozen=True)
class MessagingCard:
    label: str
    value: str
    detail: str


@dataclass(frozen=True)
class MessagingSummaryTile:
    primary_label: str
    primary_value: str
    secondary_label: str
    secondary_value: str


def _format_mmss(seconds: Optional[float]) -> str:
    if seconds is None or pd.isna(seconds):
        return "–"
    total = max(0, int(round(float(seconds))))
    minutes, secs = divmod(total, 60)
    return f"{minutes:02d}:{secs:02d}"


def _format_hhmmss(seconds: float) -> str:
    total = max(0, int(round(float(seconds))))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def _finite_numeric(values: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(values, errors="coerce")
    return numeric.where(
        numeric.map(lambda value: pd.isna(value) or math.isfinite(float(value)))
    )


def load_messaging_exports(
    agent_work_path: object,
    metrics_path: object,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load optional Messaging exports independently and tolerate bad files."""

    def load_optional(path: object) -> pd.DataFrame:
        try:
            return pd.read_csv(path)
        except (FileNotFoundError, EmptyDataError, ParserError, UnicodeDecodeError):
            return pd.DataFrame()

    return load_optional(agent_work_path), load_optional(metrics_path)


def calculate_agent_messaging_intervals(
    agent_work: pd.DataFrame,
    agent: str,
    window_start: pd.Timestamp,
    window_end: pd.Timestamp,
) -> tuple[tuple[pd.Timestamp, pd.Timestamp], ...]:
    """Return the selected agent's accepted Messaging work inside a window."""
    required = {"User: Full Name", "Accept Date", "Close Date"}
    if agent_work is None or agent_work.empty or not required.issubset(agent_work.columns):
        return ()

    start = pd.Timestamp(window_start)
    end = pd.Timestamp(window_end)
    if end <= start:
        return ()

    work = agent_work.copy()
    agent_key = str(agent).strip().casefold()
    work["_Agent Key"] = (
        work["User: Full Name"].astype("string").str.strip().str.casefold()
    )
    work["Accept Date"] = parse_messaging_datetimes(work["Accept Date"])
    work["Close Date"] = parse_messaging_datetimes(work["Close Date"])
    selected = work[
        work["_Agent Key"].eq(agent_key)
        & work["Accept Date"].notna()
        & work["Close Date"].notna()
        & (work["Close Date"] > work["Accept Date"])
        & (work["Accept Date"] < end)
        & (work["Close Date"] > start)
    ]

    intervals = [
        (max(accepted, start), min(closed, end))
        for accepted, closed in zip(selected["Accept Date"], selected["Close Date"])
    ]
    return tuple(sorted(intervals, key=lambda interval: interval[0]))


def build_agent_messaging_summary_tile(
    snapshot: AgentMessagingSnapshot,
) -> MessagingSummaryTile:
    """Build the Messaging tile shown in the AHT and volume summary."""
    return MessagingSummaryTile(
        primary_label="Messaging AHT (mm:ss)",
        primary_value=_format_mmss(snapshot.aht_seconds),
        secondary_label="Sessions Handled",
        secondary_value=f"{snapshot.sessions_handled:,}",
    )


def build_agent_messaging_cards(
    snapshot: AgentMessagingSnapshot,
) -> tuple[MessagingCard, ...]:
    """Build the user-visible card values for an agent snapshot."""
    response_pct = (
        "–"
        if snapshot.first_response_within_60_pct is None
        else f"{snapshot.first_response_within_60_pct:.1f}%"
    )
    return (
        MessagingCard("Sessions Handled", f"{snapshot.sessions_handled:,}", "Different customer messaging conversations this agent accepted. A conversation counts once even if it was assigned several times."),
        MessagingCard("Messaging AHT", _format_mmss(snapshot.aht_seconds), "Average time this agent spent handling a messaging conversation. Useful for understanding how much work each conversation needs."),
        MessagingCard("Total Handling Time", _format_hhmmss(snapshot.total_handle_seconds), "Total recorded time this agent spent handling messaging conversations in the selected dates."),
        MessagingCard("Transfer Involvement", f"{snapshot.transfer_involvement:,}", "Conversations this agent worked on that also involved another human agent. Useful for understanding handovers."),
        MessagingCard("Median Speed to Answer", _format_mmss(snapshot.median_speed_to_answer_seconds), "Typical time for a messaging assignment to reach acceptance. This describes routing, not how well the agent performed."),
        MessagingCard("Assignment Response <=60s", response_pct, "Of this agent's assignments with reliable timings, how many received a reply within 60 seconds of acceptance? Transferred conversations count as new assignments."),
        MessagingCard("Median Assignment Response", _format_mmss(snapshot.median_first_response_seconds), "Typical time this agent took to reply after accepting an assignment. The middle time is shown so unusual delays do not distort it."),
        MessagingCard("Timed Assignments", f"{snapshot.measurable_responses:,} / {snapshot.accepted_assignments:,}", "How many accepted assignments have reliable reply times. Only those timed assignments are used for the response percentage; unverified ones are left out."),
    )


def format_messaging_review_sessions(review_sessions: pd.DataFrame) -> pd.DataFrame:
    """Return review rows with user-facing dates and durations."""
    source_columns = [
        "Accepted At",
        "Messaging Session",
        "Handle Time (s)",
        "Speed To Answer (s)",
        "First Response (s)",
        "Review Reason",
    ]
    display_columns = [
        "Accepted At",
        "Messaging Session",
        "Handle Time",
        "Speed To Answer",
        "Longest Assignment Response",
        "Review Reason",
    ]
    if review_sessions is None or review_sessions.empty or not set(source_columns).issubset(
        review_sessions.columns
    ):
        return pd.DataFrame(columns=display_columns)

    display = review_sessions[source_columns].copy()
    accepted_at = pd.to_datetime(display["Accepted At"], errors="coerce")
    display["Accepted At"] = accepted_at.apply(
        lambda value: value.strftime("%d %b %Y %H:%M") if pd.notna(value) else "–"
    )
    duration_columns = {
        "Handle Time (s)": "Handle Time",
        "Speed To Answer (s)": "Speed To Answer",
        "First Response (s)": "Longest Assignment Response",
    }
    for source, target in duration_columns.items():
        display[target] = pd.to_numeric(display[source], errors="coerce").apply(_format_mmss)
    return display.drop(columns=duration_columns).loc[:, display_columns]


def _empty_snapshot() -> AgentMessagingSnapshot:
    return AgentMessagingSnapshot()


def calculate_agent_messaging_snapshot(
    agent_work: pd.DataFrame,
    metrics_long: pd.DataFrame,
    agent: str,
    start_date: date,
    end_date: date,
    verified_responses: Optional[pd.DataFrame] = None,
    assignment_responses: Optional[pd.DataFrame] = None,
) -> AgentMessagingSnapshot:
    """Return Messaging KPIs that can be attributed to one agent."""
    required_work = {
        "User: Full Name",
        "Accept Date",
        "Handle Time",
        "Speed To Answer",
        "Messaging Session Name",
    }
    if agent_work is None or agent_work.empty or not required_work.issubset(agent_work.columns):
        return _empty_snapshot()

    work = agent_work.copy()
    work["User: Full Name"] = work["User: Full Name"].astype("string").str.strip()
    work["_Agent Key"] = work["User: Full Name"].str.casefold()
    work["Messaging Session Name"] = work["Messaging Session Name"].astype(str).str.strip()
    work["Accept Date"] = parse_messaging_datetimes(work["Accept Date"])
    work["Handle Time"] = _finite_numeric(work["Handle Time"])
    work["Speed To Answer"] = _finite_numeric(work["Speed To Answer"])

    human = work[
        work["Accept Date"].notna()
        & work["Messaging Session Name"].ne("")
        & work["_Agent Key"].notna()
        & work["_Agent Key"].ne("")
        & work["_Agent Key"].ne("automated process")
    ].copy()
    if human.empty:
        return _empty_snapshot()

    selected_key = str(agent).strip().casefold()
    selected = human[human["_Agent Key"] == selected_key].copy()
    if selected.empty:
        return _empty_snapshot()

    selected_in_period = selected[selected["Accept Date"].dt.date.between(start_date, end_date)].copy()
    per_session = (
        selected_in_period.groupby("Messaging Session Name", as_index=False)
        .agg(
            Agent_Accept=("Accept Date", "min"),
            Agent_Handle_Secs=("Handle Time", lambda values: values.sum(min_count=1)),
        )
    )
    if per_session.empty:
        return _empty_snapshot()

    included_sessions = set(per_session["Messaging Session Name"])
    speed_values = selected_in_period["Speed To Answer"].dropna()
    speed_by_session = selected_in_period.groupby("Messaging Session Name")[
        "Speed To Answer"
    ].median()

    human_counts = human.groupby("Messaging Session Name")["_Agent Key"].nunique()
    per_session["Transferred"] = per_session["Messaging Session Name"].map(human_counts).fillna(0) > 1

    classified = classify_assignment_responses(human, metrics_long, assignment_responses, verified_responses)
    classified = classified.loc[
        classified["User: Full Name"].str.casefold().eq(selected_key)
        & classified["Accept Date"].dt.date.between(start_date, end_date)]
    no_reply_sessions = set(classified.loc[classified["Response Status"].eq("no_recorded_reply"), "Messaging Session Name"])
    response_records = classified.loc[classified["Response Status"].eq("responded"),
                                      ["Messaging Session Name", "Accept Date", "Response Seconds"]]
    response_by_session = response_records.groupby("Messaging Session Name")["Response Seconds"].max()

    handle_values = per_session["Agent_Handle_Secs"].dropna()
    response_values = response_records["Response Seconds"]
    measurable = int(len(response_values))
    review_rows = []
    for row in per_session.itertuples(index=False):
        session_name = row[0]
        accepted_at = row[1]
        handle_seconds = row[2]
        transferred = bool(row[3])
        speed_seconds = speed_by_session.get(session_name)
        first_response_seconds = response_by_session.get(session_name)
        reasons = []
        if session_name in no_reply_sessions:
            reasons.append("No agent reply recorded during an assignment")
        if pd.notna(first_response_seconds) and first_response_seconds > 60:
            reasons.append("First response >60s")
        if pd.notna(handle_seconds) and handle_seconds >= 15 * 60:
            reasons.append("Handling time ≥15m")
        if transferred:
            reasons.append("Transfer involvement")
        if reasons:
            review_rows.append(
                {
                    "Accepted At": accepted_at,
                    "Messaging Session": session_name,
                    "Handle Time (s)": handle_seconds,
                    "Speed To Answer (s)": speed_seconds,
                    "First Response (s)": first_response_seconds,
                    "Review Reason": "; ".join(reasons),
                }
            )
    review_sessions = pd.DataFrame(
        review_rows,
        columns=[
            "Accepted At",
            "Messaging Session",
            "Handle Time (s)",
            "Speed To Answer (s)",
            "First Response (s)",
            "Review Reason",
        ],
    ).sort_values("Accepted At").reset_index(drop=True)

    daily_rows = []
    for day in sorted(selected_in_period["Accept Date"].dt.date.unique()):
        day_sessions = per_session[per_session["Agent_Accept"].dt.date == day]
        session_names = set(day_sessions["Messaging Session Name"])
        day_handle = day_sessions["Agent_Handle_Secs"].dropna()
        day_speed = selected_in_period.loc[
            selected_in_period["Messaging Session Name"].isin(session_names),
            "Speed To Answer",
        ].dropna()
        day_response = response_records.loc[pd.to_datetime(response_records["Accept Date"]).dt.date == day, "Response Seconds"]
        daily_rows.append(
            {
                "Date": day,
                "Sessions Handled": int(len(day_sessions)),
                "Messaging AHT (s)": float(day_handle.mean()) if len(day_handle) else None,
                "Total Handle (s)": float(day_handle.sum()) if len(day_handle) else 0.0,
                "Transfer Involvement": int(day_sessions["Transferred"].sum()),
                "Median Speed to Answer (s)": (
                    float(day_speed.median()) if len(day_speed) else None
                ),
                "First Response <=60s (%)": (
                    float((day_response <= 60).mean() * 100) if len(day_response) else None
                ),
                "Median First Response (s)": (
                    float(day_response.median()) if len(day_response) else None
                ),
                "Measurable Responses": int(len(day_response)),
            }
        )
    daily = pd.DataFrame(daily_rows).sort_values("Date").reset_index(drop=True)

    return AgentMessagingSnapshot(
        sessions_handled=int(len(per_session)),
        accepted_assignments=int(len(selected_in_period)),
        aht_seconds=float(handle_values.mean()) if len(handle_values) else None,
        total_handle_seconds=float(handle_values.sum()) if len(handle_values) else 0.0,
        transfer_involvement=int(per_session["Transferred"].sum()),
        median_speed_to_answer_seconds=(
            float(speed_values.median()) if len(speed_values) else None
        ),
        first_response_within_60_pct=(
            float((response_values <= 60).mean() * 100) if measurable else None
        ),
        median_first_response_seconds=(
            float(response_values.median()) if measurable else None
        ),
        measurable_responses=measurable,
        no_recorded_replies=int(classified['Response Status'].eq('no_recorded_reply').sum()),
        unassessed_assignments=int(classified['Response Status'].eq('unassessed').sum()),
        verified_assignments=int(classified['Response Source'].isin(['verified_assignment', 'verified_session']).sum()),
        native_assignments=int(classified['Response Source'].eq('native').sum()),
        daily=daily,
        review_sessions=review_sessions,
    )
