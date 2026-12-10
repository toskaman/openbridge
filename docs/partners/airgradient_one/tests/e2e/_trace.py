"""Timestamped JSONL trace for the AirGradient end-to-end audit pipelines.

One line per hop. Every line carries `ts` (UTC ISO-8601), `pipeline` and `step`. The first line of a
file is `trace_open`; the file is truncated when the module is imported so a run never mixes with an
older one. Nothing is ever retyped into a log: the tests write these lines themselves.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class Trace:
    def __init__(self, name: str, pipeline: str, reset: bool = True):
        self.dir = Path(__file__).resolve().parents[1] / 'logs'
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / ('%s.jsonl' % name)
        if reset:
            self.path.write_text('', encoding='utf-8')
        self.pipeline = pipeline
        self.hop('trace_open', simulated=True, python=__import__('sys').version)

    def hop(self, step: str, **fields) -> dict:
        record = {'ts': datetime.now(timezone.utc).isoformat(), 'pipeline': self.pipeline, 'step': step}
        record.update(fields)
        with self.path.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=False) + '\n')
        return record
