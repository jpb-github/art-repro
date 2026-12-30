"""A worker that OpenCascade takes down (an access violation, which no try catches) costs one setting of one element, not the
print files (f19_lighting.survive)."""
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("cadquery")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "generators" / "FramedArt" / "skills" / "framed-art-generator" / "scripts"))

from f19_lighting import CRASHED, survive  # noqa: E402


def job(deadly, banned, trying):
    """Tries "a", "b", "c" and dies on those in `deadly`; "start" dies before any of them."""
    if "start" in deadly:
        os._exit(1)
    for attempt in ("a", "b", "c"):
        if attempt in banned:
            continue
        trying(attempt)
        if attempt in deadly:
            os._exit(1)
        return "ok", attempt
    return "out", CRASHED


def test_a_crashed_setting_is_skipped_and_the_others_are_not_disturbed():
    jobs = [("a",), (), ("a", "b"), ("a", "b", "c"), ("start",), ()]
    assert survive(job, jobs, 2, ("out", "gave up")) == [("ok", "b"), ("ok", "a"), ("ok", "c"), ("out", CRASHED),
                                                         ("out", "gave up"), ("ok", "a")]


def test_nothing_to_do():
    assert survive(job, [], 4, None) == []
