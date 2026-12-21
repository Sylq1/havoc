"""Scream / loudness-spike detector."""

from __future__ import annotations

from havoc.triggers import ScreamDetector

DT = 0.005  # 5 ms blocks


def run_levels(det: ScreamDetector, levels, start_t: float = 0.0):
    """Feed (level_db or None-for-silence) blocks; returns list of fire times."""
    fires = []
    t = start_t
    for lvl in levels:
        t += DT
        if det.update(lvl, t, DT):
            fires.append(t)
    return fires, t


class TestScreamDetector:
    def test_requires_hold_time(self):
        det = ScreamDetector(threshold_db=-6.0, hold_ms=120.0, cooldown_s=2.0)
        # 100 ms above threshold: not long enough (hold = 120 ms).
        fires, _ = run_levels(det, [-3.0] * 20)
        assert fires == []
        # Another 20 ms pushes it past the hold time -> fires once.
        fires, _ = run_levels(det, [-3.0] * 6, start_t=20 * DT)
        assert len(fires) == 1

    def test_level_below_threshold_never_fires(self):
        det = ScreamDetector(threshold_db=-6.0, hold_ms=50.0)
        fires, _ = run_levels(det, [-7.0] * 200)
        assert fires == []

    def test_short_spike_does_not_fire(self):
        det = ScreamDetector(threshold_db=-6.0, hold_ms=120.0)
        levels = [-3.0] * 10 + [-20.0] + [-3.0] * 10 + [-20.0] * 50
        fires, _ = run_levels(det, levels)
        assert fires == []

    def test_cooldown_blocks_second_scream(self):
        det = ScreamDetector(threshold_db=-6.0, hold_ms=50.0, cooldown_s=2.0, hysteresis_db=6.0)
        levels = [-3.0] * 40 + [-15.0] * 30 + [-3.0] * 40
        fires, _ = run_levels(det, levels)
        assert len(fires) == 1
        # After the cooldown a new scream fires again.
        t_end = len(levels) * DT
        fires2, _ = run_levels(det, [-15.0] * 20 + [-3.0] * 40, start_t=t_end + 2.0)
        assert len(fires2) == 1

    def test_hysteresis_prevents_chatter(self):
        det = ScreamDetector(threshold_db=-6.0, hold_ms=50.0, cooldown_s=0.0, hysteresis_db=6.0)
        # Level dips only slightly (to -9, above threshold - hysteresis = -12): stays disarmed.
        levels = [-3.0] * 30 + [-9.0] * 5 + [-3.0] * 30
        fires, _ = run_levels(det, levels)
        assert len(fires) == 1
        # A real drop below -12 re-arms the detector: with zero cooldown the next
        # sustained scream fires again, with a cooldown it is swallowed.
        levels2 = [-3.0] * 30 + [-20.0] * 5 + [-3.0] * 30
        det2 = ScreamDetector(threshold_db=-6.0, hold_ms=50.0, cooldown_s=0.0, hysteresis_db=6.0)
        fires2, _ = run_levels(det2, levels2)
        assert len(fires2) == 2
        det3 = ScreamDetector(threshold_db=-6.0, hold_ms=50.0, cooldown_s=10.0, hysteresis_db=6.0)
        fires3, _ = run_levels(det3, levels2)
        assert len(fires3) == 1

    def test_disabled_never_fires(self):
        det = ScreamDetector(enabled=False)
        fires, _ = run_levels(det, [0.0] * 100)
        assert fires == []

    def test_custom_threshold(self):
        det = ScreamDetector(threshold_db=-12.0, hold_ms=40.0)
        fires, _ = run_levels(det, [-10.0] * 30)
        assert len(fires) == 1
        det2 = ScreamDetector(threshold_db=-6.0, hold_ms=40.0)
        fires2, _ = run_levels(det2, [-10.0] * 30)
        assert fires2 == []

    def test_reset_rearms(self):
        det = ScreamDetector(threshold_db=-6.0, hold_ms=40.0, cooldown_s=10.0)
        fires, _ = run_levels(det, [-3.0] * 30)
        assert len(fires) == 1
        det.reset()
        fires2, _ = run_levels(det, [-3.0] * 30)
        assert len(fires2) == 1
