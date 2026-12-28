"""Рушій BoxWay: клітинки, сутності, рівні та правила гри."""

from __future__ import annotations

import logging
import time
from enum import Enum
from functools import wraps
from pathlib import Path
from typing import Callable, Iterator, TypedDict, overload

BASE_DIR = Path(__file__).resolve().parent.parent
LEVELS_DIR = BASE_DIR / "levels"
logger = logging.getLogger(__name__)

WALL = "#"
FLOOR = " "
TARGET = "."
PLAYER = "@"
BOX = "$"
PLAYER_ON_TARGET = "+"
BOX_ON_TARGET = "*"
MIN_MAP_SIZE = 3
METADATA_SEPARATOR = "---"

class CellProperties(TypedDict):
    name: str
    passable: bool
    terrain: str
    entity: str | None


# Словник із ЛБ2: символ -> дані для завантаження та відображення.
CELL_PROPERTIES: dict[str, CellProperties] = {
    WALL: {"name": "Стіна", "passable": False, "terrain": WALL, "entity": None},
    FLOOR: {"name": "Підлога", "passable": True, "terrain": FLOOR, "entity": None},
    TARGET: {"name": "Ціль", "passable": True, "terrain": TARGET, "entity": None},
    PLAYER: {"name": "Гравець", "passable": True, "terrain": FLOOR, "entity": "player"},
    BOX: {"name": "Ящик", "passable": False, "terrain": FLOOR, "entity": "box"},
    PLAYER_ON_TARGET: {
        "name": "Гравець на цілі", "passable": True, "terrain": TARGET, "entity": "player"
    },
    BOX_ON_TARGET: {
        "name": "Ящик на цілі", "passable": False, "terrain": TARGET, "entity": "box"
    },
}


# Напрямки, стани та координати

class Direction(Enum):
    """Чотири напрямки руху; значення — кортежі (dx, dy)."""

    UP = (0, -1)
    LEFT = (-1, 0)
    DOWN = (0, 1)
    RIGHT = (1, 0)


class GameState(Enum):
    """Можливі стани поточної партії."""

    PLAYING = "playing"
    PAUSED = "paused"
    WON = "win"
    LOST = "loss"


class Position:
    """Координата клітинки з двох цілих чисел.

    Координати зберігаються кортежем, а зміщення повертає новий об'єкт.
    """

    def __init__(self, x: int, y: int) -> None:
        self.__coordinates = (x, y)

    @property
    def x(self) -> int:
        """Повертає горизонтальну координату."""
        return self.__coordinates[0]

    @property
    def y(self) -> int:
        """Повертає вертикальну координату."""
        return self.__coordinates[1]

    def shifted(self, direction: Direction) -> Position:
        """Повертає нову позицію після зміщення в заданому напрямку."""
        x, y = self.__coordinates
        dx, dy = direction.value
        return Position(x + dx, y + dy)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Position):
            return NotImplemented
        return self.__coordinates == other.__coordinates

    def __hash__(self) -> int:
        return hash(self.__coordinates)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Position):
            return NotImplemented
        # Сортування позицій у порядку рядків мапи.
        return (self.y, self.x) < (other.y, other.x)

    def __repr__(self) -> str:
        return f"Position({self.x}, {self.y})"


# Рухомі сутності та клітинки

class Entity:
    """Базова рухома сутність: позиція та стан перебування на цілі."""

    symbol = FLOOR
    target_symbol = TARGET

    def __init__(self, position: Position) -> None:
        self.position = position
        self.on_target = False

    @property
    def display_symbol(self) -> str:
        """Повертає символ сутності з урахуванням цільової клітинки."""
        return self.target_symbol if self.on_target else self.symbol

    def __str__(self) -> str:
        return self.display_symbol


class Player(Entity):
    """Гравець, яким керує користувач."""

    symbol = PLAYER
    target_symbol = PLAYER_ON_TARGET


class Box(Entity):
    """Ящик, який може штовхати гравець."""

    symbol = BOX
    target_symbol = BOX_ON_TARGET


class Cell:
    """Базова клітинка поля, що визначає прохідність та реакцію на вхід."""

    symbol = FLOOR
    is_target = False

    def __init__(self, position: Position) -> None:
        self.position = position

    @property
    def passable(self) -> bool:
        """Повертає прохідність клітинки за словником властивостей."""
        return CELL_PROPERTIES[self.symbol]["passable"]

    def on_enter(self, entity: Entity) -> bool:
        """Переміщує сутність на прохідну клітинку й прибирає ознаку цілі."""
        if not self.passable:
            return False
        entity.position = self.position
        entity.on_target = False
        return True

    def __str__(self) -> str:
        return self.symbol


