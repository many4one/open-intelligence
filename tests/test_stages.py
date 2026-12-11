"""The stages of the suite (``tests/conftest.py``): the list of heavy files names files that exist, and the
marker ``schwer`` is on exactly the tests of these files."""

from pathlib import Path

import conftest


def test_every_heavy_file_is_a_test_file():
    here = Path(__file__).parent
    assert sorted(name for name in conftest.HEAVY if not (here / f"{name}.py").is_file()) == []


def test_this_file_belongs_to_the_quick_stage(request):
    assert Path(__file__).stem not in conftest.HEAVY and request.node.get_closest_marker("schwer") is None
