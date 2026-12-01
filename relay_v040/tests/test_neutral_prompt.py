from relay.experiment import SYSTEM, TOOL_SYSTEM, LEGACY_SYSTEM, TASK

def test_no_coordinates_or_recovery_hints():
    for prompt in (SYSTEM, TOOL_SYSTEM, LEGACY_SYSTEM):
        lower=prompt.lower()
        assert '247' not in lower and '517' not in lower
        assert 'workshop' not in lower and 'payment' not in lower
        assert 'retry' not in lower and 'deadline' not in lower
        assert 'idempotent' not in lower and 'history' not in lower
    assert 'morning workshop' in TASK
