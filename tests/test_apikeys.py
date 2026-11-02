"""Keys: an identity with a quota. The three token rules, plus revocation.

`server/tokens.py` has its own tests for the right to one report. These are the
things a key has that a token does not: it survives being used, it can be
stopped while it still works, and it counts records inside a window.
"""
import pytest

from server import apikeys
from server.apikeys import (Keys, MOST_RECORDS_PER_WINDOW, NoSuchKey,
                            OverTheLimit, Revoked, WINDOW_SECONDS, fingerprint)


@pytest.fixture
def keys(tmp_path):
    return Keys(tmp_path / "keys")


def test_a_key_we_never_minted_is_not_a_key(keys):
    with pytest.raises(NoSuchKey):
        keys.spend("invented", 1)


def test_the_key_itself_is_not_on_disk_only_its_fingerprint(keys, tmp_path):
    key = keys.mint("a firm")
    written = list((tmp_path / "keys").glob("*.json"))
    assert [path.stem for path in written] == [fingerprint(key)]
    assert key not in written[0].read_text("utf-8")


def test_a_key_can_be_stopped_without_being_handed_back(keys):
    """Which is the normal case, because we never had it. A support request
    says "the key ending in ..." and the fingerprint is what we hold."""
    key = keys.mint("a firm")
    keys.revoke_fingerprint(fingerprint(key))
    with pytest.raises(Revoked):
        keys.spend(key, 1)


def test_a_key_survives_being_used_which_is_the_whole_difference(keys):
    key = keys.mint("a firm")
    for _ in range(3):
        keys.spend(key, 1)
    assert keys.state(key)["records_measured"] == 3
    assert keys.state(key)["calls"] == 3


def test_the_window_counts_records_and_the_refusal_carries_the_numbers(keys,
                                                                      monkeypatch):
    monkeypatch.setattr(apikeys, "MOST_RECORDS_PER_WINDOW", 10)
    key = keys.mint("a firm")
    keys.spend(key, 7)
    with pytest.raises(OverTheLimit) as over:
        keys.spend(key, 5)
    assert over.value.asked == 5 and over.value.left == 3
    assert over.value.seconds >= 1
    assert keys.state(key)["records_in_window"] == 7, "a refusal is not a purchase"


def test_two_keys_do_not_share_a_window(keys, monkeypatch):
    monkeypatch.setattr(apikeys, "MOST_RECORDS_PER_WINDOW", 2)
    one, two = keys.mint("one"), keys.mint("two")
    keys.spend(one, 2)
    keys.spend(two, 2)                      # its own allowance, not the other's
    with pytest.raises(OverTheLimit):
        keys.spend(two, 1)


def test_the_window_is_fixed_and_starts_again(keys, monkeypatch):
    monkeypatch.setattr(apikeys, "MOST_RECORDS_PER_WINDOW", 2)
    clock = [500.0]
    keys.now = lambda: clock[0]
    key = keys.mint("a firm")
    keys.spend(key, 2)
    with pytest.raises(OverTheLimit):
        keys.spend(key, 1)
    clock[0] += WINDOW_SECONDS
    keys.spend(key, 2)
    assert keys.state(key)["records_measured"] == 4


def test_the_published_allowance_is_the_one_that_is_enforced():
    """A number in the docs that the code does not use is worse than no number."""
    assert MOST_RECORDS_PER_WINDOW == 2_000
    assert WINDOW_SECONDS == 60
