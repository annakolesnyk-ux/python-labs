"""BoxWay — консольна головоломка. ЛБ2: структури даних і файли."""

import math
import os
import sys
import time
from pathlib import Path

if os.name == "nt":
    import msvcrt


# ==================================================
# 1. НАЛАШТУВАННЯ ТА СТРУКТУРИ ДАНИХ
# ==================================================

BASE_DIR = Path(__file__).resolve().parent
LEVELS_DIR = BASE_DIR / "levels"
RESULTS_FILE = BASE_DIR / "data" / "results.txt"
TOP_RESULTS = 5
MAX_NAME_LENGTH = 24

DIRECTIONS = {
    "w": (0, -1),
    "a": (-1, 0),
    "s": (0, 1),
    "d": (1, 0),
}

ARROWS = {
    "H": "w",
    "K": "a",
    "P": "s",
    "M": "d",
}

RESET = "\033[0m"
WHITE = "\033[97m"
GRAY = "\033[90m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"

# Вкладений словник: символ -> властивості клітинки.
# terrain — базова клітинка під рухомим об'єктом.
CELL_PROPERTIES = {
    "#": {"name": "Стіна", "passable": False, "terrain": "#", "entity": None, "color": GRAY},
    " ": {"name": "Підлога", "passable": True, "terrain": " ", "entity": None, "color": WHITE},
    ".": {"name": "Ціль", "passable": True, "terrain": ".", "entity": None, "color": GREEN},
    "@": {"name": "Гравець", "passable": True, "terrain": " ", "entity": "player", "color": BLUE},
    "$": {"name": "Ящик", "passable": False, "terrain": " ", "entity": "box", "color": YELLOW},
    "+": {"name": "Гравець на цілі", "passable": True, "terrain": ".", "entity": "player", "color": BLUE},
    "*": {"name": "Ящик на цілі", "passable": False, "terrain": ".", "entity": "box", "color": GREEN},
}

# Ім'я поточного гравця використовується в меню та результатах партій.
player_name = "Гравець"
USE_ANSI = sys.stdout.isatty()


# ==================================================
# 2. ЗАВАНТАЖЕННЯ ТА ВАЛІДАЦІЯ РІВНІВ
# ==================================================

def load_level(path):
    """Читає метадані й мапу. Повертає словник даних рівня."""
    with open(path, "r", encoding="utf-8-sig") as file:
        lines = file.read().splitlines()

    if "---" not in lines:
        raise ValueError("відсутній роздільник метаданих ---")

    separator = lines.index("---")
    metadata = {}

    # Зріз: рядки до роздільника містять метадані.
    for number, line in enumerate(lines[:separator], start=1):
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

    for key in ("name", "author", "difficulty"):
        if not metadata.get(key):
            raise ValueError(f"відсутнє поле метаданих '{key}'")

    # Пробіли в мапі — клітинки підлоги, тому рядки мапи не обрізаємо.
    map_lines = lines[separator + 1:]
    if len(map_lines) < 3 or len(map_lines[0]) < 3:
        raise ValueError("мапа повинна містити щонайменше 3 × 3 клітинки")

    width = len(map_lines[0])
    field = [list(line) for line in map_lines]
    height = len(field)

    players = []
    boxes = set()
    targets = set()

    for y, row in enumerate(field):
        line_number = separator + y + 2
        if len(row) != width:
            raise ValueError(
                f"рядок {line_number}: довжина {len(row)}, очікується {width}"
            )

        for x, symbol in enumerate(row):
            properties = CELL_PROPERTIES.get(symbol)
            if properties is None:
                raise ValueError(
                    f"рядок {line_number}, стовпець {x + 1}: "
                    f"невідомий символ {symbol!r}"
                )

            on_border = x == 0 or x == width - 1 or y == 0 or y == height - 1
            if on_border and symbol != "#":
                raise ValueError(
                    f"рядок {line_number}, стовпець {x + 1}: "
                    "зовнішня межа мапи має бути стіною"
                )

            position = (x, y)
            entity = properties["entity"]
            if entity == "player":
                players.append(position)
            elif entity == "box":
                boxes.add(position)

            # Зберігаємо статичне поле окремо від гравця та ящиків.
            # Завдяки цьому ціль не зникає під час переміщення.
            field[y][x] = properties["terrain"]
            if field[y][x] == ".":
                targets.add(position)

    if len(players) != 1:
        raise ValueError(f"має бути 1 гравець, знайдено {len(players)}")
    if not boxes or len(boxes) != len(targets):
        raise ValueError(
            f"ящиків {len(boxes)}, цілей {len(targets)}: "
            "їх має бути порівну і щонайменше по одному"
        )

    return {
        "id": path.stem,
        "path": path,
        "name": metadata["name"],
        "author": metadata["author"],
        "difficulty": metadata["difficulty"],
        "field": field,
        "width": width,
        "height": height,
        "player": players[0],
        "boxes": boxes,
        "targets": targets,
        "error": None,
    }


