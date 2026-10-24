"""The right to one report: minted on the server, kept as a fingerprint.

`p6c1`. The gate exists before the seller does, so that Stripe -- when it
arrives -- calls `mint` and nothing else, and so that nothing a browser can
compute is worth a report.
"""
import json

import pytest

from server.tokens import (BYTES, FREE, RESERVED, SETTLED, AlreadyUsed,
                           NoSuchToken, Tokens)

NUMBER = "2026-AAAA-BBBB-CCCC"


def test_a_token_is_long_and_from_the_systems_own_randomness(tmp_path):
    """It is pasted by software and never typed by a person, so it is long
    rather than readable -- the opposite of a report number."""
    tokens = Tokens(tmp_path)
    one, two = tokens.mint(), tokens.mint()
    assert one != two
    assert len(one) >= BYTES, one
    assert tokens.state(one)["state"] == FREE


def test_the_token_itself_is_not_written_anywhere(tmp_path):
    """Stored the way a password is. Our store, leaked whole, hands nobody a
    report."""
    tokens = Tokens(tmp_path)
    token = tokens.mint("sold to somebody")
    written = "".join(path.read_text(encoding="utf-8")
                      for path in tmp_path.rglob("*") if path.is_file())
    assert token not in written
    assert "sold to somebody" in written, "the note is ours and is kept"


def test_something_nobody_minted_is_not_a_token(tmp_path):
    tokens = Tokens(tmp_path)
    for made_up in ("", "a token I made up", "../../etc/passwd", "0" * 43):
        with pytest.raises(NoSuchToken):
            tokens.state(made_up)


def test_a_token_goes_free_then_reserved_then_settled(tmp_path):
    tokens = Tokens(tmp_path)
    token = tokens.mint()
    tokens.reserve(token)
    assert tokens.state(token)["state"] == RESERVED
    tokens.settle(token, NUMBER)
    held = tokens.state(token)
    assert held["state"] == SETTLED and held["number"] == NUMBER


def test_one_token_is_one_report(tmp_path):
    tokens = Tokens(tmp_path)
    token = tokens.mint()
    tokens.reserve(token)
    tokens.settle(token, NUMBER)
    with pytest.raises(AlreadyUsed) as spent:
        tokens.reserve(token)
    assert NUMBER in str(spent.value), "and it says which report it bought"


def test_a_token_being_used_right_now_cannot_be_used_again(tmp_path):
    tokens = Tokens(tmp_path)
    token = tokens.mint()
    tokens.reserve(token)
    with pytest.raises(AlreadyUsed):
        tokens.reserve(token)


def test_a_released_token_is_as_good_as_new(tmp_path):
    """A record we refused was not a report they received."""
    tokens = Tokens(tmp_path)
    token = tokens.mint()
    tokens.reserve(token)
    tokens.release(token)
    assert tokens.state(token)["state"] == FREE
    tokens.reserve(token)
    tokens.settle(token, NUMBER)


def test_a_settled_token_is_never_released_back(tmp_path):
    """Releasing after the report was issued would hand out a second one."""
    tokens = Tokens(tmp_path)
    token = tokens.mint()
    tokens.reserve(token)
    tokens.settle(token, NUMBER)
    tokens.release(token)
    assert tokens.state(token)["state"] == SETTLED
    with pytest.raises(AlreadyUsed):
        tokens.reserve(token)


def test_two_tokens_with_the_same_note_are_two_tokens(tmp_path):
    tokens = Tokens(tmp_path)
    one, two = tokens.mint("order 1"), tokens.mint("order 1")
    tokens.reserve(one)
    assert tokens.state(two)["state"] == FREE
