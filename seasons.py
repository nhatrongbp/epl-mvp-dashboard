from datetime import datetime


def get_season(start_at_iso):
    dt = datetime.fromisoformat(start_at_iso.replace("Z", "+00:00"))
    start_year = dt.year if dt.month >= 6 else dt.year - 1
    return f"{start_year}-{start_year + 1}"


def is_valid_match(name):
    return name.startswith("MOTM")