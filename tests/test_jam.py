"""Radio-denial contingency and the lost-progress fix: link model, outbox, pool, detection, report."""
from sar.common.config import DEFAULTS, deep_merge
from sar.common.grid import Grid
from sar.common.messages import Coverage, Envelope
from sar.groundstation.planner import GridSectorPlanner
from sar.groundstation.pool import SectorPool
from sar.membership.detector import silent_together
from sar.messaging.outbox import Outbox
from sar.tools.report import progress_lost_cells
from sar.transport.faults import FaultSchedule
from sar.transport.linkmodel import LinkModel

ROLES = {"gs-1": "groundstation", "drone-1": "drone", "drone-2": "drone"}
BASE = (500.0, 10.0)
FULL_JAM = [{"t": 100, "jam": {"x": 500, "y": 500, "radius_m": 1500}}]


def model(faults=None, **jam):
    scenario = deep_merge(DEFAULTS, {"faults": faults or [], "radio": {"loss": 0.0}, "jam": jam})
    return LinkModel(scenario, ROLES, FaultSchedule(scenario["faults"]))


def env(src="drone-1", dst="gs-1", pos=BASE, kind="sighting", seq=1):
    return Envelope(src=src, seq=seq, kind=kind, body={}, dst=dst, pos=pos, ttl=3)


# -- link model: noise reading and the dock link ---------------------------------------


def test_noise_is_measured_only_inside_a_jam_and_only_while_it_lasts():
    m = model([{"t": 100, "duration": 50, "jam": {"x": 0, "y": 0, "radius_m": 200}}])
    assert m.noise_at((50, 50), 120)
    assert not m.noise_at((50, 50), 90)  # not started
    assert not m.noise_at((50, 50), 160)  # over
    assert not m.noise_at((500, 0), 120)  # outside: a quiet channel, not noise


def test_a_jam_blocks_the_radio_but_not_a_docked_drone():
    m = model(FULL_JAM)
    in_air = m.decide(env(pos=(500.0, 300.0)), 100, "gs-1", BASE, 200)
    assert not in_air.ok and in_air.reason == "jam"
    up = m.decide(env(pos=BASE), 100, "gs-1", BASE, 200)  # drone landed at base -> station
    assert up.ok and up.channel == "ground"
    down = m.decide(env(src="gs-1", dst="drone-1", pos=BASE, kind="assignment"), 100, "drone-1", BASE, 200)
    assert down.ok and down.channel == "ground"


def test_dock_link_can_be_switched_off_and_does_not_reach_other_drones():
    off = model(FULL_JAM, dock_link=False)
    assert not off.decide(env(pos=BASE), 100, "gs-1", BASE, 200).ok
    m = model(FULL_JAM)
    # A docked drone still uses the radio to talk to another drone: that is jammed.
    assert not m.decide(env(dst="drone-2", kind="telemetry"), 100, "drone-2", (500.0, 300.0), 200).ok


def test_the_dock_link_does_not_lift_an_isolation():
    m = model([{"t": 100, "isolate": ["drone-1"]}])
    assert m.decide(env(pos=BASE), 100, "gs-1", BASE, 200).reason == "isolate"


# -- outbox: upload everything at once on docking ---------------------------------------


def test_expedite_makes_everything_due_now_and_resets_backoff():
    box = Outbox(retry_s=1.0, max_s=8.0, limit=100)
    for seq in range(3):
        box.add(env(seq=seq), now=0.0)
    for t in (1.0, 3.0, 7.0):  # back-off has grown to 8 s
        box.due(t)
    assert box.due(7.5) == []
    assert box.expedite(7.5) == 3
    assert len(box.due(7.5)) == 3


def test_oldest_sighting_time_comes_from_the_queued_bodies():
    box = Outbox(retry_s=1.0, max_s=8.0, limit=100)
    assert box.oldest_body_value("sighting", "t") is None
    for seq, t in ((1, 300.0), (2, 120.0), (3, 450.0)):
        e = env(seq=seq)
        e.body = {"t": t}
        box.add(e, now=0.0)
    cov = env(seq=4, kind="coverage")
    cov.body = {"t": 5.0}  # other kinds do not count
    box.add(cov, now=0.0)
    assert box.oldest_body_value("sighting", "t") == 120.0
    assert box.count("sighting") == 3


# -- detection on the station side ---------------------------------------------------------


def test_drones_silent_together_point_at_the_radio_one_alone_does_not():
    assert silent_together({"drone-1": 10.0}, 3.0) == ["drone-1"]
    assert sorted(silent_together({"drone-1": 10.0, "drone-2": 11.5, "drone-3": 40.0}, 3.0)) == ["drone-1", "drone-2"]
    assert len(silent_together({"drone-1": 10.0, "drone-2": 20.0, "drone-3": 30.0}, 3.0)) == 1
    assert silent_together({}, 3.0) == []


# -- lost-progress fix: late progress and durable progress ---------------------------------


def make_pool():
    grid = Grid(20, 10, 20.0)
    terrain = [["a"] * 20 for _ in range(10)]
    sectors = GridSectorPlanner(10).plan(grid, terrain, {"a": {"poa": 1.0}}, (0.0, 0.0))
    return SectorPool(sectors, grid)


def test_late_progress_moves_a_waiting_job_forward_only():
    pool = make_pool()
    s = pool.request("d1", 0, 0)
    token = pool.lease_of(s.id)["token"]
    assert pool.apply_requeue(s.id, token, 12) == "requeued"  # lease expired: last heard cell 12
    assert pool.apply_progress(s.id, 90) == "advanced"  # the drone's own report arrives later
    assert pool.sectors[s.id].start == 90
    assert pool.apply_progress(s.id, 40) == "ignored"  # never moves back
    assert pool.sectors[s.id].start == 90


def test_late_progress_is_ignored_while_someone_holds_the_job():
    pool = make_pool()
    s = pool.request("d1", 0, 0)
    pool.apply_requeue(s.id, pool.lease_of(s.id)["token"], 0)
    assert pool.apply_assign(s.id, "d2")
    assert pool.apply_progress(s.id, 50) == "ignored"
    assert pool.sectors[s.id].start == 0


def test_late_progress_to_the_end_finishes_the_job():
    pool = make_pool()
    s = pool.request("d1", 0, 0)
    pool.apply_requeue(s.id, pool.lease_of(s.id)["token"], 3)
    assert pool.apply_progress(s.id, len(s.path()) + 5) == "done"
    assert s.id in pool.done and s.id not in pool.waiting


def test_coverage_still_decodes_without_job_progress():
    c = Coverage(drone="drone-1", passes=[[1, 2, "search"]])
    assert c.sector is None and c.progress == 0


def test_report_counts_searched_cells_that_are_thrown_away():
    events = [
        {"t": 10, "ev": "sector_assigned", "sector": 4, "token": 9, "start": 0},
        {"t": 20, "ev": "bingo", "sector": 4, "token": 9, "next_cell": 90},
        {"t": 30, "ev": "sector_assigned", "sector": 4, "token": 9, "start": 0},  # replayed old assignment
        {"t": 40, "ev": "sector_assigned", "sector": 4, "token": 12, "start": 12},
    ]
    assert progress_lost_cells(events) == 78
    events[-1]["start"] = 90
    assert progress_lost_cells(events) == 0
