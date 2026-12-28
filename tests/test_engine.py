"""Перевірка ігрової логіки без запуску консолі."""

from pathlib import Path

import pytest

from boxway.engine import Game, Direction, GameState, Position, Target, Wall, InvalidLevel, Level, LevelError, load_levels

TEST_LEVEL = Path(__file__).parent / "levels" / "one_box.txt"
HEADER = "name: Test\nauthor: BoxWay\ndifficulty: 1/5\n---\n"


@pytest.fixture
def game() -> Game:
    """Нова незалежна партія для кожного тесту."""
    return Game(Level.from_file(TEST_LEVEL))


@pytest.mark.parametrize("direction, position, moved", [
    (Direction.LEFT, Position(1, 3), True),
    (Direction.RIGHT, Position(3, 3), True),
    (Direction.DOWN, Position(2, 3), False),
])
def test_player_move(game: Game, direction: Direction, position: Position, moved: bool) -> None:
    assert game.update(direction) is moved
    assert game.player.position == position
    assert game.moves == int(moved)


def test_wall_blocks_player(game: Game) -> None:
    position = game.player.position
    assert not game.update(Direction.DOWN)
    assert game.player.position == position
    assert game.moves == 0


def test_push_box_and_win(game: Game) -> None:
    assert game.update(Direction.UP)
    assert game.player.position == Position(2, 2)
    assert Position(2, 1) in game.boxes
    assert game.pushes == 1
    assert game.remaining_targets == 0
    assert game.state is GameState.WON
    assert not game.update(Direction.LEFT)


def test_level_fixture_complete() -> None:
    """Проходимо окремий файл рівня від старту до перемоги."""
    game = Game(Level.from_file(TEST_LEVEL))
    for direction in (Direction.LEFT, Direction.RIGHT, Direction.UP):
        assert game.update(direction)
    assert game.state is GameState.WON
    assert game.player.position == Position(2, 2)
    assert game.moves == 3
    assert game.pushes == 1


def test_unknown_key(game: Game) -> None:
    assert not game.update(None)
    assert game.moves == 0
    assert game.state is GameState.PLAYING


def test_pause(game: Game) -> None:
    assert game.update(Direction.LEFT)
    game.pause()
    paused_time = game.elapsed_time
    assert game.state is GameState.PAUSED
    assert not game.update(Direction.RIGHT)
    assert game.elapsed_time == paused_time
    game.resume()
    assert game.state is GameState.PLAYING
    assert game.update(Direction.RIGHT)


def test_field_sequence(game: Game) -> None:
    field = game.field
    assert len(field) == 35
    assert field[0] is field[Position(0, 0)]
    assert isinstance(field[-1], Wall)
    assert field[2:5] == list(field)[2:5]
    assert field[7:14] == list(field)[7:14]
    assert isinstance(field[Position(2, 1)], Target)
    assert list(field.iter_targets()) == [Position(2, 1)]
    with pytest.raises(IndexError):
        _ = field[len(field)]


def test_two_boxes_block_move(tmp_path: Path) -> None:
    path = tmp_path / "two_boxes.txt"
    with open(path, "w", encoding="utf-8") as file:
        file.write(HEADER + "#######\n# ..  #\n# @$$ #\n#     #\n#######\n")
    game = Game(Level.from_file(path))
    assert not game.update(Direction.RIGHT)
    assert game.moves == 0
    assert game.pushes == 0


def test_corner_loss(tmp_path: Path) -> None:
    path = tmp_path / "corner.txt"
    with open(path, "w", encoding="utf-8") as file:
        file.write(HEADER + "######\n# $@ #\n#    #\n# .  #\n######\n")
    game = Game(Level.from_file(path))
    assert game.update(Direction.LEFT)
    assert game.state is GameState.LOST
    assert game.finished


@pytest.mark.parametrize("map_text", [
    "#####\n#@? #\n#$. #\n#####\n",
    "#####\n#@ .#\n#   #\n#####\n",
    "#####\n#@@.#\n#$  #\n#####\n",
    "#####\n#@ .#\n#$  #\n### #\n",
    "#####\n#@ .#\n#$ #\n#####\n",
])
def test_invalid_level(tmp_path: Path, map_text: str) -> None:
    path = tmp_path / "invalid.txt"
    with open(path, "w", encoding="utf-8") as file:
        file.write(HEADER + map_text)
    with pytest.raises(LevelError) as error:
        Level.from_file(path)
    assert isinstance(error.value.__cause__, ValueError)
    assert isinstance(load_levels(tmp_path)[0], InvalidLevel)


def test_missing_level(tmp_path: Path) -> None:
    with pytest.raises(LevelError) as error:
        Level.from_file(tmp_path / "missing.txt")
    assert isinstance(error.value.__cause__, FileNotFoundError)
