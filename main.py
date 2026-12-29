"""BoxWay — консольна головоломка. Меню, керування та запуск гри."""

import logging
import os
import sys
import time
from typing import Callable, Sequence

from boxway.engine import (
    BOX, BOX_ON_TARGET, CELL_PROPERTIES, FLOOR, PLAYER, PLAYER_ON_TARGET,
    TARGET, WALL, BASE_DIR, Direction, Game, GameState, InvalidLevel, Level, load_levels,
)
from boxway.records import (
    Result, Summary,
    best_record, finish_game, is_unlocked, load_results, passed_levels, result_key,
)

if sys.platform == "win32":
    import msvcrt


# Налаштування інтерфейсу
TOP_RESULTS = 5
MAX_NAME_LENGTH = 24
KEY_POLL_INTERVAL = 0.04
PANEL_WIDTH = 50
PAUSE_KEY = "p"
RESTART_KEY = "r"
MENU_KEY = "q"
HELP_KEY = "h"


def make_move_handler(direction: Direction) -> Callable[[Game], bool]:
    """Створює обробник, який пам’ятає напрямок руху."""
    def move(game: Game) -> bool:
        return game.update(direction)
    return move


DIRECTIONS = {
    "w": Direction.UP,
    "a": Direction.LEFT,
    "s": Direction.DOWN,
    "d": Direction.RIGHT,
}
MOVE_HANDLERS = {key: make_move_handler(direction) for key, direction in DIRECTIONS.items()}
ARROWS = {"H": "w", "K": "a", "P": "s", "M": "d"}

RESET = "\033[0m"
WHITE = "\033[97m"
GRAY = "\033[90m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"

SYMBOL_COLORS = {
    WALL: GRAY,
    FLOOR: WHITE,
    TARGET: GREEN,
    PLAYER: BLUE,
    BOX: YELLOW,
    PLAYER_ON_TARGET: BLUE,
    BOX_ON_TARGET: GREEN,
}

USE_ANSI = False


def configure_console() -> None:
    """Налаштовує кодування та підтримку кольорів поточного термінала."""
    global USE_ANSI
    USE_ANSI = sys.stdout.isatty()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.platform == "win32" and USE_ANSI:
        os.system("")


def clear_screen() -> None:
    if USE_ANSI:
        print("\033[2J\033[H", end="", flush=True)


def set_cursor(visible: bool) -> None:
    if USE_ANSI:
        print("\033[?25h" if visible else "\033[?25l", end="", flush=True)


def color_symbol(symbol: str) -> str:
    if not USE_ANSI:
        return symbol
    return SYMBOL_COLORS.get(symbol, WHITE) + symbol + RESET


def format_time(seconds: float) -> str:
    return f"{seconds:.1f} с"


def record_text(record: Result | None) -> str:
    if record is None:
        return "ще немає"
    return f'{record["moves"]} ход. / {format_time(record["seconds"])}'


def read_choice(options: Sequence[str], default: str | None = None) -> str:
    """Зчитує коректний пункт меню; неправильне введення повторюється."""
    while True:
        choice = input("Ваш вибір: ").strip()
        if not choice and default is not None:
            choice = default
        if choice in options:
            return choice
        print("Оберіть один із запропонованих пунктів.")


def wait_enter() -> None:
    input("\nНатисніть Enter для продовження...")


def confirm_action(message: str) -> bool:
    """Показує діалог підтвердження і повертає вибір користувача."""
    clear_screen()
    print(message)
    print("1. Так")
    print("2. Ні (Enter)")
    return read_choice(("1", "2"), default="2") == "1"


