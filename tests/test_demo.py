"""The demo must catch every bad row, on a folder with no trailing newline too."""

from src.demo import BAD_ROWS, run_demo

from .conftest import CONDITION, MEDICATION, OBSERVATION, people


def test_demo_passes_and_leaves_the_source_alone(load, tmp_path, capsys):
    ids = [f"p{n}" for n in range(30)]
    load(  # only the first 15 have a high HbA1c, so the rest could change the answer
        patients=people(30),
        conditions=[CONDITION | {"PATIENT": i} for i in ids],
        medications=[MEDICATION | {"PATIENT": i} for i in ids],
        observations=[OBSERVATION | {"PATIENT": i} for i in ids[:15]],
    )
    source = tmp_path / "observations.csv"
    source.write_bytes(source.read_bytes().rstrip(b"\r\n"))
    original = source.read_bytes()

    folder = tmp_path / "demo"
    folder.mkdir()
    assert run_demo(tmp_path, folder)

    shown = capsys.readouterr().out
    assert shown.count("  ok  ") == len(BAD_ROWS)
    # The question three times, and its 5.8 variant, which here finds the same people.
    assert shown.count("15 patients") == 4
    assert source.read_bytes() == original