class Floor(Cell):
    """Звичайна прохідна клітинка."""


class Wall(Cell):
    """Непрохідна клітинка; блокує вхід будь-якої сутності."""

    symbol = WALL

    def on_enter(self, entity: Entity) -> bool:
        """Забороняє переміщення на стіну."""
        return False


class Target(Cell):
    """Цільова клітинка; позначає сутність як розміщену на цілі."""

    symbol = TARGET
    is_target = True

    def on_enter(self, entity: Entity) -> bool:
        """Переміщує сутність на ціль та оновлює її стан."""
        if super().on_enter(entity):
            entity.on_target = True
            return True
        return False


# Ігрове поле

class Field:
    """Прямокутне поле з об'єктами клітинок у списку списків.

    Підтримує len(field), field[position], field[index], field[start:stop] і перебір.
    """

    CELL_TYPES: dict[str, type[Cell]] = {WALL: Wall, FLOOR: Floor, TARGET: Target}

    def __init__(self, terrain: list[list[str]]) -> None:
        self.width = len(terrain[0])
        self.height = len(terrain)
        self._cells: list[list[Cell]] = [[] for _ in terrain]
        for y, row in enumerate(terrain):
            self._cells[y] = [
                self.CELL_TYPES[symbol](Position(x, y))
                for x, symbol in enumerate(row)
            ]
        self.targets = set(self.iter_targets())

    def __len__(self) -> int:
        return self.width * self.height

    def __contains__(self, position: Position) -> bool:
        return (
            0 <= position.x < self.width
            and 0 <= position.y < self.height
        )

    @overload
    def __getitem__(self, index: Position | int) -> Cell: ...

    @overload
    def __getitem__(self, index: slice) -> list[Cell]: ...

    def __getitem__(self, index: Position | int | slice) -> Cell | list[Cell]:
        """Доступ за координатою, порядковим номером або зрізом."""
        if isinstance(index, slice):
            return list(self)[index]
        if isinstance(index, int):
            if index < 0:
                index += len(self)
            y, x = divmod(index, self.width)
            index = Position(x, y)
        if index not in self:
            raise IndexError("Координата за межами поля")
        return self._cells[index.y][index.x]

    def __iter__(self) -> Iterator[Cell]:
        for row in self._cells:
            for cell in row:
                yield cell

    def iter_targets(self) -> Iterator[Position]:
        """Генератор координат цільових клітинок."""
        for cell in self:
            if cell.is_target:
                yield cell.position

    def __str__(self) -> str:
        return "\n".join("".join(str(cell) for cell in row) for row in self._cells)

    def is_passable(self, position: Position) -> bool:
        """Перевіряє межі поля та можливість стати на клітинку."""
        return position in self and self[position].passable


# Завантаження та валідація рівнів

class LevelError(Exception):
    """Помилка читання або структури файла рівня."""


