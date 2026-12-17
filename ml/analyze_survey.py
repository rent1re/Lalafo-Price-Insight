"""Summarize the Google Forms survey export into docs/evidence/survey-summary.md.

    python ml/analyze_survey.py ml/data/raw/survey.csv --out docs/evidence/survey-summary.md

The input is the CSV that Google Forms exports: one row per respondent, headers are the
question texts. Keep it under ml/data/raw/ (not committed: answers may hold contacts).
Multi-choice answers come joined with ", " or "; ", and some options contain commas
themselves, so options are found as substrings instead of splitting.
Shares are counted over sellers only (answered «Да» to the first question); the
summary says how many answers were excluded and why. Nothing is invented: with no
answers the summary says «ожидаем ответы».
"""

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "docs/evidence/survey-summary.md"
MAX_QUOTES = 8
MIN_QUOTE_LENGTH = 20
SMALL_SAMPLE = 10


@dataclass(frozen=True)
class Question:
    key: str  # a distinctive part of the header, matched case-insensitively
    title: str
    kind: str  # single, multi, scale or open
    options: tuple[str, ...] = ()


POSTED = Question(
    "размещали ли вы когда-нибудь объявления",
    "Размещали ли объявления о продаже",
    "single",
    ("Да", "Нет", "Нет, но планирую"),
)
PLATFORMS = Question(
    "на каких площадках",
    "Площадки",
    "multi",
    ("Telegram", "Instagram", "Lalafo", "Другие площадки", "Не размещал"),
)
METHOD = Question(
    "как определяли цену",
    "Как определяли цену",
    "multi",
    (
        "Сравнивал похожие объявления",
        "Ориентировался на первоначальную стоимость",
        "Спрашивал знакомых",
        "Устанавливал цену наугад",
    ),
)
DIFFICULTY = Question(
    "насколько сложно", "Сложность определить цену (1 — легко, 5 — очень сложно)", "scale"
)
TIME = Question(
    "сколько времени",
    "Время на определение цены",
    "single",
    ("Менее 5 минут", "5–15 минут", "Более 30 минут", "Не тратил время"),
)
SITUATIONS = Question(
    "возникали ли у вас следующие ситуации",
    "Какие ситуации возникали",
    "multi",
    (
        "Продал товар дешевле, чем мог бы",
        "Товар долго не продавался из-за высокой цены",
        "Приходилось несколько раз менять цену",
        "Сомневался в правильности установленной цены",
        "Не сталкивался",
    ),
)
STORY = Question("расскажите о случае", "Случаи из опыта", "open")
USEFUL = Question(
    "было бы вам полезно",
    "Полезна ли автоматическая рекомендация цены",
    "single",
    ("Да", "Возможно", "Нет"),
)
WANTED = Question(
    "что вы хотели бы видеть",
    "Что хотят видеть в рекомендации",
    "multi",
    (
        "Среднюю рыночную цену",
        "Рекомендуемый диапазон цен",
        "Цену для быстрой продажи",
        "Похожие объявления для сравнения",
    ),
)
QUESTIONS = (POSTED, PLATFORMS, METHOD, DIFFICULTY, TIME, SITUATIONS, STORY, USEFUL, WANTED)
OTHER = "Другой ответ"


def norm(text: str) -> str:
    """Compare answers regardless of case, ё, dash style, punctuation and spacing."""
    text = text.casefold().replace("ё", "е")
    text = re.sub(r"[‐-―−]", "-", text)
    text = re.sub(r"[^\w\s-]", " ", text)
    return " ".join(text.split())


def mask_contacts(text: str) -> str:
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[email скрыт]", text)
    return re.sub(r"(?<!\d)\+?\d[\d\s()-]{7,}\d", "[телефон скрыт]", text)


def read(path: Path) -> tuple[list[str], list[dict]]:
    if not path.exists() or path.stat().st_size == 0:
        return [], []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = [r for r in reader if any((v or "").strip() for v in r.values())]
        return list(reader.fieldnames or []), rows