def load_levels():
    """Збирає каталог рівнів із папки levels у порядку імен файлів."""
    try:
        paths = sorted(LEVELS_DIR.glob("*.txt"))
    except OSError as error:
        print(f"Не вдалося прочитати папку рівнів: {error}")
        return []

    levels = []
    for path in paths:
        try:
            levels.append(load_level(path))
        except (OSError, UnicodeError, ValueError) as error:
            # Помилковий файл видно в каталозі, але він не руйнує гру.
            levels.append({
                "id": path.stem,
                "name": path.stem,
                "path": path,
                "error": str(error),
            })
    return levels


# ==================================================
# 3. СТАН ПАРТІЇ ТА ІГРОВА ЛОГІКА
# ==================================================

def create_game(level):
    """Створює новий незалежний стан партії з початкових даних рівня."""
    return {
        "level": level,
        "field": [row[:] for row in level["field"]],
        "width": level["width"],
        "height": level["height"],
        "player": level["player"],
        "boxes": level["boxes"].copy(),
        "targets": level["targets"].copy(),
        "visited": {level["player"]},
        "moves": 0,
        "pushes": 0,
        "elapsed": 0.0,
        "started_at": None,
        "message": "Перемістіть усі ящики на цілі!",
    }


def create_move_counter():
    """Створює лічильник ходів із власною локальною змінною."""
    count = 0

    def increment():
        nonlocal count
        count += 1
        return count

    return increment


def is_inside(game, position):
    x, y = position
    return 0 <= x < game["width"] and 0 <= y < game["height"]


def is_wall(game, position):
    """Перевіряє межі та прохідність за словником клітинок."""
    if not is_inside(game, position):
        return True
    x, y = position
    symbol = game["field"][y][x]
    return not CELL_PROPERTIES[symbol]["passable"]


def move_player(game, command):
    """Робить один крок або поштовх. True означає успішний хід."""
    direction = DIRECTIONS.get(command)
    if direction is None:
        game["message"] = "Невідома команда!"
        return False

    x, y = game["player"]
    dx, dy = direction
    new_position = (x + dx, y + dy)

    if is_wall(game, new_position):
        game["message"] = "Тут стіна. Хід неможливий."
        return False

    if new_position in game["boxes"]:
        box_position = (new_position[0] + dx, new_position[1] + dy)
        if is_wall(game, box_position) or box_position in game["boxes"]:
            game["message"] = "Ящик неможливо штовхнути."
            return False

        game["boxes"].remove(new_position)
        game["boxes"].add(box_position)
        game["pushes"] += 1
        game["message"] = "Ящик переміщено."
    else:
        game["message"] = None

    game["player"] = new_position

    if new_position not in game["visited"]:
        game["visited"].add(new_position)

    return True


def remaining_targets(game):
    """Кількість цілей, на яких ще немає ящиків (різниця множин)."""
    return len(game["targets"] - game["boxes"])


def check_win(game):
    """Перевіряє, чи кожен ящик стоїть на цілі."""
    if not game["boxes"]:
        return False

    for x, y in game["boxes"]:
        if game["field"][y][x] != ".":
            break
    else:
        return True
    return False


