import json
from pathlib import Path
from relay.matched import make_plan, metrics


def test_pair_counterbalances():
    p=make_plan('pilot',repeats=2,include_baseline=False)
    assert [(x['rep'],x['scenario']) for x in p]==[
        (1,'journey_success'),(1,'journey_failure'),
        (2,'journey_failure'),(2,'journey_success')]


def test_qualification_contains_matching_pair_and_baseline():
    p=make_plan('qualify')
    assert {c['scenario'] for c in p}=={'fresh','journey_success','journey_failure'}


def test_missing_artifacts_not_classified_as_model_failure(tmp_path):
    assert metrics(tmp_path)['record_status']=='incomplete_artifacts'
