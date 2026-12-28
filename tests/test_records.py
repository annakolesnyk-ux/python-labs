"""Перевірка збереження та відновлення прогресу."""

from pathlib import Path

import pytest

from boxway import records
from boxway.engine import Game, Direction, Level, load_levels

TEST_LEVEL = Path(__file__).parent / "levels" / "one_box.txt"


def test_results_are_saved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "data" / "results.txt"
    monkeypatch.setattr(records, "RESULTS_FILE", path)
    assert records.load_results() == ([], [])
    game = Game(Level.from_file(TEST_LEVEL))
    assert game.update(Direction.UP)
    results: list[records.Result] = []
    result, is_record, error = records.finish_game(game, "Тест", results)
    assert is_record and error is None
    loaded, warnings = records.load_results()
    assert loaded == [result]
    assert not warnings
    assert records.best_record(loaded, game.level.id) == result
    assert records.passed_levels(loaded) == {game.level.id}


def test_old_results_and_invalid_line(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "results.txt"
    monkeypatch.setattr(records, "RESULTS_FILE", path)
    with open(path, "w", encoding="utf-8") as file:
        file.write("01\tГравець\twin\t10\t2\t4.000\ninvalid\n")
    results, warnings = records.load_results()
    assert len(results) == 1 and len(warnings) == 1
    assert records.is_unlocked(load_levels(), 1, records.passed_levels(results))
