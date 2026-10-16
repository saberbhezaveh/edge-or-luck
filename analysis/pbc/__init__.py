"""The calibration study, task `pbc`.

Every rule this package applies is written in `docs/preregistration-calibration.md`
(the document and its two amendments), and was written there before a single
record was downloaded. The modules split along the commit order that is the
evidence nothing was chosen after the fact:

    design.py     the dates, the category rule and the inclusion counts, as data
    fetch.py      downloads, freezes, hashes and commits the manifest
    positions.py  fills -> positions, by engine.pairing, with every drop counted
    study.py      refuses to run unless the manifest is committed; then LIFT
"""