class ConsoleView:
    """Відображає стан рушія та зчитує команди користувача."""

    @staticmethod
    def map_lines(game: Game) -> list[str]:
        """Створює рядки поля з кольоровими клітинками, ящиками та гравцем."""
        # Зрізи поля повертають клітинки одного рядка.
        field = game.field
        picture = [
            [str(cell) for cell in field[start:start + field.width]]
            for start in range(0, len(field), field.width)
        ]
        for box in game.boxes.values():
            position = box.position
            picture[position.y][position.x] = str(box)
        position = game.player.position
        picture[position.y][position.x] = str(game.player)
        return ["".join(color_symbol(symbol) for symbol in row) for row in picture]

    def render(self, game: Game, record: Result | None) -> None:
        """Малює ігрове поле, панель стану та підказки керування."""
        level = game.level
        lines = [
            "========== BOXWAY ==========",
            f"Рівень {level.id} — {level.name} | {level.difficulty}",
            f"Автор: {level.author}",
        ]
        lines.extend(self.map_lines(game))
        # Самостійна панель стану: рівень, час, відвідані клітинки, рекорд.
        lines.extend([
            "=" * PANEL_WIDTH,
            f"Рівень: {level.id} | Час: {format_time(game.elapsed_time)}",
            f"Розмір поля: {game.field.width} × {game.field.height} ({len(game.field)} клітинок)",
            f"Відвідано клітинок: {len(game.visited)} | Рекорд: {record_text(record)}",
            "-" * PANEL_WIDTH,
            f"Ходи: {game.moves} | Штовхання: {game.pushes}",
            f"Цілей залишилось: {game.remaining_targets} із {len(game.field.targets)}",
            "",
            "W A S D / стрілки — рух",
            "P — пауза | R — перезапуск | Q — меню | H — довідка",
            game.message or "",
        ])
        if USE_ANSI:
            print(
                "\033[H" + "\n".join("\033[2K" + line for line in lines) + "\033[J",
                end="", flush=True,
            )
        else:
            print("\n".join(lines), flush=True)

    def read_input(self, game: Game, record: Result | None) -> str:
        """Повертає натиснуту клавішу; у Windows оновлює час під час очікування."""
        if sys.platform == "win32" and sys.stdin.isatty():
            last_second = int(game.elapsed_time)

            def refresh_timer() -> None:
                # Вкладена функція пам'ятає останню відображену секунду.
                nonlocal last_second
                second = int(game.elapsed_time)
                if second != last_second:
                    self.render(game, record)
                    last_second = second

            while not msvcrt.kbhit():
                time.sleep(KEY_POLL_INTERVAL)
                refresh_timer()

            key = msvcrt.getwch()
            if key == "\x03":
                raise KeyboardInterrupt
            if key in ("\x00", "\xe0"):
                return ARROWS.get(msvcrt.getwch(), "")
            return key.lower()

        return input("Ваш хід: ").strip().lower()

    def show_help(self) -> None:
        """Показує правила, керування й легенду символів та очікує Enter."""
        clear_screen()
        print("========== ДОВІДКА ==========")
        print("Мета: перемістити всі ящики на цільові клітинки.")
        print("Штовхати можна один ящик за раз, якщо за ним є вільна клітинка.")
        print("Стіни блокують рух. Тягнути ящики не можна.")
        print("Якщо всі ящики на цілях — перемога.")
        print("Ящик у куті з двох стін поза ціллю — поразка.")
        print("\nКерування:")
        print("W, A, S, D / стрілки — рух у чотирьох напрямках.")
        print("P — меню паузи, R — перезапуск, Q — головне меню.")
        print("H — відкрити довідку під час гри.")
        print("У меню введіть номер пункту та натисніть Enter.")
        print("У резервному режимі після команди руху теж потрібен Enter.")
        print("\nПозначення:")
        for symbol, properties in CELL_PROPERTIES.items():
            label = "[пробіл]" if symbol == FLOOR else color_symbol(symbol)
            print(f"{label} — {properties['name']}")
        wait_enter()

    def pause_menu(self, game: Game, record: Result | None) -> str:
        """Показує меню паузи разом із полем і повертає обрану дію."""
        game.pause()
        set_cursor(True)
        while True:
            clear_screen()
            self.render(game, record)
            print("\n========== ПАУЗА ==========")
            print("Час зупинено.")
            print("1. Продовжити (Enter)")
            print("2. Почати рівень заново")
            print("3. Головне меню")
            print("4. Довідка")
            choice = read_choice(("1", "2", "3", "4"), default="1")
            if choice == "1":
                return "resume"
            if choice == "4":
                self.show_help()
            elif choice == "2":
                if confirm_action("Почати рівень заново? Поточні ходи буде втрачено."):
                    return "restart"
            elif choice == "3":
                if confirm_action("Повернутися до меню? Незавершену партію буде втрачено."):
                    return "menu"


def change_player_name(current_name: str) -> str:
    """Повертає нове ім'я або залишає попереднє, якщо введення некоректне."""
    set_cursor(True)
    name = input(f"Ім'я гравця ({current_name}): ").strip()
    if not name:
        return current_name
    if len(name) > MAX_NAME_LENGTH or not name.isprintable():
        print(f"Введіть до {MAX_NAME_LENGTH} звичайних друкованих символів.")
        wait_enter()
        return current_name
    return name


