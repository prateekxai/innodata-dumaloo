"""Fictional names only (rules.md 5.7): sites, halls, info-log messages. No real vendors or places."""

from __future__ import annotations

SITE_NAMES = (
    "Northgate",
    "Kestrel Park",
    "Ashford Vale",
    "Brindle Point",
    "Corran Ridge",
    "Larchmont Yard",
    "Highmoor",
    "Eastwick Lane",
    "Tarrow Field",
    "Quillon Bay",
)
HALLS = ("Hall A", "Hall B", "Hall C", "Hall D")

# Benign info-log entries: (device, message). They never mention a PDU, a UPS or a server.
INFO_MESSAGES = (
    ("SW-1", "Firmware check completed"),
    ("SW-2", "Port 14 link up"),
    ("CRAC-2", "Filter maintenance logged"),
    ("BMS", "Shift report exported"),
    ("FIRE-1", "Weekly panel self-test passed"),
    ("CRAC-1", "Setpoint confirmed 18.0 °C"),
    ("BMS", "Badge reader sync completed"),
    ("SW-3", "Config backup saved"),
    ("LEAK-1", "Sensor loop test passed"),
    ("CAM-4", "Recording schedule updated"),
)
RACK_INFO = ("Rear door opened (badge {badge})", "Asset tag scanned", "Blanking panel fitted")
