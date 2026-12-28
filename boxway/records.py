"""Зчитування і запис результатів, рекорди та прогрес рівнів."""

import logging
import math
from typing import TypedDict

from .engine import BASE_DIR, Game, GameState, InvalidLevel, Level

RESULTS_FILE = BASE_DIR / "data" / "results.txt"
logger = logging.getLogger(__name__)


class Result(TypedDict):
    level_id: str
    name: str
    status: str
    moves: int
    pushes: int
    seconds: float


Summary = tuple[Result, bool, str | None]


def load_results() -> tuple[list[Result], list[str]]:
    """Читає журнал завершених партій. Відсутній файл — нова гра."""
    results: list[Result] = []
    warnings: list[str] = []

    try:
        with open(RESULTS_FILE, "r", encoding="utf-8") as file:
            for number, line in enumerate(file, start=1):
                line = line.strip()
                if not line:
                    continue

                parts = line.split("\t")
                try:
                    level_id, name, status, moves_text, pushes_text, seconds_text = parts
                    moves = int(moves_text)
                    pushes = int(pushes_text)
                    seconds = float(seconds_text)
                    if (
                        not level_id or not name or status not in (GameState.WON.value, GameState.LOST.value)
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


def save_result(result: Result) -> str | None:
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
        logger.warning("Помилка збереження результату: %s", error)
        return f"Помилка збереження результату: {error}"
    return None


def result_key(result: Result) -> tuple[int, float]:
    """Менше ходів — кращий результат; за рівності — менше часу."""
    return result["moves"], result["seconds"]


def best_record(results: list[Result], level_id: str) -> Result | None:
    best: Result | None = None
    for result in results:
        if result["level_id"] == level_id and result["status"] == GameState.WON.value:
            if best is None or result_key(result) < result_key(best):
                best = result
    return best


def finish_game(game: Game, player_name: str, results: list[Result]) -> Summary:
    """Зберігає завершену партію й повертає результат, ознаку рекорду і помилку."""
    if not game.finished:
        raise ValueError("Партія ще не завершена")
    level_id = game.level.id
    old_record = best_record(results, level_id)
    result: Result = {
        "level_id": level_id,
        "name": player_name,
        "status": game.state.value,
        "moves": game.moves,
        "pushes": game.pushes,
        "seconds": round(game.elapsed_time, 3),
    }

    new_record = game.state is GameState.WON and (
        old_record is None or result_key(result) < result_key(old_record)
    )
    results.append(result)
    save_error = save_result(result)
    return result, new_record, save_error


def passed_levels(results: list[Result]) -> set[str]:
    # Множина пройдених рівнів відновлюється з файла результатів.
    return {result["level_id"] for result in results if result["status"] == GameState.WON.value}


def is_unlocked(levels: list[Level | InvalidLevel], index: int, passed: set[str]) -> bool:
    if index == 0:
        return True
    return levels[index].id in passed or levels[index - 1].id in passed