def check_loss(game):
    """Базова перевірка ЛБ1: ящик поза ціллю в куті з двох стін."""
    for x, y in game["boxes"]:
        if (x, y) in game["targets"]:
            continue

        wall_up = is_wall(game, (x, y - 1))
        wall_down = is_wall(game, (x, y + 1))
        wall_left = is_wall(game, (x - 1, y))
        wall_right = is_wall(game, (x + 1, y))

        if (wall_up or wall_down) and (wall_left or wall_right):
            return True
    return False


# ==================================================
# 4. СЕКУНДОМІР
# ==================================================

def elapsed_time(game):
    """Повертає тривалість активної гри без часу пауз."""
    if game["started_at"] is None:
        return game["elapsed"]
    return game["elapsed"] + time.perf_counter() - game["started_at"]


def resume_clock(game):
    # Секундомір стартує тільки після першого успішного ходу.
    if game["moves"] > 0 and game["started_at"] is None:
        game["started_at"] = time.perf_counter()


def pause_clock(game):
    """Фіксує поточний час і зупиняє секундомір."""
    if game["started_at"] is not None:
        game["elapsed"] = elapsed_time(game)
        game["started_at"] = None


def format_time(seconds):
    return f"{seconds:.1f} с"


# ==================================================
# 5. РЕЗУЛЬТАТИ, РЕКОРДИ ТА ПРОГРЕС
# ==================================================

def load_results():
    """Читає журнал завершених партій. Відсутній файл — нова гра."""
    results = []
    warnings = []

    try:
        with open(RESULTS_FILE, "r", encoding="utf-8") as file:
            for number, line in enumerate(file, start=1):
                line = line.strip()
                if not line:
                    continue

                parts = line.split("\t")
                try:
                    level_id, name, status, moves, pushes, seconds = parts
                    moves = int(moves)
                    pushes = int(pushes)
                    seconds = float(seconds)
                    if (
                        not level_id or not name or status not in ("win", "loss")
                        or moves < 0 or pushes < 0 or pushes > moves
                        or not math.isfinite(seconds) or seconds < 0
                    ):
                        raise ValueError("некоректні дані")

                    results.append({
                        "level_id": level_id,
                        "name": name,
                        "status": status,
                        "moves": moves,
                        "pushes": pushes,
                        "seconds": seconds,
                    })
                except ValueError:
                    warnings.append(f"Увага: пропущено некоректний рядок результатів {number}.")

    except FileNotFoundError:
        pass
    except (OSError, UnicodeError) as error:
        warnings.append(f"Не вдалося прочитати результати: {error}")

    return results, warnings


def save_result(result):
    """Дописує одну завершену партію до текстового файла."""
    values = [
        result["level_id"],
        result["name"],
        result["status"],
        str(result["moves"]),
        str(result["pushes"]),
        f'{result["seconds"]:.3f}',
    ]

    try:
        RESULTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(RESULTS_FILE, "a", encoding="utf-8") as file:
            file.write("\t".join(values) + "\n")
    except OSError as error:
        return f"Помилка збереження результату: {error}"
    return None


def result_key(result):
    """Менше ходів — кращий результат; за рівності — менше часу."""
    return result["moves"], result["seconds"]


def best_record(results, level_id):
    best = None
    for result in results:
        if result["level_id"] == level_id and result["status"] == "win":
            if best is None or result_key(result) < result_key(best):
                best = result
    return best


def record_text(record):
    if record is None:
        return "ще немає"
    return f'{record["moves"]} ход. / {format_time(record["seconds"])}'


def finish_game(game, status, results):
    """Фіксує підсумок, оновлює історію та визначає новий рекорд."""
    pause_clock(game)
    level_id = game["level"]["id"]
    old_record = best_record(results, level_id)

    result = {
        "level_id": level_id,
        "name": player_name,
        "status": status,
        "moves": game["moves"],
        "pushes": game["pushes"],
        "seconds": round(elapsed_time(game), 3),
    }

    new_record = status == "win" and (
        old_record is None or result_key(result) < result_key(old_record)
    )

    results.append(result)
    save_error = save_result(result)
    return result, new_record, save_error, displayed_field(game)


def passed_levels(results):
    # Множина пройдених рівнів відновлюється з файла результатів.
    return {result["level_id"] for result in results if result["status"] == "win"}


