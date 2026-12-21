"""Exhaustive stdlib unittest suite for automations and time-series runtime modules."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import threading
import unittest

from src.runtime.automations import (
    Automation,
    AutomationEngine,
    AutomationError,
    Blueprint,
    BlueprintParam,
    TraceStore,
)
from src.runtime.timeseries import TimeSeriesError, TimeSeriesStore


def _utc_ts(year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0) -> float:
    return datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc).timestamp()


class FakeClock:
    def __init__(self, initial: float) -> None:
        self.now = initial

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


class TestAutomationEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock(_utc_ts(2026, 6, 15, 12, 0, 0))  # Monday 12:00 UTC
        self.calls: list[tuple[dict, dict]] = []
        self.sleeps: list[float] = []

        def executor(action: dict, ctx: dict) -> dict:
            self.calls.append((action, ctx))
            if action.get('action') == 'fail.boom':
                raise RuntimeError('device offline')
            return {'ok': True, 'dispatched': action.get('action')}

        self.engine = AutomationEngine(
            executor=executor,
            clock=self.clock,
            sleep_fn=self.sleeps.append,
        )

    def tearDown(self) -> None:
        self.engine.close()

    def test_state_change_trigger_with_for_seconds_and_cancel(self) -> None:
        self.engine.register_automation(Automation(
            automation_id='door_open_alert',
            triggers=[{
                'type': 'state_change',
                'entity_id': 'binary.front_door',
                'from_state': 'closed',
                'to_state': 'open',
                'for_seconds': 60,
            }],
            actions=[{'action': 'notify.send', 'target': 'owner', 'params': {'msg': 'door left open'}}],
        ))
        self.engine.set_state('binary.front_door', 'closed')

        # Open then close before 60s -> cancelled
        self.assertEqual(self.engine.emit_state('binary.front_door', 'open'), [])
        self.clock.advance(30)
        self.engine.emit_state('binary.front_door', 'closed')
        self.clock.advance(60)
        self.assertEqual(self.engine.tick(), [])
        self.assertEqual(len(self.calls), 0)

        # Open and stay open 60s -> fires
        self.engine.emit_state('binary.front_door', 'open')
        self.clock.advance(59)
        self.assertEqual(self.engine.tick(), [])
        self.clock.advance(1)
        traces = self.engine.tick()
        self.assertEqual(len(traces), 1)
        self.assertEqual(traces[0].status, 'completed')
        self.assertEqual(len(self.calls), 1)

    def test_numeric_threshold_hysteresis_above_and_below(self) -> None:
        self.engine.register_automation(Automation(
            automation_id='high_temp',
            triggers=[{'type': 'numeric_threshold', 'entity_id': 'sensor.temp', 'above': 28.0}],
            actions=[{'action': 'fan.on', 'target': 'fan.living'}],
        ))
        self.engine.register_automation(Automation(
            automation_id='freeze_guard',
            triggers=[{'type': 'numeric_threshold', 'entity_id': 'sensor.temp', 'below': 4.0}],
            actions=[{'action': 'heater.on', 'target': 'heater.garage'}],
        ))

        self.assertEqual(self.engine.emit_state('sensor.temp', 25.0), [])
        t1 = self.engine.emit_state('sensor.temp', 29.5)
        self.assertEqual(len(t1), 1)
        self.assertEqual(t1[0].automation_id, 'high_temp')
        # Staying above does not refire
        self.assertEqual(self.engine.emit_state('sensor.temp', 31.0), [])
        # Dropping below 28 and re-crossing refires
        self.assertEqual(self.engine.emit_state('sensor.temp', 27.0), [])
        t2 = self.engine.emit_state('sensor.temp', 28.5)
        self.assertEqual(len(t2), 1)
        # Dropping below 4 triggers freeze_guard
        t3 = self.engine.emit_state('sensor.temp', 2.5)
        self.assertEqual(len(t3), 1)
        self.assertEqual(t3[0].automation_id, 'freeze_guard')

    def test_schedule_cron_interval_and_at(self) -> None:
        self.engine.register_automation(Automation(
            automation_id='cron_job',
            triggers=[{'type': 'schedule', 'cron': '15 12 * * 1'}],  # Monday 12:15 UTC
            actions=[{'action': 'task.cron'}],
        ))
        self.engine.register_automation(Automation(
            automation_id='interval_job',
            triggers=[{'type': 'schedule', 'interval_seconds': 300}],
            actions=[{'action': 'task.interval'}],
        ))
        self.engine.register_automation(Automation(
            automation_id='daily_at',
            triggers=[{'type': 'schedule', 'at': '12:20', 'days': ['mon']}],
            actions=[{'action': 'task.at'}],
        ))

        # At 12:05 -> interval fires
        self.clock.advance(300)
        t_iv = self.engine.tick()
        self.assertEqual([t.automation_id for t in t_iv], ['interval_job'])

        # At 12:15:00 -> cron + interval fire; ticking again at 12:15:30 does not duplicate cron
        self.clock.now = _utc_ts(2026, 6, 15, 12, 15, 0)
        t_cron = self.engine.tick()
        self.assertCountEqual([t.automation_id for t in t_cron], ['cron_job', 'interval_job'])
        self.clock.now = _utc_ts(2026, 6, 15, 12, 15, 30)
        self.assertEqual(self.engine.tick(), [])

        # At 12:20:00 -> daily_at + interval fire
        self.clock.now = _utc_ts(2026, 6, 15, 12, 20, 0)
        t_at = self.engine.tick()
        self.assertCountEqual([t.automation_id for t in t_at], ['daily_at', 'interval_job'])

    def test_device_event_trigger_and_subset_match(self) -> None:
        self.engine.register_automation(Automation(
            automation_id='double_click',
            triggers=[{
                'type': 'device_event',
                'event_type': 'button_press',
                'device_id': 'btn_1',
                'match': {'clicks': 2, 'meta': {'hold': False}},
            }],
            actions=[{'action': 'scene.activate', 'target': 'movie'}],
        ))

        self.assertEqual(
            self.engine.emit_event('button_press', device_id='btn_1', payload={'clicks': 1}),
            [],
        )
        traces = self.engine.emit_event(
            'button_press',
            device_id='btn_1',
            payload={'clicks': 2, 'meta': {'hold': False, 'battery': 95}},
        )
        self.assertEqual(len(traces), 1)
        self.assertEqual(traces[0].trigger_type, 'device_event')

    def test_composite_conditions_and_or_not_time_window_state(self) -> None:
        self.engine.set_state('person.alice', 'home')
        self.engine.set_state('sensor.lux', 15)
        self.engine.set_state('input.vacation', 'off')

        self.engine.register_automation(Automation(
            automation_id='night_comfort',
            triggers=[{'type': 'device_event', 'event_type': 'ping'}],
            conditions=[{
                'type': 'and',
                'conditions': [
                    {
                        'type': 'or',
                        'conditions': [
                            {'type': 'state', 'entity_id': 'person.alice', 'equals': 'home'},
                            {'type': 'state', 'entity_id': 'person.bob', 'equals': 'home'},
                        ],
                    },
                    {'type': 'state', 'entity_id': 'sensor.lux', 'below': 50},
                    {
                        'type': 'not',
                        'condition': {'type': 'state', 'entity_id': 'input.vacation', 'equals': 'on'},
                    },
                    # Overnight window 22:00 -> 06:00
                    {'type': 'time_window', 'after': '22:00', 'before': '06:00'},
                ],
            }],
            actions=[{'action': 'light.turn_on', 'target': 'light.hall'}],
        ))

        # At 12:00 -> outside overnight window -> condition_failed
        t_day = self.engine.emit_event('ping')
        self.assertEqual(t_day[0].status, 'condition_failed')
        self.assertEqual(len(self.calls), 0)

        # At 23:30 -> passes all conditions
        self.clock.now = _utc_ts(2026, 6, 15, 23, 30, 0)
        t_night = self.engine.emit_event('ping')
        self.assertEqual(t_night[0].status, 'completed')
        self.assertEqual(len(self.calls), 1)

        # Enable vacation -> negated condition fails
        self.engine.set_state('input.vacation', 'on')
        t_vac = self.engine.emit_event('ping')
        self.assertEqual(t_vac[0].status, 'condition_failed')
        self.assertEqual(len(self.calls), 1)

    def test_delay_dry_run_undo_and_auto_rollback(self) -> None:
        self.engine.register_automation(Automation(
            automation_id='evening_routine',
            triggers=[{'type': 'device_event', 'event_type': 'start'}],
            actions=[
                {
                    'action': 'light.on',
                    'target': 'light.1',
                    'undo': {'action': 'light.off', 'target': 'light.1'},
                },
                {'delay_seconds': 5},
                {
                    'action': 'blind.close',
                    'target': 'cover.1',
                    'undo': {'action': 'blind.open', 'target': 'cover.1'},
                },
            ],
        ))

        # Dry run records steps without calling executor or sleeping
        dry_trace = self.engine.emit_event('start', dry_run=True)[0]
        self.assertEqual(dry_trace.status, 'dry_run')
        self.assertEqual(len(self.calls), 0)
        self.assertEqual(self.sleeps, [])
        with self.assertRaises(AutomationError):
            self.engine.undo_run(dry_trace.run_id)

        # Live run executes actions & delay
        live_trace = self.engine.emit_event('start')[0]
        self.assertEqual(live_trace.status, 'completed')
        self.assertEqual(self.sleeps, [5.0])
        self.assertEqual([c[0]['action'] for c in self.calls], ['light.on', 'blind.close'])

        # Undo rolls back in LIFO order and blocks double-undo
        undone = self.engine.undo_run(live_trace.run_id)
        self.assertEqual(undone.status, 'rolled_back')
        self.assertEqual(
            [c[0]['action'] for c in self.calls[2:]],
            ['blind.open', 'light.off'],
        )
        with self.assertRaises(AutomationError):
            self.engine.undo_run(live_trace.run_id)

        # Auto rollback_on_error reverts earlier steps when a later step raises
        self.calls.clear()
        self.engine.register_automation(Automation(
            automation_id='atomic_seq',
            triggers=[{'type': 'device_event', 'event_type': 'go_atomic'}],
            rollback_on_error=True,
            actions=[
                {'action': 'valve.open', 'undo': {'action': 'valve.close'}},
                {'action': 'fail.boom'},
            ],
        ))
        failed_trace = self.engine.emit_event('go_atomic')[0]
        self.assertEqual(failed_trace.status, 'rolled_back')
        self.assertEqual([c[0]['action'] for c in self.calls], ['valve.open', 'fail.boom', 'valve.close'])

    def test_builtin_blueprints_and_custom_validation(self) -> None:
        # 1. motion_light with timer
        self.engine.instantiate_blueprint(
            'motion_light',
            'hall_motion',
            {
                'motion_entity': 'binary.hall_motion',
                'light_entity': 'light.hall',
                'off_delay_seconds': 120,
                'brightness': 80,
            },
        )
        self.engine.set_state('binary.hall_motion', 'off')
        t = self.engine.emit_state('binary.hall_motion', 'on')[0]
        self.assertEqual(t.status, 'completed')
        self.assertEqual(self.calls[-1][0]['action'], 'light.turn_on')
        self.assertEqual(self.calls[-1][0]['params']['brightness'], 80)

        # Timer fires after 120s
        self.clock.advance(120)
        timer_traces = self.engine.tick()
        self.assertEqual(len(timer_traces), 1)
        self.assertEqual(timer_traces[0].trigger_type, 'timer')
        self.assertEqual(self.calls[-1][0]['action'], 'light.turn_off')

        # 2. energy_peak_shed
        self.engine.instantiate_blueprint(
            'energy_peak_shed',
            'shed_ev',
            {'power_entity': 'sensor.grid_w', 'peak_watts': 6000, 'shed_entity': 'switch.ev_charger'},
        )
        t_shed = self.engine.emit_state('sensor.grid_w', 6500)[0]
        self.assertEqual(t_shed.automation_id, 'shed_ev')
        self.assertEqual(self.calls[-1][0]['action'], 'switch.turn_off')
        self.assertEqual(self.calls[-1][0]['target'], 'switch.ev_charger')

        # 3. away_eco_mode
        self.engine.instantiate_blueprint(
            'away_eco_mode',
            'home_away',
            {'presence_entity': 'group.family', 'climate_entity': 'climate.main', 'eco_temp': 16.5, 'for_seconds': 60},
        )
        self.engine.set_state('group.family', 'home')
        self.engine.emit_state('group.family', 'away')
        self.clock.advance(60)
        t_eco = self.engine.tick()
        self.assertEqual([x.automation_id for x in t_eco], ['home_away'])
        self.assertEqual(self.calls[-2][0]['params']['temperature'], 16.5)

        # 4. Custom blueprint parameter validation errors
        bp = Blueprint(
            blueprint_id='custom_bp',
            name='Custom',
            description='test',
            parameters={'count': BlueprintParam('int', required=True, min_value=1, max_value=10)},
            triggers=[{'type': 'device_event', 'event_type': 'ev'}],
            actions=[{'action': 'do.thing', 'params': {'n': '{{count}}'}}],
        )
        self.engine.register_blueprint(bp)
        with self.assertRaises(AutomationError):
            self.engine.instantiate_blueprint('custom_bp', 'bad_bool', {'count': True})
        with self.assertRaises(AutomationError):
            self.engine.instantiate_blueprint('custom_bp', 'bad_range', {'count': 99})
        with self.assertRaises(AutomationError):
            self.engine.instantiate_blueprint('custom_bp', 'bad_missing', {})

    def test_persistent_traces_json_and_sqlite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for filename in ('traces.json', 'traces.sqlite'):
                path = Path(tmp) / filename
                eng = AutomationEngine(trace_path=path, clock=self.clock)
                eng.register_automation(Automation(
                    automation_id='auto_persist',
                    triggers=[{'type': 'device_event', 'event_type': 'fire'}],
                    actions=[{'action': 'noop.run'}],
                ))
                run_id = eng.emit_event('fire')[0].run_id
                eng.close()

                # Reload fresh store and verify inspection
                reloaded = TraceStore(path)
                try:
                    fetched = reloaded.get(run_id)
                    self.assertIsNotNone(fetched)
                    assert fetched is not None
                    self.assertEqual(fetched.automation_id, 'auto_persist')
                    self.assertEqual(fetched.status, 'completed')
                    listed = reloaded.list(automation_id='auto_persist')
                    self.assertEqual(len(listed), 1)
                    self.assertEqual(listed[0].run_id, run_id)
                finally:
                    reloaded.close()


class TestTimeSeriesStore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / 'telemetry.sqlite'
        self.store = TimeSeriesStore(self.db_path)

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_metric_bucketing_hour_day_month_and_aggregates(self) -> None:
        # Hour 1 (May 10, 10:00..10:45): values 10, 15, 25 -> min=10, max=25, avg=50/3, sum=50, count=3, delta=15
        self.store.record_metric('meter.main', 'kwh_total', 10.0, 'kWh', ts=_utc_ts(2026, 5, 10, 10, 5), tags={'floor': 1})
        self.store.record_metric('meter.main', 'kwh_total', 15.0, 'kWh', ts=_utc_ts(2026, 5, 10, 10, 20))
        self.store.record_metric('meter.main', 'kwh_total', 25.0, 'kWh', ts=_utc_ts(2026, 5, 10, 10, 45))
        # Hour 2 (May 10, 11:10..11:50): values 30, 40 -> delta=10
        self.store.record_metric('meter.main', 'kwh_total', 30.0, 'kWh', ts=_utc_ts(2026, 5, 10, 11, 10))
        self.store.record_metric('meter.main', 'kwh_total', 40.0, 'kWh', ts=_utc_ts(2026, 5, 10, 11, 50))
        # Next month (June 1, 08:00): value 100 -> delta=0
        self.store.record_metric('meter.main', 'kwh_total', 100.0, 'kWh', ts=_utc_ts(2026, 6, 1, 8, 0))

        start = _utc_ts(2026, 5, 1, 0, 0)
        end = _utc_ts(2026, 6, 30, 23, 59)

        hourly = self.store.query_series('meter.main', 'kwh_total', start, end, bucket='hour')
        self.assertEqual(len(hourly), 3)
        self.assertEqual(hourly[0]['bucket'], '2026-05-10T10:00:00Z')
        self.assertAlmostEqual(hourly[0]['min'], 10.0)
        self.assertAlmostEqual(hourly[0]['max'], 25.0)
        self.assertAlmostEqual(hourly[0]['avg'], 50.0 / 3.0)
        self.assertAlmostEqual(hourly[0]['sum'], 50.0)
        self.assertEqual(hourly[0]['count'], 3)
        self.assertAlmostEqual(hourly[0]['delta'], 15.0)
        self.assertEqual(hourly[0]['unit'], 'kWh')

        daily = self.store.query_series('meter.main', 'kwh_total', start, end, bucket='day')
        self.assertEqual(len(daily), 2)
        self.assertEqual(daily[0]['bucket'], '2026-05-10')
        self.assertEqual(daily[0]['count'], 5)
        self.assertAlmostEqual(daily[0]['delta'], 30.0)  # 40 - 10

        monthly = self.store.query_series('meter.main', 'kwh_total', start, end, bucket='month')
        self.assertEqual([m['bucket'] for m in monthly], ['2026-05', '2026-06'])
        self.assertAlmostEqual(monthly[0]['sum'], 120.0)
        self.assertAlmostEqual(monthly[1]['delta'], 0.0)

    def test_energy_summary_solar_grid_cost_and_sources(self) -> None:
        day1 = _utc_ts(2026, 7, 1, 12, 0)
        day2 = _utc_ts(2026, 7, 2, 12, 0)

        # Day 1: 10 kWh solar, 4 kWh exported (@0.10), 6 kWh imported (@0.25), battery & water/gas
        self.store.record_energy('pv.roof', 'solar', 10.0, 0.0, ts=day1)
        self.store.record_energy('grid.main', 'grid_export', 4.0, 0.10, ts=day1)
        self.store.record_energy('grid.main', 'grid_import', 6.0, 0.25, ts=day1)
        self.store.record_energy('bat.wall', 'battery_charge', 3.0, 0.0, ts=day1)
        self.store.record_energy('bat.wall', 'battery_discharge', 2.5, 0.0, ts=day1)
        self.store.record_energy('meter.water', 'water', 0.5, 2.0, ts=day1)
        self.store.record_energy('meter.gas', 'gas', 2.0, 0.15, ts=day1)

        # Day 2: 5 kWh solar, 0 export, 2 kWh import (@0.25)
        self.store.record_energy('pv.roof', 'solar', 5.0, 0.0, ts=day2)
        self.store.record_energy('grid.main', 'grid_import', 2.0, 0.25, ts=day2)

        summary = self.store.energy_summary(_utc_ts(2026, 7, 1, 0, 0), _utc_ts(2026, 7, 3, 0, 0), bucket='day')
        self.assertAlmostEqual(summary['totals_kwh']['solar'], 15.0)
        self.assertAlmostEqual(summary['totals_kwh']['grid_import'], 8.0)
        self.assertAlmostEqual(summary['totals_kwh']['grid_export'], 4.0)
        self.assertAlmostEqual(summary['totals_kwh']['battery_charge'], 3.0)
        self.assertAlmostEqual(summary['totals_kwh']['battery_discharge'], 2.5)
        # Solar self-consumed = 15 - 4 = 11 kWh -> 73.33%
        self.assertAlmostEqual(summary['solar_self_consumed_kwh'], 11.0)
        self.assertAlmostEqual(summary['self_consumption_pct'], 73.33)
        # Net grid = 8 - 4 = 4 kWh
        self.assertAlmostEqual(summary['net_grid_kwh'], 4.0)
        # Import cost = 8*0.25 (2.0) + water 0.5*2.0 (1.0) + gas 2.0*0.15 (0.3) = 3.3
        # Export revenue = 4*0.10 = 0.4 -> net cost = 2.9
        self.assertAlmostEqual(summary['estimated_import_cost'], 3.3)
        self.assertAlmostEqual(summary['estimated_export_revenue'], 0.4)
        self.assertAlmostEqual(summary['estimated_net_cost'], 2.9)

        # Per-bucket & per-source breakdowns
        self.assertEqual([b['bucket'] for b in summary['buckets']], ['2026-07-01', '2026-07-02'])
        self.assertAlmostEqual(summary['buckets'][0]['solar_self_consumed_kwh'], 6.0)
        self.assertAlmostEqual(summary['buckets'][1]['self_consumption_pct'], 100.0)
        self.assertIn('pv.roof', summary['by_source'])
        self.assertAlmostEqual(summary['by_source']['grid.main']['by_kind']['grid_import']['kwh'], 8.0)
        self.assertAlmostEqual(summary['by_source']['grid.main']['by_kind']['grid_export']['cost'], 0.4)

    def test_retention_pruning_and_validation(self) -> None:
        now = _utc_ts(2026, 8, 20, 0, 0)
        old_ts = now - 40 * 86400
        recent_ts = now - 5 * 86400

        self.store.record_metric('sensor.a', 'temp', 20.0, 'C', ts=old_ts)
        self.store.record_metric('sensor.a', 'temp', 22.0, 'C', ts=recent_ts)
        self.store.record_energy('pv.roof', 'solar', 8.0, 0.0, ts=old_ts)
        self.store.record_energy('pv.roof', 'solar', 9.0, 0.0, ts=recent_ts)

        pruned = self.store.prune_older_than(30, now=now)
        self.assertEqual(pruned['metrics_deleted'], 1)
        self.assertEqual(pruned['energy_deleted'], 1)

        rem = self.store.query_series('sensor.a', 'temp', old_ts - 10, now, bucket='day')
        self.assertEqual(len(rem), 1)
        self.assertAlmostEqual(rem[0]['avg'], 22.0)

        with self.assertRaises(TimeSeriesError):
            self.store.record_metric('sensor.a', 'temp', float('nan'))
        with self.assertRaises(TimeSeriesError):
            self.store.record_energy('grid', 'nuclear', 1.0)
        with self.assertRaises(TimeSeriesError):
            self.store.record_energy('grid', 'solar', -1.0)
        with self.assertRaises(TimeSeriesError):
            self.store.query_series('sensor.a', 'temp', 0, 100, bucket='decade')

    def test_thread_safe_concurrent_writes(self) -> None:
        base_ts = _utc_ts(2026, 9, 1, 10, 0)
        errors: list[Exception] = []

        def worker(idx: int) -> None:
            try:
                for i in range(25):
                    self.store.record_metric('sensor.concurrent', 'w', idx * 10 + i, 'W', ts=base_ts + i)
                    self.store.record_energy(f'src.{idx}', 'solar', 0.1, 0.0, ts=base_ts + i)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        series = self.store.query_series('sensor.concurrent', 'w', base_ts - 1, base_ts + 100, bucket='hour')
        self.assertEqual(series[0]['count'], 150)
        energy = self.store.energy_summary(base_ts - 1, base_ts + 100, bucket='hour')
        self.assertAlmostEqual(energy['totals_kwh']['solar'], 15.0)


if __name__ == '__main__':
    unittest.main()