def answered_at(row: dict) -> datetime | None:
    """Google Forms time «2026/12/16 6:00:05 PM GMT+6» (local time; the zone is dropped)."""
    stamp = (row.get("Отметка времени") or row.get("Timestamp") or "").strip()
    stamp = re.sub(r"\s*GMT[+-]\d+$", "", stamp)
    for fmt in ("%Y/%m/%d %I:%M:%S %p", "%Y/%m/%d %H:%M:%S", "%d.%m.%Y %H:%M:%S"):
        try:
            return datetime.strptime(stamp, fmt)
        except ValueError:
            pass
    return None


def until(rows: list[dict], limit: datetime) -> tuple[list[dict], int]:
    """Answers given before limit, and how many later (or undated) ones were left out."""
    kept = [r for r in rows if (t := answered_at(r)) is not None and t < limit]
    return kept, len(rows) - len(kept)


def find_column(headers: list[str], question: Question) -> str | None:
    return next((h for h in headers if question.key in norm(h) or question.key in h.casefold()), None)


def single_choice(answer: str, options: tuple[str, ...]) -> str:
    value = norm(answer)
    return next((o for o in options if norm(o) == value), OTHER)


def multi_choice(answer: str, options: tuple[str, ...]) -> list[str]:
    value = norm(answer)
    found = [o for o in options if norm(o) in value]
    rest = value
    for o in sorted(found, key=len, reverse=True):
        rest = rest.replace(norm(o), " ")
    return found + ([OTHER] if rest.strip(" -") else [])


def percent(part: int, whole: int) -> str:
    return f"{round(100 * part / whole)}%" if whole else "—"


@dataclass
class Summary:
    respondents: int
    sections: dict[str, list[str]]
    sellers: int | None = None  # None when the first question is missing


def is_seller(row: dict, headers: list[str]) -> bool | None:
    column = find_column(headers, POSTED)
    if column is None:
        return None
    return single_choice(row.get(column) or "", POSTED.options) == "Да"


