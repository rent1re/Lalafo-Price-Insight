"""ml/analyze_survey.py on a made-up five-row export: checks counting, not findings."""

import csv
import sys
from pathlib import Path

ML = Path(__file__).resolve().parents[2] / "ml"
sys.path.insert(0, str(ML))
import analyze_survey as survey  # noqa: E402

HEADERS = [
    "Отметка времени",
    "Размещали ли вы когда-нибудь объявления о продаже товаров в интернете?",
    "На каких площадках?",
    "Как определяли цену?",
    "Насколько сложно вам было определить подходящую цену товара?",
    "Сколько времени вы тратили на определение цены перед размещением объявления?",
    "Возникали ли у вас следующие ситуации?",
    "Расскажите о случае, когда вам было сложно определить цену товара при продаже.",
    "Было бы вам полезно получать рекомендацию рыночной цены автоматически при создании объявления?",
    "Что вы хотели бы видеть в такой рекомендации?",
]
ROWS = [
    ["1", "Да", "Lalafo, Telegram", "Сравнивал похожие объявления", "4", "5–15 минут",
     "Продал товар дешевле, чем мог бы, Приходилось несколько раз менять цену",
     "Продавал ноутбук, поставил цену как у соседа, звонил +996 555 123 456",
     "Да", "Среднюю рыночную цену, Цену для быстрой продажи"],
    ["2", "Да", "Instagram", "Устанавливал цену наугад", "5", "Менее 5 минут",
     "Товар долго не продавался из-за высокой цены", "Не помню", "Возможно",
     "Похожие объявления для сравнения"],
    ["3", "Нет, но планирую", "Не размещал", "Спрашивал знакомых", "3", "Не тратил время",
     "Не сталкивался", "", "Нет", "Рекомендуемый диапазон цен"],
    ["4", "Да", "Lalafo, Барахолка в чате", "Сравнивал похожие объявления, Спрашивал знакомых",
     "2", "Более 30 минут", "Сомневался в правильности установленной цены",
     "Телефон отдал за полцены, потом увидел такие же дороже, пишите a@b.kg", "Да",
     "Среднюю рыночную цену, Рекомендуемый диапазон цен"],
    ["5", "Нет", "", "", "", "", "", "", "Возможно", ""],
]


def write(path: Path, rows) -> Path:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADERS)
        w.writerows(rows)
    return path


def run(tmp_path, rows) -> str:
    out = tmp_path / "summary.md"
    assert survey.main([str(write(tmp_path / "export.csv", rows)), "--out", str(out)]) == 0
    return out.read_text(encoding="utf-8")


def test_options_with_commas_are_found_as_substrings():
    found = survey.multi_choice(ROWS[0][6], survey.SITUATIONS.options)
    assert found == ["Продал товар дешевле, чем мог бы", "Приходилось несколько раз менять цену"]
    assert survey.multi_choice("Lalafo, Барахолка в чате", survey.PLATFORMS.options) == [
        "Lalafo", survey.OTHER
    ]
    assert survey.single_choice("Нет но планирую", survey.POSTED.options) == "Нет, но планирую"
    assert survey.single_choice("5-15 минут", survey.TIME.options) == "5–15 минут"


def test_five_row_export(tmp_path):
    md = run(tmp_path, ROWS)
    assert "**Респондентов: 5.**" in md and "доли ориентировочные" in md
    assert "**Продавцов: 3.**" in md and "Исключено ответов: 2." in md
    assert "не репрезентативна" in md and "Сумм потерь в опросе нет" in md
    assert "| Да | 3 | 60% |" in md  # first question counts everyone
    assert "| Lalafo | 2 | 67% |" in md  # sellers only
    assert "**Среднее: 3,67 из 5.**" in md
    assert "Оценили сложность на 4–5: 2 из 3 (67%)." in md
    assert "| Продал товар дешевле, чем мог бы | 1 | 33% |" in md
    assert "Сталкивались хотя бы с одной проблемой: 3 из 3 (100%)." in md
    assert "**«Да» или «Возможно»: 3 из 3 (100%).**" in md
    assert "Не помню" not in md  # too short to quote
    assert "[телефон скрыт]" in md and "[email скрыт]" in md and "555 123" not in md


def test_semicolon_separated_options():
    answer = "Продал товар дешевле, чем мог бы;Товар долго не продавался из-за высокой цены"
    assert survey.multi_choice(answer, survey.SITUATIONS.options) == [
        "Продал товар дешевле, чем мог бы",
        "Товар долго не продавался из-за высокой цены",
    ]
    assert survey.multi_choice("Lalafo; Telegram", survey.PLATFORMS.options) == ["Telegram", "Lalafo"]


def test_empty_and_header_only_files_promise_nothing(tmp_path):
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    out = tmp_path / "s.md"
    survey.main([str(empty), "--out", str(out)])
    md = out.read_text(encoding="utf-8")
    assert "Респондентов: 0. Ожидаем ответы." in md and "%" not in md
    assert "Ожидаем ответы" in run(tmp_path, []) and "%" not in run(tmp_path, [])


def test_until_keeps_only_the_pilot_answers():
    rows = [
        {"Отметка времени": "2026/12/16 6:00:05 PM GMT+6"},
        {"Отметка времени": "2026/12/16 9:24:57 PM GMT+6"},
        {"Отметка времени": "2026/12/16 9:47:40 PM GMT+6"},
        {"Отметка времени": ""},
    ]
    from datetime import datetime

    kept, dropped = survey.until(rows, datetime(2026, 12, 16, 21, 30))
    assert [r["Отметка времени"][11:18] for r in kept] == ["6:00:05", "9:24:57"] and dropped == 2


def test_pilot_note_is_in_the_summary(tmp_path):
    path = tmp_path / "survey.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(HEADERS)
        for row in ROWS:
            writer.writerow(["2026/12/16 6:00:05 PM GMT+6", *row[1:]])
        writer.writerow(["2026/12/16 11:00:00 PM GMT+6", *ROWS[0][1:]])
    out = tmp_path / "summary.md"
    survey.main([str(path), "--out", str(out), "--until", "2026-12-16 21:30"])
    text = out.read_text(encoding="utf-8")
    assert "**Респондентов: 5 (n = 5, пилотный опрос).**" in text
    assert "Более поздние ответы (1) в выводах не используются" in text
