"""Give the Traders found before profiles existed their first profile.

Run by the workflow `watch-refill` (by hand) and, harmlessly, by every run
that follows a list: a Trader that already has a profile is left alone. The
address is opened in memory with the key, used to read the public history, and
never printed or kept anywhere but where it already was, sealed.
"""
import os
import sys

from analysis.directory import traders


def main(argv=None) -> int:
    key = traders.key_from(os.environ)
    private = traders.private_dir(os.environ)
    if not key or private is None:
        print("no key or no private folder: nobody was filled")
        return 0
    for venue in traders.VENUES.values():
        held = traders.load(private=private, venue=venue)
        if not held:
            continue
        got = traders.refill(held, key, venue=venue)
        print("{}: {} lacked a profile, {} filled, {} with trouble, {} no "
              "longer pass on a second reading".format(
                  venue.source, got["missing"], got["filled"], got["trouble"],
                  got["not_passing_now"]))
        if got["filled"]:
            traders.save(held, private=private, venue=venue)
    return 0


if __name__ == "__main__":
    sys.exit(main())
