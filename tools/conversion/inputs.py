"""Pinned input declarations shared by model download and source bootstrap."""

import json
from pathlib import Path

LOCK = Path(__file__).with_name("mambo-inputs.json")
MAMBO = json.loads(LOCK.read_bytes())