def choose_level(levels: list[Level | InvalidLevel], results: list[Result]) -> int | None:
    clear_screen()
    print("========== ВИБІР РІВНЯ ==========")
    passed = passed_levels(results)
    records = {level.id: best_record(results, level.id) for level in levels}
    for index, level in enumerate(levels, start=1):
        if isinstance(level, InvalidLevel):
            print(f"{index}. {level.name} — ПОМИЛКА ФАЙЛУ")
            continue
        if level.id in passed:
            status = "пройдено"
        elif is_unlocked(levels, index - 1, passed):
            status = "відкрито"
        else:
            status = "закрито"
        print(f"{index}. {level.name} ({level.difficulty}) — {status}")
        print(f"   Автор: {level.author} | Рекорд: {record_text(records[level.id])}")

    print("0. Назад")
    options = [str(i) for i in range(len(levels) + 1)]
    choice = read_choice(options)
    if choice == "0":
        return None
    index = int(choice) - 1

    if isinstance(levels[index], InvalidLevel):
        print(f"Некоректна мапа: {levels[index].path.name}")
        print(levels[index].error)
        wait_enter()
        return None
    if not is_unlocked(levels, index, passed):
        print("Спочатку пройдіть попередній рівень.")
        wait_enter()
        return None
    return index


def table_line(values: Sequence[object], widths: Sequence[int]) -> str:
    return " | ".join(f"{str(value):<{width}}" for value, width in zip(values, widths))


def show_leaderboard(levels: list[Level | InvalidLevel], results: list[Result]) -> None:
    clear_screen()
    print("========== ТАБЛИЦЯ РЕКОРДІВ ==========")
    print(f"Найкращі {TOP_RESULTS} проходжень кожного рівня.")
    print("Сортування: кількість ходів, потім час.\n")
    widths = (5, MAX_NAME_LENGTH, 7, 12)
    if not levels:
        print("Рівні відсутні.")

    for level in levels:
        if isinstance(level, InvalidLevel):
            continue
        print(f"Рівень {level.id}: {level.name}")
        wins = [
            result for result in results
            if result["level_id"] == level.id and result["status"] == GameState.WON.value
        ]
        wins.sort(key=result_key)
        if wins:
            print(table_line(("Місце", "Гравець", "Ходи", "Час"), widths))
            print("-" * (sum(widths) + 3 * (len(widths) - 1)))
            for place, result in enumerate(wins[:TOP_RESULTS], start=1):
                values = (place, result["name"], result["moves"], format_time(result["seconds"]))
                print(table_line(values, widths))
        else:
            print("Рекордів ще немає.")
        print()
    wait_enter()


def play_level(level: Level, results: list[Result], player_name: str,
               view: ConsoleView) -> tuple[Game, Summary] | None:
    """Керує циклом партії: ввід → оновлення стану → вивід."""
    game = Game(level)
    record = best_record(results, level.id)
    clear_screen()
    set_cursor(False)
    view.render(game, record)

    try:
        while not game.finished:
            command = view.read_input(game, record)

            if command == PAUSE_KEY:
                action = view.pause_menu(game, record)
                if action == "menu":
                    return None
                if action == "restart":
                    game = Game(level)
                    game.message = "Рівень перезапущено."
                else:
                    game.resume()
                clear_screen()
                set_cursor(False)
            elif command == HELP_KEY:
                game.pause()
                set_cursor(True)
                view.show_help()
                game.resume()
                clear_screen()
                set_cursor(False)
            elif command in (RESTART_KEY, MENU_KEY):
                game.pause()
                set_cursor(True)
                if command == RESTART_KEY:
                    message = "Почати рівень заново? Поточні ходи буде втрачено."
                else:
                    message = "Повернутися до меню? Незавершену партію буде втрачено."
                if confirm_action(message):
                    if command == MENU_KEY:
                        return None
                    game = Game(level)
                    game.message = "Рівень перезапущено."
                else:
                    game.resume()
                    game.message = "Дію скасовано."
                clear_screen()
                set_cursor(False)
            else:
                handler = MOVE_HANDLERS.get(command)
                if handler is None:
                    game.update(None)
                else:
                    handler(game)

            view.render(game, record)

        summary = finish_game(game, player_name, results)
        return game, summary
    finally:
        set_cursor(True)