def is_unlocked(levels, index, passed):
    if index == 0:
        return True
    return levels[index]["id"] in passed or levels[index - 1]["id"] in passed


# ==================================================
# 6. КОНСОЛЬНИЙ ІНТЕРФЕЙС ТА КЕРУВАННЯ
# ==================================================

def clear_screen():
    if USE_ANSI:
        print("\033[2J\033[H", end="", flush=True)


def set_cursor(visible):
    if USE_ANSI:
        print("\033[?25h" if visible else "\033[?25l", end="", flush=True)


def color_symbol(symbol):
    if not USE_ANSI:
        return symbol
    properties = CELL_PROPERTIES.get(symbol, CELL_PROPERTIES[" "])
    return properties["color"] + symbol + RESET


def displayed_field(game):
    """Мапа для виводу: копія основи з рухомими об'єктами."""
    picture = [row[:] for row in game["field"]]

    for x, y in game["boxes"]:
        picture[y][x] = "*" if (x, y) in game["targets"] else "$"

    x, y = game["player"]
    picture[y][x] = "+" if (x, y) in game["targets"] else "@"
    return picture


def print_field(game, record):
    """Оновлює ігровий екран без прокручування консолі."""
    level = game["level"]

    lines = [
        "========== BOXWAY ==========",
        f'Рівень {level["id"]} — {level["name"]} | {level["difficulty"]}',
        f'Автор: {level["author"]}',
    ]

    for row in displayed_field(game):
        lines.append("".join(color_symbol(symbol) for symbol in row))

    lines.extend([
        "=" * 28,
        f'Ходи: {game["moves"]} | Штовхання: {game["pushes"]}',
        f'Цілей залишилось: {remaining_targets(game)} із {len(game["targets"])}',
        f'Відвідано клітинок: {len(game["visited"])}',
        f'Час: {format_time(elapsed_time(game))}',
        f'Рекорд: {record_text(record)}',
        "",
        "W A S D / стрілки — рух",
        "P — пауза | R — перезапуск | Q — меню",
        game["message"] or "",
    ])

    if USE_ANSI:
        # Стираємо залишки попереднього, довшого рядка та нижню частину екрана.
        print("\033[H" + "\n".join("\033[2K" + line for line in lines)
              + "\033[J", end="", flush=True)
    else:
        print("\n".join(lines), flush=True)


def read_key(game, record):
    """Windows: клавіша без Enter, з оновленням секундоміра."""
    if os.name == "nt" and sys.stdin.isatty():
        last_second = int(elapsed_time(game))
        while not msvcrt.kbhit():
            time.sleep(0.04)
            second = int(elapsed_time(game))
            if second != last_second:
                print_field(game, record)
                last_second = second

        key = msvcrt.getwch()
        if key in ("\x00", "\xe0"):
            return ARROWS.get(msvcrt.getwch(), "")
        return key.lower()

    # Резервний режим для інших ОС або перенаправленого вводу.
    return input("Ваш хід: ").strip().lower()


def read_choice(options, default=None):
    """Читає один із доступних пунктів меню."""
    while True:
        choice = input("Ваш вибір: ").strip()
        if not choice and default is not None:
            choice = default
        if choice in options:
            return choice
        print("Оберіть один із запропонованих пунктів.")


def wait_enter():
    input("\nНатисніть Enter для продовження...")


def confirm_action(message):
    """Підтвердження дії. Відмова не змінює стан партії."""
    clear_screen()
    print(message)
    print("1. Так")
    print("2. Ні (Enter)")
    return read_choice(("1", "2"), default="2") == "1"


def pause_game(game):
    pause_clock(game)
    set_cursor(True)
    clear_screen()
    print("========== ПАУЗА ==========")
    print(f'Час зупинено: {format_time(elapsed_time(game))}')
    wait_enter()
    clear_screen()
    resume_clock(game)
    set_cursor(False)


def change_player_name():
    """Змінює глобальне ім'я гравця для наступних результатів."""
    global player_name
    clear_screen()
    name = input(f"Ім'я гравця ({player_name}): ").strip()

    if not name:
        return
    if len(name) > MAX_NAME_LENGTH or not name.isprintable():
        print(f"Введіть до {MAX_NAME_LENGTH} звичайних друкованих символів.")
        wait_enter()
        return

    player_name = name


