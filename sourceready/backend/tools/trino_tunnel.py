"""Open the connection to Draup's data with your own bigdata_ops settings and SSH key. Ctrl+C closes it."""

import json
import os
import sys
from pathlib import Path

path = Path.home() / ".config/bigdata_ops/config.json"
try:
    c = json.loads(path.read_text())
    to = f"localhost:{c.get('trino_local_port', 5439)}:{c['trino_remote_host']}:{c['trino_remote_port']}"
    who = f"{c['trino_ssh_user']}@{c['trino_ssh_bastion']}"
except (OSError, ValueError, KeyError) as exc:
    sys.exit(f"Your bigdata_ops Trino settings are missing ({exc}). Ask the big data team to set them up.")
print("Connected to Draup's data while this stays open. Press Ctrl+C to close it.", flush=True)
os.execvp("ssh", ["ssh", "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=30", "-L", to, who])
