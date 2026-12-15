"""Reading COROS's daily figures (plan.md M28, COROS step 3a). COROS documents no example
answer, so these are the shapes it might take: lines of text, a table, JSON. Made-up figures."""

from __future__ import annotations

import json
from datetime import date

from app.sources import coros_fitness as cf

TODAY = date(2026, 12, 15)


def test_fitness_as_lines_of_text():
    found = cf.fitness("Fitness assessment\n- VO2max: 52.4 ml/kg/min\n- Running Level: 78.5\n"
                       "- Threshold Pace: 4:20/km\n- Race predictor: 5K 21:45, 10K 45:10\n"
                       "- Half Marathon: 1:39:58\n- Marathon: 3:29:40")
    assert found["vo2max"] == 52.4 and found["level"] == 78.5
    assert found["threshold_s_per_km"] == 260
    assert found["predictions"] == {"5k": 1305, "10k": 2710, "half": 5998, "marathon": 12580}


def test_fitness_as_json_with_a_pace_a_mile_and_a_comma():
    answer = json.dumps({"vo2Max": "51,0", "thresholdPace": "7:00 /mi",
                         "predictions": [{"race": "Half-Marathon", "time": "1:45:00"},
                                         {"race": "Marathon", "time": "3:40:00"}]})
    found = cf.fitness(answer)
    assert found["vo2max"] == 51.0 and found["threshold_s_per_km"] == 261
    assert found["predictions"] == {"half": 6300, "marathon": 13200}


def test_fitness_with_nothing_readable():
    found = cf.fitness("No fitness assessment is available yet. Wear your watch on runs.")
    assert found == {"vo2max": None, "level": None, "threshold_s_per_km": None, "predictions": {}}


def test_resting_heart_rate_by_day():
    text = "Resting heart rate, last 7 days:\n2026-12-13: 49 bpm\n2026-12-14 47 bpm\n20261215 48bpm"
    assert cf.resting(text, TODAY) == {"2026-12-13": 49, "2026-12-14": 47, "2026-12-15": 48}
    answer = json.dumps([{"date": "2026-12-14", "restingHeartRate": 47}])
    assert cf.resting(answer, TODAY) == {"2026-12-14": 47}
    assert cf.resting("Today's resting heart rate is 46 bpm.", TODAY) == {"2026-12-15": 46}
    assert cf.resting("No resting heart rate recorded.", TODAY) == {}


def test_kept_by_day_and_the_newest_of_each(store):
    cf.keep(store, date(2026, 12, 13), cf.fitness("VO2max: 51"), {"2026-12-13": 49})
    cf.keep(store, TODAY, cf.fitness("Threshold pace: 4:20/km"),
            {"2026-12-14": 47, "2026-12-15": 48})
    newest = cf.latest(store, TODAY)
    assert newest["vo2max"] == 51 and newest["threshold_s_per_km"] == 260
    assert newest["resting_hr"] == 48 and newest["day"] == "2026-12-15"
    # Nothing found leaves a day as it was.
    cf.keep(store, TODAY, cf.fitness(""), {})
    assert cf.latest(store, TODAY)["threshold_s_per_km"] == 260
    assert [d["day"] for d in cf.days(store, date(2026, 12, 14))] == ["2026-12-14", "2026-12-15"]


def test_the_log_gets_the_shape_only():
    assert cf.masked("VO2max: 52.4\n  Half: 1:39:58") == "VO#max: ##.# Half: #:##:##"