class Level:
    """Початкові дані рівня: метадані, статична мапа та позиції сутностей."""

    REQUIRED_METADATA = ("name", "author", "difficulty")

    def __init__(self, path: Path, metadata: dict[str, str],
                 terrain: list[list[str]], player: Position, boxes: set[Position]) -> None:
        self.id = path.stem
        self.path = path
        self.name = metadata["name"]
        self.author = metadata["author"]
        self.difficulty = metadata["difficulty"]
        self.terrain = terrain
        self.player_start = player
        # Порядок позицій стабільний, від верхнього рядка до нижнього.
        self.box_starts = tuple(sorted(boxes))
        self.error: str | None = None

    @staticmethod
    def parse_metadata(lines: list[str]) -> dict[str, str]:
        """Розбирає рядки заголовка та повертає словник метаданих."""
        metadata: dict[str, str] = {}
        for number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            if ":" not in line:
                raise ValueError(f"рядок {number}: очікується ключ: значення")
            key, value = line.split(":", 1)
            key = key.strip().lower()
            value = value.strip()
            if not key or not value or key in metadata:
                raise ValueError(f"рядок {number}: некоректні метадані")
            metadata[key] = value
        return metadata

    @classmethod
    def from_file(cls, path: Path) -> Level:
        """Читає текстовий файл і створює Level після валідації мапи."""
        try:
            with open(path, "r", encoding="utf-8-sig") as file:
                lines = file.read().splitlines()
            return cls._parse(path, lines)
        except (OSError, UnicodeError, ValueError) as error:
            raise LevelError(f"{path.name}: {error}") from error

    @classmethod
    def _parse(cls, path: Path, lines: list[str]) -> Level:
        """Перевіряє метадані та структуру мапи."""

        if METADATA_SEPARATOR not in lines:
            raise ValueError("відсутній роздільник метаданих ---")

        separator = lines.index(METADATA_SEPARATOR)
        metadata = cls.parse_metadata(lines[:separator])
        for key in cls.REQUIRED_METADATA:
            if not metadata.get(key):
                raise ValueError(f"відсутнє поле метаданих '{key}'")

        # Пробіли в рядках мапи — підлога, тому не викликаємо strip().
        map_lines = lines[separator + 1:]
        if len(map_lines) < MIN_MAP_SIZE or len(map_lines[0]) < MIN_MAP_SIZE:
            raise ValueError(f"мапа повинна містити щонайменше {MIN_MAP_SIZE} × {MIN_MAP_SIZE} клітинки")

        terrain = [list(line) for line in map_lines]
        width = len(terrain[0])
        height = len(terrain)
        players: list[Position] = []
        boxes: set[Position] = set()
        targets: set[Position] = set()

        for y, row in enumerate(terrain):
            line_number = separator + y + 2
            if len(row) != width:
                raise ValueError(
                    f"рядок {line_number}: довжина {len(row)}, очікується {width}"
                )

            for x, symbol in enumerate(row):
                properties = CELL_PROPERTIES.get(symbol)
                if properties is None:
                    raise ValueError(
                        f"рядок {line_number}, стовпець {x + 1}: невідомий символ {symbol!r}"
                    )
                on_border = x == 0 or x == width - 1 or y == 0 or y == height - 1
                if on_border and symbol != WALL:
                    raise ValueError(
                        f"рядок {line_number}, стовпець {x + 1}: "
                        "зовнішня межа мапи має бути стіною"
                    )
                position = Position(x, y)
                if properties["entity"] == "player":
                    players.append(position)
                elif properties["entity"] == "box":
                    boxes.add(position)

                row[x] = properties["terrain"]
                if row[x] == TARGET:
                    targets.add(position)

        if len(players) != 1:
            raise ValueError(f"має бути 1 гравець, знайдено {len(players)}")
        if not boxes or len(boxes) != len(targets):
            raise ValueError(
                f"ящиків {len(boxes)}, цілей {len(targets)}: "
                "їх має бути порівну і щонайменше по одному"
            )

        return cls(path, metadata, terrain, players[0], boxes)


class InvalidLevel:
    """Запис каталогу для файла, який не вдалося завантажити."""

    def __init__(self, path: Path, error: Exception) -> None:
        self.id = path.stem
        self.name = path.stem
        self.path = path
        self.error = str(error)


def load_levels(directory: Path = LEVELS_DIR) -> list[Level | InvalidLevel]:
    """Повертає список рівнів, зберігаючи інформацію про пошкоджені файли."""
    paths = sorted(directory.glob("*.txt"))
    levels: list[Level | InvalidLevel] = []
    for path in paths:
        try:
            levels.append(Level.from_file(path))
        except LevelError as error:
            logger.warning("Помилка рівня: %s", error)
            levels.append(InvalidLevel(path, error))
        finally:
            logger.debug("Перевірку %s завершено", path.name)
    return levels


# Ігрова логіка, стан партії та лічильники

def log_action(method: Callable[[Game], None]) -> Callable[[Game], None]:
    """Декоратор записує дію з партією в журнал налагодження."""
    @wraps(method)
    def wrapper(game: Game) -> None:
        method(game)
        logger.debug("%s: рівень %s, стан %s", method.__name__, game.level.id, game.state.value)
    return wrapper


