import fcntl
from pathlib import Path

import pytest


@pytest.fixture
def slots(*, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    monkeypatch.setenv("HOME", str(tmp_path))
    directory = tmp_path / ".unix-utils-pytest-slots"
    directory.mkdir()
    return directory


def test_inherited_workers_exclusively_lock_each_claimed_slot_until_close(slots):
    from machine.machine_capacity import inherited_slots

    with (slots / "0").open("a") as first, (slots / "12").open("a") as last:
        claims = f"12:{last.fileno()},0:{first.fileno()}"
        assert inherited_slots(claims) == (last.fileno(), first.fileno())
        for path in (slots / "0", slots / "12"):
            with path.open("a") as contender, pytest.raises(BlockingIOError):
                fcntl.flock(contender, fcntl.LOCK_SH | fcntl.LOCK_NB)

    for path in (slots / "0", slots / "12"):
        with path.open("a") as contender:
            fcntl.flock(contender, fcntl.LOCK_EX | fcntl.LOCK_NB)


@pytest.mark.parametrize("claim", [
    pytest.param("01:{fd}", id="leading-zero"),
    pytest.param("1", id="missing-descriptor"),
    pytest.param("1:invalid", id="non-numeric-descriptor"),
    pytest.param("1:{fd},1:{fd}", id="repeated-slot"),
])
def test_rejects_malformed_or_duplicate_worker_claims(*, slots, claim):
    from machine.machine_capacity import inherited_slots

    with (slots / "1").open("a") as slot, pytest.raises(ValueError):
        inherited_slots(claim.format(fd=slot.fileno()))


def test_rejects_standard_error_before_checking_slot_ownership(slots):
    from machine.machine_capacity import inherited_slots

    with pytest.raises(ValueError, match="distinct pytest slot descriptors"):
        inherited_slots("1:2")


def test_rejects_a_descriptor_for_another_worker_slot(slots):
    from machine.machine_capacity import inherited_slots

    (slots / "0").touch()
    with (slots / "1").open("a") as other, pytest.raises(ValueError, match="slot 0"):
        inherited_slots(f"0:{other.fileno()}")
