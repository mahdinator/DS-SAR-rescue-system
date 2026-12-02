"""Step 8: experiment runner helpers (no missions are run here)."""
from sar.tools.experiments import EXPERIMENTS, describe, found_curves, plan


def test_every_experiment_plans_one_run_per_variant_and_seed_with_the_same_mission_length():
    jobs = plan(list(EXPERIMENTS), [1, 2], speed=50)
    assert len(jobs) == 2 * sum(len(e["variants"]) for e in EXPERIMENTS.values())
    step5 = [j for j in jobs if j["exp"] == "tasking"][0]
    assert step5["sets"]["speedup"] == 50 and step5["sets"]["duration_s"] == 100.0  # 200 s at x25 = 5000 mission s
    assert len({j["dir"] for j in jobs}) == len(jobs)  # every run has its own folder


def test_describe_gives_mean_and_range():
    assert describe([1.0, 2.0, 3.0]) == "2.0 (1.0-3.0)"
    assert describe([5, 5]) == "5.0"
    assert describe([None]) == "-"


def test_found_curve_counts_each_victim_once_at_its_first_detection():
    ev = [{"ev": "detection", "t": 30, "drone": "d", "req": 1, "det": 0, "truth": "v1"},
          {"ev": "detection", "t": 200, "drone": "d", "req": 2, "det": 0, "truth": "v1"},
          {"ev": "detection", "t": 300, "drone": "d", "req": 3, "det": 0, "truth": "d4"},
          {"ev": "detection", "t": 250, "drone": "d", "req": 4, "det": 0, "truth": "v2"}]
    minutes, det, conf = found_curves(ev, step_min=2)
    assert minutes == [0, 2, 4] and det == [0, 1, 1] and conf == [0, 0, 0]  # v2 at 250 s is after minute 4


def test_fleet_runs_on_its_own_slower_clock_with_the_same_mission_length():
    jobs = plan(["fleet"], [1], speed=50)
    assert {j["sets"]["drones.count"] for j in jobs} == {2, 4, 8, 12}
    assert all(j["sets"]["speedup"] == 25 and j["sets"]["duration_s"] == 200.0 for j in jobs)  # 5000 mission s
    assert all(j["sets"]["faults"] == [] for j in jobs)


def test_load_metrics_give_rates_per_real_second_and_the_worst_lag():
    from sar.tools.report import load_metrics
    ev = [{"ev": "node_stats", "t": 100, "node": "gs-1", "uptime_real_s": 10, "wire_in": 500, "wire_in_bytes": 100_000,
           "wire_out": 100, "cpu_s": 1.0, "lag_ms_max": 3.0},
          {"ev": "node_stats", "t": 300, "node": "gs-1", "uptime_real_s": 20, "wire_in": 1000, "wire_in_bytes": 200_000,
           "wire_out": 200, "cpu_s": 2.0, "lag_ms_max": 40.0},
          {"ev": "node_stats", "t": 300, "node": "drone-1", "uptime_real_s": 20, "wire_in": 400, "wire_in_bytes": 0,
           "wire_out": 100, "cpu_s": 1.0, "lag_ms_max": 1.0}]
    m = load_metrics(ev)
    assert m["station_msgs_in_per_s"] == 50.0 and m["station_kb_in_per_s"] == 10.0
    assert m["station_cpu_pct"] == 10.0 and m["station_loop_lag_ms_max"] == 40.0
    assert m["drone_msgs_in_per_s"] == 20.0
    assert m["msgs_sent_per_s_all_nodes"] == 15.0 and m["cpu_cores_used_all_nodes"] == 0.15


def test_lease_metrics_split_lost_drones_from_live_ones():
    from sar.tools.report import planning_metrics
    ev = [{"ev": "node_killed", "t": 400, "target": "drone-3"},
          {"ev": "lease_expired", "t": 1000, "drone": "drone-3", "sector": 5},
          {"ev": "sector_assigned", "t": 1030, "sector": 5, "drone": "drone-1"},
          {"ev": "lease_expired", "t": 2000, "drone": "drone-2", "sector": 7}]  # drone-2 was alive
    m = planning_metrics(ev, 25)
    assert m["lost_job_wait_s"] == 600.0 and m["lost_job_reassigned_after_s"] == 630.0
    assert m["leases_expired_while_alive"] == 1
