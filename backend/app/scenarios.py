"""Virtual-clock jury fixtures. Values are synthetic banking events."""
from datetime import datetime, timedelta, timezone

START = datetime(2025, 1, 15, 9, tzinfo=timezone.utc)
SCENARIOS = {
    "coercion": [
        (0, "fd_liquidation", 48000000),
        (2, "new_beneficiary", None),
        (24, "limit_increase", None),
        (25, "safety_disabled", None),
        (26, "large_first_transfer", 48000000),
    ],
    "planned": [
        (0, "planned_payment", 48000000),
        (2, "fd_liquidation", 48000000),
        (24, "new_beneficiary", None),
        (26, "large_first_transfer", 48000000),
    ],
    "unplanned": [
        (0, "fd_liquidation", 48000000),
        (24, "new_beneficiary", None),
        (26, "large_first_transfer", 48000000),
    ],
}

