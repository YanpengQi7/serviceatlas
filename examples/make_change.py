"""Apply the example change to a copy of the sample service.

    python3 examples/make_change.py examples/sample-service
"""

import sys
from pathlib import Path

EDITS = {
    "app/notify.py": [('"NOTIFY_TIMEOUT", "2.0"', '"NOTIFY_TIMEOUT", "0.5"'),
                      ('"NOTIFY_MAX_RETRIES", "3"', '"NOTIFY_MAX_RETRIES", "8"')],
    "config/settings.yaml": [("pool_size: 5", "pool_size: 50")],
    "deploy/k8s.yaml": [("            timeoutSeconds: 2\n", "")],
}

root = Path(sys.argv[1])
for name, edits in EDITS.items():
    text = (root / name).read_text(encoding="utf-8")
    for old, new in edits:
        if old not in text:
            sys.exit(f"{name}: {old!r} not found")
        text = text.replace(old, new)
    (root / name).write_text(text, encoding="utf-8")
