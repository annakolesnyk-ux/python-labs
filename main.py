
# BoxWay — лабораторна робота №1
# Класична логічна гра Sokoban

import msvcrt
import sys
import time


# ==================================================
# 1. ІГРОВЕ ПОЛЕ ТА ПОЧАТКОВІ ДАНІ
# ==================================================

level = [
    "########",
    "#      #",
    "#  .   #",
    "#      #",
    "#      #",
    "#      #",
    "########"
]

HEIGHT = len(level)
WIDTH = len(level[0])

START_PLAYER_ROW = 4
START_PLAYER_COL = 3

START_BOXES = [[3, 3]]

player_row = START_PLAYER_ROW
player_col = START_PLAYER_COL
boxes = [box.copy() for box in START_BOXES]

game_running = True
move_count = 0
start_time = time.perf_counter()
last_message = None


# ==================================================
# 2. НАЛАШТУВАННЯ КОНСОЛІ
# ==================================================

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

RESET = "\033[0m"
WHITE = "\033[97m"
GRAY = "\033[90m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
RED = "\033[91m"


def color_symbol(symbol):
    """Повертає символ клітинки з відповідним кольором."""

    colors = {
        "#": GRAY,
        ".": GREEN,
        "@": BLUE,
        "$": YELLOW,
        "*": GREEN,
        "+": BLUE,
        " ": WHITE
    }

    return colors.get(symbol, WHITE) + symbol + RESET


# ==================================================
# 3. КОНСОЛЬНИЙ РЕНДЕР
# ==================================================

def print_field():
    """Перемальовує ігрове поле на тому самому місці."""

    elapsed_time = time.perf_counter() - start_time

    print("\033[H", end="")

    print("\033[2K========== BOXWAY ==========")

    for row in range(HEIGHT):
        line = ""

        for col in range(WIDTH):

            if row == player_row and col == player_col:
                if level[row][col] == ".":
                    symbol = "+"
                else:
                    symbol = "@"

            elif [row, col] in boxes:
                if level[row][col] == ".":
                    symbol = "*"
                else:
                    symbol = "$"

            else:
                symbol = level[row][col]

            line += color_symbol(symbol)

        print("\033[2K" + line)

    print("\033[2K" + "=" * 28)
    print("\033[2KКерування: W A S D або стрілки")
    print("\033[2KR — перезапуск | Q — вихід")
    print("\033[2KКількість ходів: {}".format(move_count))
    print("\033[2KЧас гри: {:.1f} с".format(elapsed_time))

    if last_message is None:
        print("\033[2K")
    else:
        print("\033[2K" + last_message)

    print("\033[2KВаш хід: ", end="", flush=True)


# ==================================================
# 4. ПЕРЕВІРКА КООРДИНАТ І СТІН
# ==================================================

def is_inside(row, col):
    """Перевіряє, чи перебувають координати в межах поля."""

    if row < 0 or row >= HEIGHT:
        return False

    if col < 0 or col >= WIDTH:
        return False

    return True


def is_wall(row, col):
    """Перевіряє, чи є клітинка стіною або межею поля."""

    if not is_inside(row, col):
        return True

    return level[row][col] == "#"


# ==================================================
# 5. ПЕРЕМІЩЕННЯ ГРАВЦЯ ТА ЯЩИКІВ
# ==================================================

def move_player(direction):
    """Обробляє рух гравця та штовхання ящиків."""

    global player_row, player_col, last_message

    moves = {
        "w": (-1, 0),
        "s": (1, 0),
        "a": (0, -1),
        "d": (0, 1)
    }

    if direction not in moves:
        last_message = "Невідома команда!"
        return False

    row_change, col_change = moves[direction]

    new_row = player_row + row_change
    new_col = player_col + col_change

    # Перевірка меж поля
    if not is_inside(new_row, new_col):
        last_message = "Ви не можете вийти за межі поля."
        return False

    # Перевірка стіни
    if level[new_row][new_col] == "#":
        last_message = "Рух неможливий: попереду стіна."
        return False

    # Перевірка наявності ящика
    if [new_row, new_col] in boxes:

        box_new_row = new_row + row_change
        box_new_col = new_col + col_change

        # Перевірка меж для ящика
        if not is_inside(box_new_row, box_new_col):
            last_message = "Ящик неможливо перемістити."
            return False

        # Перевірка стіни за ящиком
        if level[box_new_row][box_new_col] == "#":
            last_message = "Ящик неможливо перемістити."
            return False

        # Перевірка іншого ящика
        if [box_new_row, box_new_col] in boxes:
            last_message = "Ящик неможливо перемістити."
            return False

        # Переміщення ящика
        boxes.remove([new_row, new_col])
        boxes.append([box_new_row, box_new_col])

        last_message = "Ящик переміщено."

    else:
        last_message = None

    # Переміщення гравця
    player_row = new_row
    player_col = new_col

    return True


