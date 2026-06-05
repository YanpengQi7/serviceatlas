"""Lightweight telemetry: metrics + structured logging.

Note: metrics and logging exist, but there is no distributed tracing and no
alert rules / dashboards in this repo — exactly the kind of gap the
Observability Gap Analyzer should surface.
"""

import logging

from prometheus_client import Counter, Histogram

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("sample-service")

# Request counters and latency histogram (no per-dependency error metrics yet).
notes_requests_total = Counter(
    "notes_requests_total", "Total note requests", ["method", "outcome"]
)
note_read_latency_seconds = Histogram(
    "note_read_latency_seconds", "Latency of note reads"
)
