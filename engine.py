"""Рушій BoxWay: рівні, клітинки, сутності та правила гри."""

import time
from enum import Enum
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
LEVELS_DIR = BASE_DIR / "levels"
RESULTS_FILE = BASE_DIR / "data" / "results.txt"

WALL = "#"
FLOOR = " "
TARGET = "."
PLAYER = "@"
BOX = "$"
PLAYER_ON_TARGET = "+"
BOX_ON_TARGET = "*"
MIN_MAP_SIZE = 3
METADATA_SEPARATOR = "---"

# Словник із ЛБ2: символ -> дані для завантаження та відображення.
CELL_PROPERTIES = {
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

    def __init__(self, x, y):
        self.__coordinates = (x, y)

    @property
    def x(self):
        """Повертає горизонтальну координату."""
        return self.__coordinates[0]

    @property
    def y(self):
        """Повертає вертикальну координату."""
        return self.__coordinates[1]

    def shifted(self, direction):
        """Повертає нову позицію після зміщення в заданому напрямку."""
        x, y = self.__coordinates
        dx, dy = direction.value
        return Position(x + dx, y + dy)

    def __eq__(self, other):
        if not isinstance(other, Position):
            return NotImplemented
        return self.__coordinates == other.__coordinates

    def __hash__(self):
        return hash(self.__coordinates)

    def __lt__(self, other):
        if not isinstance(other, Position):
            return NotImplemented
        # Сортування позицій у порядку рядків мапи.
        return (self.y, self.x) < (other.y, other.x)

    def __repr__(self):
        return f"Position({self.x}, {self.y})"


class Entity:
    """Базова рухома сутність: позиція та стан перебування на цілі."""

    symbol = FLOOR
    target_symbol = TARGET

    def __init__(self, position):
        self.position = position
        self.on_target = False

    @property
    def display_symbol(self):
        """Повертає символ сутності з урахуванням цільової клітинки."""
        return self.target_symbol if self.on_target else self.symbol

    def __str__(self):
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

    def __init__(self, position):
        self.position = position

    @property
    def passable(self):
        """Повертає прохідність клітинки за словником властивостей."""
        return CELL_PROPERTIES[self.symbol]["passable"]

    def on_enter(self, entity):
        """Переміщує сутність на прохідну клітинку й прибирає ознаку цілі."""
        if not self.passable:
            return False
        entity.position = self.position
        entity.on_target = False
        return True

    def __str__(self):
        return self.symbol


class Floor(Cell):
    """Звичайна прохідна клітинка."""


class Wall(Cell):
    """Непрохідна клітинка; блокує вхід будь-якої сутності."""

    symbol = WALL

    def on_enter(self, entity):
        """Забороняє переміщення на стіну."""
        return False


class Target(Cell):
    """Цільова клітинка; позначає сутність як розміщену на цілі."""

    symbol = TARGET
    is_target = True

    def on_enter(self, entity):
        """Переміщує сутність на ціль та оновлює її стан."""
        if super().on_enter(entity):
            entity.on_target = True
            return True
        return False


class Field:
    """Прямокутне поле з об'єктами клітинок у списку списків.

    Підтримує len(field), field[position], position in field і перебір клітинок.
    """

    CELL_TYPES = {WALL: Wall, FLOOR: Floor, TARGET: Target}

    def __init__(self, terrain):
        self.width = len(terrain[0])
        self.height = len(terrain)
        self._cells = [[] for _ in terrain]
        for y, row in enumerate(terrain):
            self._cells[y] = [
                self.CELL_TYPES[symbol](Position(x, y))
                for x, symbol in enumerate(row)
            ]
        self.targets = {cell.position for cell in self if cell.is_target}

    def __len__(self):
        return self.width * self.height

    def __contains__(self, position):
        return (
            0 <= position.x < self.width
            and 0 <= position.y < self.height
        )

    def __getitem__(self, position):
        if position not in self:
            raise IndexError("Координата за межами поля")
        return self._cells[position.y][position.x]

    def __iter__(self):
        for row in self._cells:
            for cell in row:
                yield cell

    def __str__(self):
        return "\n".join("".join(str(cell) for cell in row) for row in self._cells)

    def is_passable(self, position):
        """Перевіряє межі поля та можливість стати на клітинку."""
        return position in self and self[position].passable


class Level:
    """Початкові дані рівня: метадані, статична мапа та позиції сутностей."""

    REQUIRED_METADATA = ("name", "author", "difficulty")

    def __init__(self, path, metadata, terrain, player, boxes):
        self.id = path.stem
        self.path = path
        self.name = metadata["name"]
        self.author = metadata["author"]
        self.difficulty = metadata["difficulty"]
        self.terrain = terrain
        self.player_start = player
        # Порядок позицій стабільний, від верхнього рядка до нижнього.
        self.box_starts = tuple(sorted(boxes))
        self.error = None

    @staticmethod
    def parse_metadata(lines):
        """Розбирає рядки заголовка та повертає словник метаданих."""
        metadata = {}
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
    def from_file(cls, path):
        """Читає текстовий файл і створює Level після валідації мапи."""
        with open(path, "r", encoding="utf-8-sig") as file:
            lines = file.read().splitlines()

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
        players = []
        boxes = set()
        targets = set()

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

    def __init__(self, path, error):
        self.id = path.stem
        self.name = path.stem
        self.path = path
        self.error = str(error)


def load_levels(directory=LEVELS_DIR):
    """Повертає список рівнів, зберігаючи інформацію про пошкоджені файли."""
    paths = sorted(directory.glob("*.txt"))
    levels = []
    for path in paths:
        try:
            levels.append(Level.from_file(path))
        except (OSError, UnicodeError, ValueError) as error:
            levels.append(InvalidLevel(path, error))
    return levels


class Game:
    """Стан однієї партії: поле, гравець, ящики, лічильники та секундомір.

    Приймає команди через update(); не читає клавіатуру та нічого не друкує.
    """

    def __init__(self, level):
        self.level = level
        self.field = Field(level.terrain)
        self.player = Player(level.player_start)
        self.field[self.player.position].on_enter(self.player)

        # Словник позиція -> ящик. Координати використовуються як ключі.
        self.boxes = {}
        for position in level.box_starts:
            box = Box(position)
            self.field[position].on_enter(box)
            self.boxes[position] = box

        self.visited = {self.player.position}
        self.__moves = 0
        self.pushes = 0
        self.state = GameState.PLAYING
        self.message = "Перемістіть усі ящики на цілі!"
        self._elapsed = 0.0
        self._started_at = None
        self._check_end()

    @property
    def moves(self):
        """Повертає кількість успішних ходів."""
        return self.__moves

    @moves.setter
    def moves(self, value):
        """Дозволяє лише невід'ємну цілу кількість ходів."""
        if type(value) is not int or value < 0:
            raise ValueError("Кількість ходів має бути невід'ємним цілим числом")
        self.__moves = value

    @property
    def remaining_targets(self):
        """Обчислює кількість цілей, на яких ще немає ящиків."""
        return len(self.field.targets - set(self.boxes))

    @property
    def is_won(self):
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
    def is_lost(self):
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
    def finished(self):
        """Показує, чи завершилася поточна партія."""
        return self.state in (GameState.WON, GameState.LOST)

    @property
    def elapsed_time(self):
        """Повертає активний час гри без урахування пауз."""
        if self._started_at is None:
            return self._elapsed
        return self._elapsed + time.perf_counter() - self._started_at

    def _resume_clock(self):
        if self.moves > 0 and self._started_at is None:
            self._started_at = time.perf_counter()

    def _pause_clock(self):
        if self._started_at is not None:
            self._elapsed = self.elapsed_time
            self._started_at = None

    def pause(self):
        """Зупиняє секундомір і переводить активну партію на паузу."""
        if self.state is GameState.PLAYING:
            self._pause_clock()
            self.state = GameState.PAUSED

    def resume(self):
        """Продовжує партію з поточного місця."""
        if self.state is GameState.PAUSED:
            self.state = GameState.PLAYING
            self._resume_clock()

    def _check_end(self):
        if self.is_won:
            self.state = GameState.WON
        elif self.is_lost:
            self.state = GameState.LOST
        if self.finished:
            self._pause_clock()

    def update(self, direction):
        """Виконує хід у заданому напрямку, перевіряє правила та оновлює стан.

        Повертає True, якщо гравець змінив позицію.
        """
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
        return True