# ==================================================
# 7. МЕНЮ РІВНІВ ТА ТАБЛИЦЯ РЕКОРДІВ
# ==================================================

def choose_level(levels, results):
    clear_screen()
    print("========== ВИБІР РІВНЯ ==========")
    passed = passed_levels(results)

    # Словникове включення: ідентифікатор рівня -> найкращий результат.
    records = {level["id"]: best_record(results, level["id"]) for level in levels}

    for index, level in enumerate(levels, start=1):
        if level["error"]:
            print(f'{index}. {level["name"]} — ПОМИЛКА ФАЙЛУ')
            continue

        if level["id"] in passed:
            status = "пройдено"
        elif is_unlocked(levels, index - 1, passed):
            status = "відкрито"
        else:
            status = "закрито"

        print(f'{index}. {level["name"]} ({level["difficulty"]}) — {status}')
        print(f'   Автор: {level["author"]} | Рекорд: {record_text(records[level["id"]])}')

    print("0. Назад")
    options = [str(i) for i in range(len(levels) + 1)]
    choice = read_choice(options)
    if choice == "0":
        return None

    index = int(choice) - 1

    if levels[index]["error"]:
        print(f'Некоректна мапа: {levels[index]["path"].name}')
        print(levels[index]["error"])
        wait_enter()
        return None

    if not is_unlocked(levels, index, passed):
        print("Спочатку пройдіть попередній рівень.")
        wait_enter()
        return None

    return index


def table_line(values, widths):
    # zip поєднує кожне значення з шириною його стовпця.
    return " | ".join(f"{str(value):<{width}}" for value, width in zip(values, widths))


def show_leaderboard(levels, results):
    clear_screen()
    print("========== ТАБЛИЦЯ РЕКОРДІВ ==========")
    print("Найкращі 5 проходжень кожного рівня.")
    print("Сортування: кількість ходів, потім час.\n")

    widths = (5, MAX_NAME_LENGTH, 7, 12)

    if not levels:
        print("Рівні відсутні.")

    for level in levels:
        if level["error"]:
            continue
        print(f'Рівень {level["id"]}: {level["name"]}')

        wins = [
            result for result in results
            if result["level_id"] == level["id"] and result["status"] == "win"
        ]
        wins.sort(key=result_key)

        if wins:
            print(table_line(("Місце", "Гравець", "Ходи", "Час"), widths))
            print("-" * 57)
            for place, result in enumerate(wins[:TOP_RESULTS], start=1):
                values = (place, result["name"], result["moves"], format_time(result["seconds"]))
                print(table_line(values, widths))
        else:
            print("Рекордів ще немає.")
        print()

    wait_enter()


# ==================================================
# 8. ПАРТІЯ, РЕЗУЛЬТАТ І ПЕРЕХІД МІЖ РІВНЯМИ
# ==================================================

def play_level(level, results):
    """Запускає партію. Повертає результат або None при виході в меню."""
    game = create_game(level)
    increment_move = create_move_counter()
    record = best_record(results, level["id"])
    clear_screen()
    set_cursor(False)

    try:
        while True:
            print_field(game, record)

            if check_win(game):
                return finish_game(game, "win", results)
            if check_loss(game):
                return finish_game(game, "loss", results)

            command = read_key(game, record)

            if command == "p":
                pause_game(game)

            elif command in ("r", "q"):
                pause_clock(game)
                set_cursor(True)

                message = (
                    "Почати рівень заново? Поточні ходи буде втрачено."
                    if command == "r" else
                    "Повернутися до меню? Незавершену партію буде втрачено."
                )

                if confirm_action(message):
                    if command == "q":
                        return None
                    game = create_game(level)
                    increment_move = create_move_counter()
                    game["message"] = "Рівень перезапущено."
                else:
                    resume_clock(game)
                    game["message"] = "Дію скасовано."

                clear_screen()
                set_cursor(False)

            elif move_player(game, command):
                game["moves"] = increment_move()
                resume_clock(game)

                # Зупиняємо секундомір саме в момент завершального ходу.
                if check_win(game) or check_loss(game):
                    pause_clock(game)

    finally:
        set_cursor(True)


