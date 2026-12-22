"""SQLite-backed time-series recorder and energy dashboard analytics.

Pure stdlib (sqlite3 + WAL mode + RLock) designed for local smart-home telemetry:
- Arbitrary entity/metric series with hour/day/month bucketing and min/max/avg/sum/count/delta.
- Energy ledger supporting grid_import, grid_export, solar, battery_charge,
  battery_discharge, water, and gas with tariff-based cost estimation, solar
  self-consumption, net grid balance, and per-source breakdown.
- Retention pruning via prune_older_than(days).
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any

ENERGY_KINDS = (
    'grid_import',
    'grid_export',
    'solar',
    'battery_charge',
    'battery_discharge',
    'water',
    'gas',
)

BUCKET_FORMATS = {
    'hour': '%Y-%m-%dT%H:00:00Z',
    'day': '%Y-%m-%d',
    'month': '%Y-%m',
}


class TimeSeriesError(ValueError):
    """Raised on invalid time-series or energy inputs."""


def _require_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise TimeSeriesError(f'{field_name} must be a non-empty string')
    return value.strip()


def _require_finite(value: Any, field_name: str, *, non_negative: bool = False) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise TimeSeriesError(f'{field_name} must be a finite number')
    val = float(value)
    if non_negative and val < 0.0:
        raise TimeSeriesError(f'{field_name} must be >= 0')
    return val


def _bucket_fmt(bucket: str) -> str:
    if bucket not in BUCKET_FORMATS:
        raise TimeSeriesError(f'unsupported bucket {bucket!r}; expected one of {tuple(BUCKET_FORMATS)}')
    return BUCKET_FORMATS[bucket]


def _compute_energy_kpis(kwh_by_kind: dict[str, float], cost_by_kind: dict[str, float]) -> dict[str, Any]:
    totals = {k: round(kwh_by_kind.get(k, 0.0), 6) for k in ENERGY_KINDS}
    solar = totals['solar']
    grid_import = totals['grid_import']
    grid_export = totals['grid_export']

    solar_self_consumed = max(0.0, solar - grid_export)
    self_consumption_pct = round((solar_self_consumed / solar) * 100.0, 2) if solar > 0.0 else 0.0
    net_grid = grid_import - grid_export

    import_cost = (
        cost_by_kind.get('grid_import', 0.0)
        + cost_by_kind.get('water', 0.0)
        + cost_by_kind.get('gas', 0.0)
    )
    export_revenue = cost_by_kind.get('grid_export', 0.0)
    net_cost = import_cost - export_revenue

    return {
        'totals_kwh': totals,
        'solar_self_consumed_kwh': round(solar_self_consumed, 6),
        'self_consumption_pct': self_consumption_pct,
        'net_grid_kwh': round(net_grid, 6),
        'estimated_import_cost': round(import_cost, 6),
        'estimated_export_revenue': round(export_revenue, 6),
        'estimated_net_cost': round(net_cost, 6),
    }


class TimeSeriesStore:
    """Thread-safe SQLite (WAL) store for entity time-series and energy summaries."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.RLock()
        self._raw_path = str(db_path)
        if self._raw_path != ':memory:':
            path = Path(db_path).resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            self.db_path: str | Path = path
            conn_target = str(path)
        else:
            self.db_path = ':memory:'
            conn_target = ':memory:'

        self._conn = sqlite3.connect(
            conn_target,
            timeout=5.0,
            check_same_thread=False,
        )
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.execute('PRAGMA journal_mode=WAL')
            self._conn.execute('PRAGMA synchronous=NORMAL')
            self._conn.execute('PRAGMA busy_timeout=5000')
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    entity_id TEXT NOT NULL,
                    metric TEXT NOT NULL,
                    value REAL NOT NULL,
                    unit TEXT NOT NULL,
                    ts REAL NOT NULL,
                    tags TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_metrics_lookup
                ON metrics (entity_id, metric, ts)
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_metrics_ts
                ON metrics (ts)
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS energy_readings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    kwh REAL NOT NULL,
                    tariff_per_kwh REAL NOT NULL,
                    cost REAL NOT NULL,
                    ts REAL NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_energy_ts
                ON energy_readings (ts)
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_energy_kind_ts
                ON energy_readings (kind, ts)
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> TimeSeriesStore:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def record_metric(
        self,
        entity_id: str,
        metric: str,
        value: float | int,
        unit: str = '',
        ts: float | None = None,
        tags: dict[str, Any] | None = None,
    ) -> int:
        eid = _require_str(entity_id, 'entity_id')
        mname = _require_str(metric, 'metric')
        val = _require_finite(value, 'value')
        if not isinstance(unit, str):
            raise TimeSeriesError('unit must be a string')
        timestamp = _require_finite(time.time() if ts is None else ts, 'ts')
        if tags is not None and not isinstance(tags, dict):
            raise TimeSeriesError('tags must be a dict or None')
        tags_json = json.dumps(tags or {}, sort_keys=True, allow_nan=False)

        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO metrics (entity_id, metric, value, unit, ts, tags)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (eid, mname, val, unit, timestamp, tags_json),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def query_series(
        self,
        entity_id: str,
        metric: str,
        start_ts: float,
        end_ts: float,
        bucket: str = 'hour',
    ) -> list[dict[str, Any]]:
        eid = _require_str(entity_id, 'entity_id')
        mname = _require_str(metric, 'metric')
        s_ts = _require_finite(start_ts, 'start_ts')
        e_ts = _require_finite(end_ts, 'end_ts')
        if e_ts < s_ts:
            raise TimeSeriesError('end_ts must be >= start_ts')
        fmt = _bucket_fmt(bucket)

        sql = """
            SELECT
                bucket,
                MIN(ts) AS start_ts,
                MAX(ts) AS end_ts,
                MIN(value) AS min_val,
                MAX(value) AS max_val,
                AVG(value) AS avg_val,
                SUM(value) AS sum_val,
                COUNT(*) AS cnt,
                MIN(first_val) AS first_val,
                MIN(last_val) AS last_val,
                MAX(unit) AS unit
            FROM (
                SELECT
                    strftime(?, ts, 'unixepoch') AS bucket,
                    ts,
                    value,
                    unit,
                    FIRST_VALUE(value) OVER (
                        PARTITION BY strftime(?, ts, 'unixepoch')
                        ORDER BY ts ASC, id ASC
                    ) AS first_val,
                    FIRST_VALUE(value) OVER (
                        PARTITION BY strftime(?, ts, 'unixepoch')
                        ORDER BY ts DESC, id DESC
                    ) AS last_val
                FROM metrics
                WHERE entity_id = ? AND metric = ? AND ts >= ? AND ts <= ?
            )
            GROUP BY bucket
            ORDER BY bucket ASC
        """
        with self._lock:
            rows = self._conn.execute(sql, (fmt, fmt, fmt, eid, mname, s_ts, e_ts)).fetchall()

        return [
            {
                'bucket': r[0],
                'start_ts': r[1],
                'end_ts': r[2],
                'min': r[3],
                'max': r[4],
                'avg': r[5],
                'sum': r[6],
                'count': r[7],
                'delta': r[9] - r[8],
                'unit': r[10],
            }
            for r in rows
        ]

    def record_energy(
        self,
        source_id: str,
        kind: str,
        kwh: float | int,
        tariff_per_kwh: float | int = 0.0,
        ts: float | None = None,
    ) -> int:
        sid = _require_str(source_id, 'source_id')
        if kind not in ENERGY_KINDS:
            raise TimeSeriesError(f'unsupported energy kind {kind!r}; expected one of {ENERGY_KINDS}')
        amount = _require_finite(kwh, 'kwh', non_negative=True)
        tariff = _require_finite(tariff_per_kwh, 'tariff_per_kwh', non_negative=True)
        timestamp = _require_finite(time.time() if ts is None else ts, 'ts')
        cost = amount * tariff

        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO energy_readings (source_id, kind, kwh, tariff_per_kwh, cost, ts)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (sid, kind, amount, tariff, cost, timestamp),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def energy_summary(
        self,
        start_ts: float,
        end_ts: float,
        bucket: str = 'day',
    ) -> dict[str, Any]:
        s_ts = _require_finite(start_ts, 'start_ts')
        e_ts = _require_finite(end_ts, 'end_ts')
        if e_ts < s_ts:
            raise TimeSeriesError('end_ts must be >= start_ts')
        fmt = _bucket_fmt(bucket)

        with self._lock:
            bucket_rows = self._conn.execute(
                """
                SELECT
                    strftime(?, ts, 'unixepoch') AS bkt,
                    kind,
                    SUM(kwh) AS total_kwh,
                    SUM(cost) AS total_cost
                FROM energy_readings
                WHERE ts >= ? AND ts <= ?
                GROUP BY bkt, kind
                ORDER BY bkt ASC
                """,
                (fmt, s_ts, e_ts),
            ).fetchall()
            source_rows = self._conn.execute(
                """
                SELECT
                    source_id,
                    kind,
                    SUM(kwh) AS total_kwh,
                    SUM(cost) AS total_cost
                FROM energy_readings
                WHERE ts >= ? AND ts <= ?
                GROUP BY source_id, kind
                ORDER BY source_id ASC, kind ASC
                """,
                (s_ts, e_ts),
            ).fetchall()

        overall_kwh: dict[str, float] = {}
        overall_cost: dict[str, float] = {}
        per_bucket_kwh: dict[str, dict[str, float]] = {}
        per_bucket_cost: dict[str, dict[str, float]] = {}

        for bkt, kind, kwh_sum, cost_sum in bucket_rows:
            overall_kwh[kind] = overall_kwh.get(kind, 0.0) + kwh_sum
            overall_cost[kind] = overall_cost.get(kind, 0.0) + cost_sum
            per_bucket_kwh.setdefault(bkt, {})[kind] = kwh_sum
            per_bucket_cost.setdefault(bkt, {})[kind] = cost_sum

        buckets = []
        for bkt in sorted(per_bucket_kwh):
            kpis = _compute_energy_kpis(per_bucket_kwh[bkt], per_bucket_cost[bkt])
            buckets.append({'bucket': bkt, **kpis})

        by_source: dict[str, dict[str, Any]] = {}
        for sid, kind, kwh_sum, cost_sum in source_rows:
            entry = by_source.setdefault(sid, {'total_kwh': 0.0, 'total_cost': 0.0, 'by_kind': {}})
            entry['total_kwh'] = round(entry['total_kwh'] + kwh_sum, 6)
            entry['total_cost'] = round(entry['total_cost'] + cost_sum, 6)
            entry['by_kind'][kind] = {'kwh': round(kwh_sum, 6), 'cost': round(cost_sum, 6)}

        summary = _compute_energy_kpis(overall_kwh, overall_cost)
        return {
            'start_ts': s_ts,
            'end_ts': e_ts,
            'bucket': bucket,
            **summary,
            'by_source': by_source,
            'buckets': buckets,
        }

    def prune_older_than(self, days: float | int, *, now: float | None = None) -> dict[str, Any]:
        retention_days = _require_finite(days, 'days', non_negative=True)
        ref_now = _require_finite(time.time() if now is None else now, 'now')
        cutoff = ref_now - retention_days * 86400.0

        with self._lock:
            m_cur = self._conn.execute('DELETE FROM metrics WHERE ts < ?', (cutoff,))
            e_cur = self._conn.execute('DELETE FROM energy_readings WHERE ts < ?', (cutoff,))
            self._conn.commit()
            return {
                'cutoff_ts': cutoff,
                'metrics_deleted': m_cur.rowcount,
                'energy_deleted': e_cur.rowcount,
            }