# ==================================================
# 6. ПЕРЕВІРКА ПЕРЕМОГИ
# ==================================================

def check_win():
    """Перевіряє, чи всі ящики розташовані на цілях."""

    if len(boxes) == 0:
        return False

    for box in boxes:

        row, col = box

        if level[row][col] != ".":
            return False

    else:
        return True


# ==================================================
# 7. ПЕРЕВІРКА ПРОГРАШУ (DEADLOCK)
# ==================================================

def check_loss():
    """Перевіряє, чи опинився ящик у безвихідному куті."""

    for box in boxes:

        row, col = box

        # Ящик на цілі не вважається програшем
        if level[row][col] == ".":
            continue

        # Перевірка стін навколо ящика
        wall_up = is_wall(row - 1, col)
        wall_down = is_wall(row + 1, col)
        wall_left = is_wall(row, col - 1)
        wall_right = is_wall(row, col + 1)

        # Дві суміжні стіни утворюють кут
        if ((wall_up or wall_down)
                and (wall_left or wall_right)):
            return True

    return False


# ==================================================
# 8. ПЕРЕЗАПУСК ГРИ
# ==================================================

def restart_game():
    """Відновлює початковий стан гри."""

    global player_row, player_col, boxes
    global start_time, last_message, move_count

    player_row = START_PLAYER_ROW
    player_col = START_PLAYER_COL

    boxes = [box.copy() for box in START_BOXES]

    start_time = time.perf_counter()
    move_count = 0
    last_message = "Гру перезапущено!"


# ==================================================
# 9. ЗЧИТУВАННЯ КЛАВІШ
# ==================================================

def read_key():
    """Зчитує клавішу без натискання Enter."""

    key = msvcrt.getwch()

    if key == "\x00" or key == "\xe0":

        arrow = msvcrt.getwch()

        arrows = {
            "H": "w",
            "P": "s",
            "K": "a",
            "M": "d"
        }

        if arrow in arrows:
            return arrows[arrow]

        return ""

    return key.lower()


# ==================================================
# 10. ГОЛОВНА ФУНКЦІЯ
# ==================================================

def main():
    """Запускає основний ігровий цикл."""

    global game_running, move_count, last_message

    # Лічильник ходів із використанням nonlocal
    def create_move_counter():

        count = 0

        def increment():
            nonlocal count
            count += 1
            return count

        return increment

    increment_move = create_move_counter()

    game_running = True
    move_count = 0

    # Очищення консолі та приховування курсора
    print("\033[2J\033[H\033[?25l", end="", flush=True)

    last_message = "Перемістіть усі ящики на цілі!"
    print_field()

    while game_running:

        # Перевірка перемоги
        if check_win():
            last_message = "Вітаємо! Ви перемогли!"
            print_field()
            break

        # Перевірка програшу
        if check_loss():
            last_message = "Ви програли! Ящик опинився у безвихідному положенні."
            print_field()
            break

        command = read_key()

        if command == "q":
            last_message = "Гру завершено."
            print_field()
            break

        elif command == "r":
            restart_game()
            increment_move = create_move_counter()

        elif command in ("w", "a", "s", "d"):

            if move_player(command):
                move_count = increment_move()

        else:
            last_message = "Невідома команда!"

        print_field()

    # Повернення курсора після завершення гри
    print("\033[?25h", end="", flush=True)


# ==================================================
# 11. ЗАПУСК ПРОГРАМИ
# ==================================================

if __name__ == "__main__":

    try:
        main()

    except KeyboardInterrupt:
        print("\033[?25h", end="")
        print("\nГру перервано.")