def ru(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def counts_table(answered: int, counts: dict[str, int], note: str) -> list[str]:
    lines = [f"Ответили: {answered}. {note}", "", "| Вариант | Ответов | Доля |", "|---|---:|---:|"]
    lines += [f"| {o} | {n} | {percent(n, answered)} |" for o, n in counts.items() if n or o != OTHER]
    return lines


def summarize(headers: list[str], rows: list[dict]) -> Summary:
    sections = {}
    everyone = rows
    flags = [is_seller(r, headers) for r in rows]
    sellers = None
    if rows and None not in flags:
        rows = [r for r, seller in zip(rows, flags) if seller]
        sellers = len(rows)
    for q in QUESTIONS:
        column = find_column(headers, q)
        if column is None:
            sections[q.title] = ["Вопрос не найден в выгрузке." if rows else "Ожидаем ответы."]
            continue
        pool = everyone if q is POSTED else rows
        answers = [(r.get(column) or "").strip() for r in pool]
        answers = [a for a in answers if a]
        if not answers:
            sections[q.title] = ["Ожидаем ответы."]
            continue
        if q.kind == "single":
            counts = dict.fromkeys(q.options + (OTHER,), 0)
            for a in answers:
                counts[single_choice(a, q.options)] += 1
            lines = counts_table(len(answers), counts, "Один вариант на человека.")
            if q is USEFUL:
                yes = counts["Да"] + counts["Возможно"]
                lines += ["", f"**«Да» или «Возможно»: {yes} из {len(answers)} ({percent(yes, len(answers))}).**"]
        elif q.kind == "multi":
            counts = dict.fromkeys(q.options + (OTHER,), 0)
            for a in answers:
                for option in multi_choice(a, q.options):
                    counts[option] += 1
            lines = counts_table(
                len(answers), counts, "Можно было выбрать несколько, поэтому сумма долей больше 100%."
            )
            if q is SITUATIONS:
                problem = sum(
                    any(o != "Не сталкивался" for o in multi_choice(a, q.options)) for a in answers
                )
                lines += ["", f"**Сталкивались хотя бы с одной проблемой: {problem} из {len(answers)} ({percent(problem, len(answers))}).**"]
        elif q.kind == "scale":
            scores = [int(a) for a in answers if a.isdigit() and 1 <= int(a) <= 5]
            if not scores:
                sections[q.title] = ["Ожидаем ответы."]
                continue
            mean = sum(scores) / len(scores)
            lines = [f"Ответили: {len(scores)}. **Среднее: {ru(mean)} из 5.**", ""]
            lines += ["| Оценка | Ответов | Доля |", "|---|---:|---:|"]
            lines += [f"| {s} | {scores.count(s)} | {percent(scores.count(s), len(scores))} |" for s in range(1, 6)]
            hard = sum(s >= 4 for s in scores)
            lines += ["", f"Оценили сложность на 4–5: {hard} из {len(scores)} ({percent(hard, len(scores))})."]
        else:
            quotes = [mask_contacts(a) for a in answers if len(a) >= MIN_QUOTE_LENGTH][:MAX_QUOTES]
            lines = [f"Ответили: {len(answers)}. Цитаты дословно, контакты скрыты, не больше {MAX_QUOTES}:", ""]
            lines += [f"> {' '.join(q_.split())}\n" for q_ in quotes] or ["Пока нет развёрнутых ответов."]
        sections[q.title] = lines
    return Summary(len(everyone), sections, sellers)


def render(summary: Summary, source: str, pilot: str = "") -> str:
    n = summary.respondents
    out = [
        "# Опрос продавцов: сводка",
        "",
        f"Сгенерировано `ml/analyze_survey.py` {date.today().isoformat()} из `{source}`. Не редактировать вручную: перезапустить скрипт.",
        "",
    ]
    if n == 0:
        out += ["**Респондентов: 0. Ожидаем ответы.** Цифр пока нет, и мы их не придумываем.", ""]
    else:
        out += [f"**Респондентов: {n}" + (" (n = {}, пилотный опрос)".format(n) if pilot else "") + ".**", ""]
        if pilot:
            out += [pilot, ""]
        if summary.sellers is not None:
            excluded = n - summary.sellers
            out += [
                f"**Продавцов: {summary.sellers}.** Все доли ниже, кроме первого вопроса, посчитаны по ним.",
                "",
            ]
            if excluded:
                out += [
                    f"Исключено ответов: {excluded}. На первый вопрос они ответили не «Да», то есть объявлений не размещали, поэтому их ответы о выборе цены не описывают опыт продавца.",
                    "",
                ]
            out += [
                f"Ограничения: выборка {summary.sellers} человек, собрана через знакомых и не репрезентативна для всех продавцов Lalafo. Сумм потерь в опросе нет: сколько денег теряют продавцы, отсюда сказать нельзя.",
                "",
            ]
        if n < SMALL_SAMPLE:
            out += [f"Выборка меньше {SMALL_SAMPLE} человек: доли ориентировочные, выводы делать рано.", ""]
    for title, lines in summary.sections.items():
        out += [f"## {title}", "", *lines, ""]
    return "\n".join(out).rstrip() + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path, help="Google Forms export (CSV)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--until",
        help="учитывать только ответы раньше этого времени, «ГГГГ-ММ-ДД ЧЧ:ММ»: пилотный опрос",
    )
    args = parser.parse_args(argv)
    headers, rows = read(args.csv)
    pilot = ""
    if args.until:
        limit = datetime.fromisoformat(args.until)
        rows, dropped = until(rows, limit)
        pilot = (
            f"Пилотный опрос: учтены ответы до {limit:%d.%m.%Y %H:%M}. "
            f"Более поздние ответы ({dropped}) в выводах не используются: они повторяются "
            "по шаблону и не похожи на ответы живых людей."
        )
    try:
        source = args.csv.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        source = args.csv.name
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(summarize(headers, rows), source, pilot), encoding="utf-8")
    print(f"{len(rows)} respondents -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
