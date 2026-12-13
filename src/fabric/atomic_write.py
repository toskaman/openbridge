"""Atomic file writes shared by every persistent store.

Every store writes a temporary file then replaces the target, so a crash mid-write never
leaves a truncated file. On Windows the replace is refused (WinError 5) while another
process holds the target open - readers included. The contention is brief, so the replace is
retried a bounded number of times before the error propagates unchanged.
"""
import os
import time


def replace_with_retry(tmp, target, attempts=20, delay_s=0.05):
    """os.replace with bounded retries on transient contention (see module docstring)."""
    for attempt in range(attempts):
        try:
            os.replace(tmp, target)
            return
        except OSError:
            if attempt + 1 >= attempts:
                raise
            time.sleep(delay_s)
