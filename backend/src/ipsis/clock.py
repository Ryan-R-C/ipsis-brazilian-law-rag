"""Current date in the time zone of the official sources (RN-104 collection date, RN-706 month).

The validator never reads the clock (RN-401); it counts from the date of the base.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

BRAZIL_TZ = ZoneInfo("America/Sao_Paulo")


def today_in_brazil() -> date:
    """Today's date in Brazil's official time zone."""
    return datetime.now(BRAZIL_TZ).date()
