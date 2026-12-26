import math

import pytest

from app import db
from app.knowledge import DEFAULTS, predict_next
from eval import knowledge


def test_smoothed_accuracy_uses_only_past_answers():
    assert knowledge.baseline([True, True, False]) == pytest.approx([1 / 2, 2 / 3, 3 / 4])


def test_scores_by_hand():
    assert knowledge.brier([0.8, 0.4], [True, False]) == pytest.approx((0.04 + 0.16) / 2)
    assert knowledge.log_loss([0.8, 0.4], [True, False]) == pytest.approx(-(math.log(0.8) + math.log(0.6)) / 2)


def test_log_loss_is_finite_for_certain_predictions():
    assert math.isfinite(knowledge.log_loss([0.0, 1.0], [True, False]))


def test_synthetic_answers_are_repeatable():
    assert knowledge.synthetic(knowledge.learning_student) == knowledge.synthetic(knowledge.learning_student)


def test_real_answers_stay_grouped_by_lecture():
    first = db.add_lecture("Week 1", "CS 112", "notes")
    second = db.add_lecture("Week 2", "CS 112", "notes")
    for lecture_id in (first, second, first):
        db.add_attempt(lecture_id, 0, "Stack", 0, True)
    assert [len(rows) for rows in knowledge.real_sequences()] == [2, 1]


def test_saved_prediction_is_used_when_there_is_one():
    rows = [{"correct": True, "predicted": None}, {"correct": True, "predicted": 0.9}]
    assert knowledge.logged_predictions(rows) == [predict_next([], DEFAULTS), 0.9]


def test_small_history_is_not_scored(capsys):
    knowledge.main()
    output = capsys.readouterr().out
    assert "Not enough to compare" in output
    assert "Your answers" not in output
