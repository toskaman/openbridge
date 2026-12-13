"""Wait for a fine-tune to write train_meta.json, on a time budget instead of a poll count.

The v5 chain waited in a shell loop capped at 2 000 polls of 2 minutes. A poll is not a fixed duration (a
suspended PC makes the pending sleep return at once), so that cap was not a time limit, and the chain gave up
while the trainer was still running. This waits `--max-hours` of elapsed time and only then exits 1.

    python dev/ai_training/wait_for_run.py --out E:/OpenBridgeAI/runs/llama3b_v5
"""
import argparse
import json
import sys
import time
from pathlib import Path

DEFAULT_MAX_HOURS = 24.0
DONE = 'train_meta.json'


def wait_for(path, max_seconds, interval, now=time.monotonic, sleep=time.sleep):
    """(found, waited_s) after waiting for `path` within `max_seconds` of elapsed time.

    The budget comes from the clock, never from the number of polls. `now` and `sleep` are injectable, so a
    fourteen-hour wait is tested in milliseconds.
    """
    t0 = now()
    while not path.exists():
        waited = now() - t0
        if waited > max_seconds:
            return False, waited
        sleep(interval)
    return True, now() - t0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, help='run folder, the --out given to train_lora.py')
    ap.add_argument('--max-hours', type=float, default=DEFAULT_MAX_HOURS,
                    help='give up after this much elapsed time')
    ap.add_argument('--interval', type=float, default=120.0, help='seconds between two checks')
    a = ap.parse_args(argv)
    if a.interval <= 0:
        ap.error('--interval must be > 0')
    if a.max_hours < 0:
        ap.error('--max-hours must be >= 0')
    path = Path(a.out) / DONE
    print(json.dumps({'waiting_for': str(path), 'max_hours': a.max_hours}), flush=True)
    found, waited = wait_for(path, a.max_hours * 3600, a.interval)
    print(json.dumps({'found' if found else 'timeout': str(path), 'waited_hours': round(waited / 3600, 2)}),
          flush=True)
    return 0 if found else 1


if __name__ == '__main__':
    sys.exit(main())
