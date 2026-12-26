import math
import random

from app import db
from app.knowledge import DEFAULTS, trace

STUDENTS = 500
ANSWERS = 10
SEED = 7
MIN_REAL_ANSWERS = 200


def baseline(answers):
    correct = 0
    predictions = []
    for attempts, answer in enumerate(answers):
        predictions.append((correct + 1) / (attempts + 2))
        correct += answer
    return predictions


def brier(predictions, answers):
    return sum((p - answer) ** 2 for p, answer in zip(predictions, answers, strict=True)) / len(answers)


def log_loss(predictions, answers, epsilon=1e-15):
    total = 0
    for p, answer in zip(predictions, answers, strict=True):
        p = min(max(p, epsilon), 1 - epsilon)
        total -= math.log(p if answer else 1 - p)
    return total / len(answers)


def learning_student(rng, params=DEFAULTS):
    known = rng.random() < params.initial
    answers = []
    for _ in range(ANSWERS):
        answers.append(rng.random() < (1 - params.slip if known else params.guess))
        known = known or rng.random() < params.learn
    return answers


def steady_student(rng):
    ability = rng.random()
    return [rng.random() < ability for _ in range(ANSWERS)]


def synthetic(student):
    rng = random.Random(SEED)
    return [student(rng) for _ in range(STUDENTS)]


def real_sequences():
    if not (db.data_dir() / "studyai.db").exists():
        return []
    db.init()
    sequences = {}
    for row in db.quiz_history():
        sequences.setdefault((row["lecture_id"], row["concept"]), []).append(row)
    return list(sequences.values())


def logged_predictions(rows):
    steps = trace([row["correct"] for row in rows])
    return [
        step["predicted"] if row["predicted"] is None else row["predicted"]
        for row, step in zip(rows, steps, strict=True)
    ]


def compare(sequences, model_predictions):
    answers = [answer for sequence in sequences for answer in sequence]
    predictions = {
        "BKT": [p for sequence in model_predictions for p in sequence],
        "Smoothed accuracy": [p for sequence in sequences for p in baseline(sequence)],
    }
    return {name: {"brier": brier(p, answers), "log_loss": log_loss(p, answers)} for name, p in predictions.items()}


def compare_synthetic(student):
    sequences = synthetic(student)
    return compare(sequences, [[step["predicted"] for step in trace(answers)] for answers in sequences])


def show(title, scores):
    print(f"\n{title}")
    print(f"{'Method':<20}{'Brier':>8}{'Log loss':>10}")
    for name, row in scores.items():
        print(f"{name:<20}{row['brier']:>8.3f}{row['log_loss']:>10.3f}")


def main():
    print(f"Synthetic answers: {STUDENTS} made-up students, {ANSWERS} answers each. Lower is better.")
    show("Students who learn the way BKT assumes", compare_synthetic(learning_student))
    show("Students whose ability never changes", compare_synthetic(steady_student))

    rows = real_sequences()
    count = sum(len(sequence) for sequence in rows)
    print(f"\nReal answers saved on this computer: {count} across {len(rows)} concepts")
    if count < MIN_REAL_ANSWERS:
        print(f"Not enough to compare the two methods (needs at least {MIN_REAL_ANSWERS}).")
        return
    sequences = [[row["correct"] for row in sequence] for sequence in rows]
    show("Your answers, fixed parameters", compare(sequences, [logged_predictions(sequence) for sequence in rows]))


if __name__ == "__main__":
    main()