class Game:
    """Стан однієї партії: поле, гравець, ящики, лічильники та секундомір.

    Приймає команди через update(); не читає клавіатуру та нічого не друкує.
    """

    def __init__(self, level: Level) -> None:
        self.level = level
        self.field = Field(level.terrain)
        self.player = Player(level.player_start)
        self.field[self.player.position].on_enter(self.player)

        # Словник позиція -> ящик. Координати використовуються як ключі.
        self.boxes: dict[Position, Box] = {}
        for position in level.box_starts:
            box = Box(position)
            self.field[position].on_enter(box)
            self.boxes[position] = box

        self.visited = {self.player.position}
        self.__moves = 0
        self.pushes = 0
        self.state = GameState.PLAYING
        self.message: str | None = "Перемістіть усі ящики на цілі!"
        self._elapsed = 0.0
        self._started_at: float | None = None
        self._check_end()

    @property
    def moves(self) -> int:
        """Повертає кількість успішних ходів."""
        return self.__moves

    @moves.setter
    def moves(self, value: int) -> None:
        """Дозволяє лише невід'ємну цілу кількість ходів."""
        if type(value) is not int or value < 0:
            raise ValueError("Кількість ходів має бути невід'ємним цілим числом")
        self.__moves = value

    @property
    def remaining_targets(self) -> int:
        """Обчислює кількість цілей, на яких ще немає ящиків."""
        return len(self.field.targets - set(self.boxes))

    @property
    def is_won(self) -> bool:
        """Перевіряє, чи всі ящики розташовані на цілях."""
        if not self.boxes:
            return False
        for box in self.boxes.values():
            if not box.on_target:
                break
        else:
            return True
        return False

    @property
    def is_lost(self) -> bool:
        """Перевіряє базову безвихідну ситуацію: ящик у куті поза ціллю."""
        for position, box in self.boxes.items():
            if box.on_target:
                continue
            up = not self.field.is_passable(position.shifted(Direction.UP))
            down = not self.field.is_passable(position.shifted(Direction.DOWN))
            left = not self.field.is_passable(position.shifted(Direction.LEFT))
            right = not self.field.is_passable(position.shifted(Direction.RIGHT))
            if (up or down) and (left or right):
                return True
        return False

    @property
    def finished(self) -> bool:
        """Показує, чи завершилася поточна партія."""
        return self.state in (GameState.WON, GameState.LOST)

    @property
    def elapsed_time(self) -> float:
        """Повертає активний час гри без урахування пауз."""
        if self._started_at is None:
            return self._elapsed
        return self._elapsed + time.perf_counter() - self._started_at

    def _resume_clock(self) -> None:
        if self.moves > 0 and self._started_at is None:
            self._started_at = time.perf_counter()

    def _pause_clock(self) -> None:
        if self._started_at is not None:
            self._elapsed = self.elapsed_time
            self._started_at = None

    @log_action
    def pause(self) -> None:
        """Зупиняє секундомір і переводить активну партію на паузу."""
        if self.state is GameState.PLAYING:
            self._pause_clock()
            self.state = GameState.PAUSED

    @log_action
    def resume(self) -> None:
        """Продовжує партію з поточного місця."""
        if self.state is GameState.PAUSED:
            self.state = GameState.PLAYING
            self._resume_clock()

    def _check_end(self) -> None:
        if self.is_won:
            self.state = GameState.WON
        elif self.is_lost:
            self.state = GameState.LOST
        if self.finished:
            self._pause_clock()

    def update(self, direction: Direction | None) -> bool:
        """Виконує хід у заданому напрямку, перевіряє правила та оновлює стан.

        Повертає True, якщо гравець змінив позицію.
        """
        logger.debug("Команда руху: %s", direction)
        if self.state is not GameState.PLAYING:
            return False
        if direction is None:
            self.message = "Невідома команда!"
            return False

        new_position = self.player.position.shifted(direction)
        if new_position not in self.field:
            self.message = "Тут стіна. Хід неможливий."
            return False

        box = self.boxes.get(new_position)
        if box is not None:
            next_position = new_position.shifted(direction)
            # Клітинка сама реагує на вхід ящика (поліморфізм).
            if (
                next_position not in self.field
                or next_position in self.boxes
                or not self.field[next_position].on_enter(box)
            ):
                self.message = "Ящик неможливо штовхнути."
                return False
            del self.boxes[new_position]
            self.boxes[next_position] = box
            self.pushes += 1
            self.message = "Ящик переміщено."
        else:
            self.message = None

        if not self.field[new_position].on_enter(self.player):
            self.message = "Тут стіна. Хід неможливий."
            return False

        self.visited.add(self.player.position)
        self.moves += 1
        self._resume_clock()
        self._check_end()
        logger.info("Рівень %s, хід %s: %s", self.level.id, self.moves, self.state.value)
        return True
