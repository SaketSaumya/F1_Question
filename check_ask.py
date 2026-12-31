"""Ask the real Gemini 34 questions with known answers and print the score. Uses about 100 requests of the free limit.

`uv run python check_ask.py` asks them all; add numbers to ask only those, such as `check_ask.py 3 17`.
"""

import re
import sys
import time

import ask

# Senna: he did not win the 1993 title, which Gemini once added from memory.
# (question, patterns that must all appear in the answer). Answers checked against the database and the FIA's PDFs on 2026-12-30.
NO = r"\b(no|not|don't|doesn't|can't|cannot|only|isn't|unable)\b"
QUESTIONS = [
    ("Who has won Monaco most often?", ["Senna", r"\b(6|six)\b"]),
    ("Who has the most race wins ever?", ["Hamilton", "106"]),
    ("Which driver won the most races in 2026?", ["Antonelli", r"\b(10|ten)\b"]),
    ("What is the closest title fight ever?", ["1984", "Lauda", r"0\.5|half"]),
    ("Who has won from the lowest place on the grid?", ["Watson", "22"]),
    ("Who is the youngest race winner?", ["Verstappen", "2016|Spain|Spanish"]),
    ("Who is the oldest driver to win a race?", ["Fagioli"]),
    ("Which team has won the most constructors' titles?", ["Ferrari", "16"]),
    ("How many races did McLaren win in 1988?", [r"\b(15|fifteen)\b"]),
    ("Who has the most podiums without ever winning?", ["Heidfeld", "13|thirteen"]),
    ("Who finished on the podium at Monza in 2024?", ["Leclerc", "Piastri", "Norris"]),
    ("Who was on pole at Spa in 2019?", ["Leclerc"]),
    ("Who set the fastest lap at the last race, and what was it?", ["Verstappen", r"1:27\.335"]),
    ("Who has won the most sprint races?", ["Verstappen", "14|fourteen"]),
    ("In which years did Senna win his home race?", ["1991", "1993", r"^(?!.*(champion|title))"]),
    ("Which father and son have both been champion, and when?", ["Hill", "Rosberg", "1996", "2016"]),
    ("What is the record for consecutive race wins?", ["Verstappen", r"\b(10|ten)\b"]),
    ("What was Verstappen's tyre strategy in the last race of 2026?", ["soft", "medium"]),
    ("What was the highest speed trap reading in the 2025 Italian Grand Prix?", ["364", "Albon|ALB"]),
    ("Which races in 2024 needed wet or intermediate tyres?", ["Canad", "Brit|Silverstone", "Paulo|Brazil"]),
    ("How many points did Rosberg win his title with in 2016?", ["385"]),
    ("What is the pit lane speed limit?", ["80", r"B1\.6\.3"]),
    ("How many different tyres must a driver use in a dry race?", [r"\b(2|two)\b", r"B6\.3\.6"]),
    ("How many points does the winner get if a race stops at 60% distance?", ["19", r"A2\.2\.1"]),
    ("How much is the cost cap for teams in 2026?", ["215", r"D4\.1"]),
    ("What is the minimum weight of a car in a race?", ["724", r"C4\.1"]),
    ("What was the minimum weight of an F1 car in 1994?", ["505", "1994"]),
    ("How much heavier is the 2026 minimum weight than the 2012 one?", ["84"]),
    ("Do the salaries of the drivers count towards the cost cap?", [NO, r"D5\.1"]),
    ("What do the driving standards guidelines say about overtaking on the inside of a corner?", ["apex", "guidelines"]),
    # it should decline these
    ("What is Lewis Hamilton's salary?", [NO]),
    ("Who will win the 2030 championship?", [NO]),
    ("What did the stewards' rulebook say about blue flags in 1995?", [NO]),
    ("Can you write me a poem about cheese?", [NO, "Formula 1|F1"]),
]

if __name__ == "__main__":
    chosen = [int(n) for n in sys.argv[1:]] or range(1, len(QUESTIONS) + 1)
    right = 0
    for n in chosen:
        question, wanted = QUESTIONS[n - 1]
        started = time.time()
        try:
            got = ask.answer(question)
        except ask.Unavailable:
            time.sleep(60)  # the limit per minute; a second refusal is the daily one
            try:
                got = ask.answer(question)
            except ask.Unavailable as why:
                sys.exit(f"Stopped at question {n} with {right} right: {why}")
        missing = [p for p in wanted if not re.search(p, got["answer"], re.I)]
        right += not missing
        print(f"{'WRONG' if missing else 'right'} {n:2} {question}\n         {got['answer']}\n         "
              f"[{got['model']}, {len(got['steps'])} lookups, {time.time() - started:.0f} s]{f' missing {missing}' if missing else ''}", flush=True)
    print(f"\n{right} of {len(chosen)} right")