def result_screen(levels, index, summary, results):
    """Виводить підсумок партії та повертає обрану подальшу дію."""
    result, new_record, save_error, final_field = summary
    won = result["status"] == "win"
    level = levels[index]
    clear_screen()

    if won:
        print("========== ПЕРЕМОГА! ==========")
        print(f'Рівень «{level["name"]}» пройдено!')
    else:
        print("========== ПОРАЗКА ==========")
        print("Ящик опинився в безвихідному куті.")

    for row in final_field:
        print("".join(color_symbol(symbol) for symbol in row))
    print(f'Гравець: {result["name"]}')
    print(f'Ходи: {result["moves"]} | Штовхання: {result["pushes"]}')
    print(f'Час: {format_time(result["seconds"])}')
    print(f'Найкращий результат: {record_text(best_record(results, level["id"]))}')

    if new_record:
        print("Новий рекорд!")
    if save_error:
        print(save_error)
        print("Результат доступний у цьому сеансі, але не збережений на диску.")
    else:
        print("Результат збережено.")

    options = ["0", "1"]
    default = "0"
    print("\n1. Ще раз")
    if won and index + 1 < len(levels):
        print(f'2. Наступний рівень — {levels[index + 1]["name"]} (Enter)')
        options.append("2")
        default = "2"
    elif won:
        print("Вітаємо! Ви дійшли до останнього рівня.")
    print("0. Головне меню")
    return read_choice(options, default=default)


def play_levels(levels, start_index, results):
    """Послідовне проходження рівнів без повернення до їх списку."""
    index = start_index
    while 0 <= index < len(levels):
        level = levels[index]
        if level["error"]:
            clear_screen()
            print(f'Не вдалося завантажити {level["path"].name}:')
            print(level["error"])
            wait_enter()
            return

        if not is_unlocked(levels, index, passed_levels(results)):
            print("Рівень закритий. Пройдіть попередній.")
            wait_enter()
            return

        summary = play_level(level, results)

        if summary is None:
            return

        choice = result_screen(levels, index, summary, results)
        if choice == "0":
            return
        if choice == "2":
            index += 1
        # Вибір 1 повторно запускає той самий рівень.


def start_index(levels, results):
    """Перший непройдений рівень або перший рівень для повторної гри."""
    passed = passed_levels(results)
    for index, level in enumerate(levels):
        if level["id"] not in passed:
            return index
    return 0


# ==================================================
# 9. ГОЛОВНЕ МЕНЮ
# ==================================================

def main():
    """Запускає програму та організовує переходи між екранами."""
    results, warnings = load_results()
    if warnings:
        print("\n".join(warnings))
        wait_enter()

    while True:
        levels = load_levels()
        passed = passed_levels(results)
        completed = sum(1 for level in levels if level["id"] in passed)

        clear_screen()
        print("========== BOXWAY ==========")
        print(f"Гравець: {player_name}")
        print(f"Пройдено рівнів: {completed}/{len(levels)}")
        print("\n1. Почати / продовжити гру")
        print("2. Вибір рівня")
        print("3. Таблиця рекордів")
        print("4. Змінити ім'я гравця")
        print("0. Вихід")

        if not levels:
            print("\nУ папці levels немає файлів рівнів.")

        choice = read_choice(("0", "1", "2", "3", "4"))

        if choice == "0":
            print("Дякуємо за гру!")
            break
        if choice == "4":
            change_player_name()
        elif choice == "3":
            show_leaderboard(levels, results)
        elif not levels:
            print("Додайте текстові файли до папки levels.")
            wait_enter()
        elif choice == "1":
            play_levels(levels, start_index(levels, results), results)
        elif choice == "2":
            index = choose_level(levels, results)
            if index is not None:
                play_levels(levels, index, results)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # У Windows 10/11 потрібен термінал із підтримкою ANSI (VS Code / Windows Terminal).
    if os.name == "nt" and USE_ANSI:
        os.system("")

    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nГру завершено.")
    finally:
        set_cursor(True)