def result_screen(levels: list[Level | InvalidLevel], index: int, game: Game,
                  summary: Summary, results: list[Result], view: ConsoleView) -> str:
    """Показує підсумок завершеної партії та повертає наступну дію."""
    result, new_record, save_error = summary
    won = game.state is GameState.WON
    level = levels[index]
    clear_screen()

    if won:
        print("========== ПЕРЕМОГА! ==========")
        print(f"Рівень «{level.name}» пройдено!")
    else:
        print("========== ПОРАЗКА ==========")
        print("Ящик опинився в безвихідному куті.")

    for line in view.map_lines(game):
        print(line)
    print(f'Гравець: {result["name"]}')
    print(f'Ходи: {result["moves"]} | Штовхання: {result["pushes"]}')
    print(f'Час: {format_time(result["seconds"])}')
    print(f"Найкращий результат: {record_text(best_record(results, level.id))}")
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
        print(f"2. Наступний рівень — {levels[index + 1].name} (Enter)")
        options.append("2")
        default = "2"
    elif won:
        print("Вітаємо! Ви дійшли до останнього рівня.")
    print("0. Головне меню")
    return read_choice(options, default=default)


def play_levels(levels: list[Level | InvalidLevel], start_index: int,
                results: list[Result], player_name: str, view: ConsoleView) -> None:
    """Послідовно запускає відкриті рівні та обробляє переходи між ними."""
    index = start_index
    while 0 <= index < len(levels):
        level = levels[index]
        if isinstance(level, InvalidLevel):
            clear_screen()
            print(f"Не вдалося завантажити {level.path.name}:")
            print(level.error)
            wait_enter()
            return
        if not is_unlocked(levels, index, passed_levels(results)):
            print("Рівень закритий. Пройдіть попередній.")
            wait_enter()
            return

        outcome = play_level(level, results, player_name, view)
        if outcome is None:
            return
        game, summary = outcome
        choice = result_screen(levels, index, game, summary, results, view)
        if choice == "0":
            return
        if choice == "2":
            index += 1


def first_unpassed_index(levels: list[Level | InvalidLevel], results: list[Result]) -> int:
    passed = passed_levels(results)
    for index, level in enumerate(levels):
        if level.id not in passed:
            return index
    return 0


def main() -> None:
    """Запускає головне меню та організовує переходи між екранами."""
    view = ConsoleView()
    player_name = "Гравець"
    results, warnings = load_results()
    if warnings:
        print("\n".join(warnings))
        wait_enter()

    while True:
        try:
            levels = load_levels()
        except OSError as error:
            print(f"Не вдалося прочитати папку рівнів: {error}")
            wait_enter()
            levels = []

        passed = passed_levels(results)
        completed = sum(1 for level in levels if level.id in passed)
        clear_screen()
        print("========== BOXWAY ==========")
        print(f"Гравець: {player_name}")
        print(f"Пройдено рівнів: {completed}/{len(levels)}")
        print("\n1. Почати / продовжити гру")
        print("2. Вибір рівня")
        print("3. Таблиця рекордів")
        print("4. Змінити ім'я гравця")
        print("5. Довідка")
        print("0. Вихід")
        if not levels:
            print("\nУ папці levels немає файлів рівнів.")

        choice = read_choice(("0", "1", "2", "3", "4", "5"))
        match choice:
            case "0":
                print("Дякуємо за гру!")
                break
            case "4":
                player_name = change_player_name(player_name)
            case "3":
                show_leaderboard(levels, results)
            case "5":
                view.show_help()
            case "1" | "2" if not levels:
                print("Додайте текстові файли до папки levels.")
                wait_enter()
            case "1":
                play_levels(levels, first_unpassed_index(levels, results), results, player_name, view)
            case "2":
                index = choose_level(levels, results)
                if index is not None:
                    play_levels(levels, index, results, player_name, view)
            case _:
                continue



def configure_logging() -> None:
    """Створює локальний журнал діагностики, якщо доступна папка data."""
    try:
        (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=BASE_DIR / "data" / "game.log",
            encoding="utf-8", level=logging.DEBUG,
            format="%(asctime)s %(levelname)s %(message)s",
        )
    except OSError as error:
        print(f"Не вдалося відкрити журнал налагодження: {error}")


if __name__ == "__main__":
    configure_console()
    configure_logging()
    try:
        logging.info("Гру запущено")
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nГру завершено.")
    finally:
        logging.info("Гру завершено")
        set_cursor(True)
        logging.shutdown()
