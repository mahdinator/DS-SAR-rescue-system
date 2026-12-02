## Raft with and without pre-vote and leader stickiness

**Question.** Do pre-vote and leader stickiness stop a station that only lost its link to the leader from disrupting it?

Scenario `scenarios/step4.yaml`, seeds 42, 43, 44, 45, 46, 47, 48, 49, 50, 51. Mean over seeds, range in brackets.

| Measure | standard Raft | pre-vote + stickiness |
|---|---|---|
| highest_term | 6.7 (5.0-12.0) | 2.2 (1.0-5.0) |
| leader_elections | 2.9 (2.0-5.0) | 2.0 (1.0-3.0) |
| Time without a leader (mission s) | 27 (2-102) | 53 (0-190) |
| longest_gap_without_leader_s | 25.8 (2.3-99.2) | 53 (0-190) |
| commit_timeouts | 0.0 | 0.0 |
| decisions_made_provisionally | 0.2 (0.0-1.0) | 0.4 (0.0-2.0) |
| Committed decisions overwritten | 0.0 | 0.0 |
| Victims confirmed | 17.4 (12.0-22.0) | 17.7 (14.0-20.0) |

![Raft with and without pre-vote and leader stickiness](chart.png)
