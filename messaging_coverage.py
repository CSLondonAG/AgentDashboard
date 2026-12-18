"""Coverage checks for conversation-verified Messaging assignments."""
from dataclasses import dataclass
import pandas as pd

@dataclass(frozen=True)
class AssignmentCoverage:
    accepted: int = 0
    verified: int = 0
    export_latest_utc: str = ""

    @property
    def complete(self):
        return self.accepted > 0 and self.verified == self.accepted

def assignment_coverage(work, details, agent, start_date, end_date):
    """Match the same accepted work IDs/session names used by the KPI engine.

    An unmatched or ambiguous row is unknown, not a verified non-response.
    The export date is informational only; coverage is assessed per assignment.
    """
    latest = ""
    if details is not None and "Accepted At UTC" in details:
        dates = pd.to_datetime(details["Accepted At UTC"], format="mixed", utc=True, errors="coerce")
        if dates.notna().any():
            latest = dates.max().strftime("%d %b %Y %H:%M UTC")
    required = {"User: Full Name", "Accept Date", "Messaging Session Name"}
    if work is None or not required.issubset(work.columns):
        return AssignmentCoverage(export_latest_utc=latest)
    dates = pd.to_datetime(work["Accept Date"], format="mixed", dayfirst=True, errors="coerce")
    names = work["User: Full Name"].astype("string").str.strip().str.casefold()
    sessions = work["Messaging Session Name"].astype(str).str.strip()
    selected = work.loc[names.eq(str(agent).strip().casefold()) & names.ne("automated process")
                        & dates.dt.date.between(start_date, end_date) & sessions.ne("")].copy()
    total = len(selected)
    required_detail = {"Agent Work ID", "Messaging Session Name", "Response Status", "First Response Seconds"}
    if not total or "Agent Work ID" not in selected or details is None or not required_detail.issubset(details.columns):
        return AssignmentCoverage(total, 0, latest)
    def keys(frame):
        return frame["Agent Work ID"].astype("string").str.strip().str[:15]
    d = details.copy()
    d["_id"] = keys(d)
    d = d.loc[d["_id"].notna() & d["_id"].ne("") & ~d["_id"].duplicated(keep=False)]
    d["_session"] = d["Messaging Session Name"].astype(str).str.strip()
    sec = pd.to_numeric(d["First Response Seconds"], errors="coerce")
    valid = d["Response Status"].eq("no_recorded_reply") | (
        d["Response Status"].eq("responded") & sec.ge(0) & sec.lt(float("inf")))
    d = d.loc[valid, ["_id", "_session"]]
    selected["_id"] = keys(selected)
    selected["_session"] = selected["Messaging Session Name"].astype(str).str.strip()
    selected = selected.loc[selected["_id"].notna() & selected["_id"].ne("")
                            & ~selected["_id"].duplicated(keep=False)]
    matched = selected.merge(d, on=["_id", "_session"], how="inner")
    return AssignmentCoverage(total, len(matched), latest)
