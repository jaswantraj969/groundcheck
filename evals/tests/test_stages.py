import json
from pathlib import Path

import pytest

from evals.stages import StageError, StageWriter, check_split, read_rows, seal, sealed_rows


def test_resume_continues_and_never_redoes(tmp_path: Path) -> None:
    path = tmp_path / "s.jsonl"
    order = ["q1", "q2", "q3"]
    w = StageWriter(path, order)
    w.append({"qid": "q1", "x": 1})
    again = StageWriter(path, order)
    assert again.remaining == ["q2", "q3"]
    again.append({"qid": "q2", "x": 2})
    with pytest.raises(StageError):
        again.append({"qid": "q9"})  # skipping is refused
    assert [r["qid"] for r in read_rows(path)] == ["q1", "q2"]


def test_partial_last_line_is_dropped(tmp_path: Path) -> None:
    path = tmp_path / "s.jsonl"
    path.write_text(json.dumps({"qid": "q1"}) + "\n" + '{"qid": "q2", "x"', encoding="utf-8")
    w = StageWriter(path, ["q1", "q2"])
    assert w.remaining == ["q2"]
    assert path.read_text(encoding="utf-8").endswith("\n")


def test_rows_must_be_a_prefix_of_the_order(tmp_path: Path) -> None:
    path = tmp_path / "s.jsonl"
    path.write_text(json.dumps({"qid": "q2"}) + "\n", encoding="utf-8")
    with pytest.raises(StageError):
        StageWriter(path, ["q1", "q2"])


def test_seal_and_tamper_detection(tmp_path: Path) -> None:
    path = tmp_path / "s.jsonl"
    w = StageWriter(path, ["q1", "q2"])
    with pytest.raises(StageError):
        seal(path, 1)  # nothing written yet
    w.append({"qid": "q1"})
    seal(path, 1)
    assert len(sealed_rows(path, 1)) == 1
    path.write_text(path.read_text() + json.dumps({"qid": "q2"}) + "\n")
    with pytest.raises(Exception):  # noqa: B017 - IntegrityError from the done-marker
        sealed_rows(path, 1)


def test_test_split_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    check_split("calibration")
    check_split("ragtruth-cal")
    monkeypatch.delenv("GROUNDCHECK_FINAL_TEST_READ", raising=False)
    with pytest.raises(StageError):
        check_split("test")
    with pytest.raises(StageError):
        check_split("ragtruth-test")
    with pytest.raises(StageError):
        check_split("train")


def test_extending_a_sealed_file_removes_its_marker(tmp_path: Path) -> None:
    from groundcheck.runtime.atomic import marker_path

    path = tmp_path / "s.jsonl"
    w = StageWriter(path, ["q1", "q2"])
    w.append({"qid": "q1"})
    seal(path, 1)
    assert marker_path(path).exists()
    StageWriter(path, ["q1", "q2"]).append({"qid": "q2"})
    assert not marker_path(path).exists()
    seal(path, 2)
    assert len(sealed_rows(path, 2)) == 2
