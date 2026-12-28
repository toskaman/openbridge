"""`python -m dev.tuya_link`: the owner's Tuya link helper, kept at this address for the docs and scripts.

The code lives in `src/adapters/tuya_link.py`: the installed application (wheel, demo edition, Docker) uses it for
`POST /api/v2/tuya/cloud-import` and does not ship `dev/`. This module *is* that module, so nothing is loaded twice.
"""
import sys

from src.adapters import tuya_link as _impl

if __name__ == '__main__':
    raise SystemExit(_impl.main())
sys.modules[__name__] = _impl
