import math

import pytest

from app.knowledge import Parameters, assess, posterior, predict_correct, predict_next, trace, update


def test_first_prediction():
    assert predict_correct(0.3) == pytest.approx(0.3 * 0.9 + 0.7 * 0.25)
    assert predict_next([]) == pytest.approx(0.445)


def test_correct_answer_by_hand():
    assert posterior(0.3, True) == pytest.approx(0.27 / 0.445)
    assert update(0.3, True) == pytest.approx(0.646067, abs=1e-6)


def test_incorrect_answer_by_hand():
    assert posterior(0.3, False) == pytest.approx(0.03 / 0.555)
    assert update(0.3, False) == pytest.approx(0.148649, abs=1e-6)


def test_mixed_answers_by_hand():
    steps = trace([True, False, True])
    assert [step["predicted"] for step in steps] == pytest.approx([0.445, 0.669944, 0.429511], abs=1e-6)
    assert [step["known"] for step in steps] == pytest.approx([0.646067, 0.276170, 0.620820], abs=1e-6)


def test_order_of_answers_matters():
    assert assess([False, False, True, True])["known"] > assess([True, True, False, False])["known"]


def test_prediction_does_not_see_the_answer():
    assert trace([True, True])[1]["predicted"] == trace([True, False])[1]["predicted"]
    assert trace([True])[0]["predicted"] == trace([False])[0]["predicted"]


def test_same_history_gives_same_estimate():
    answers = [True, False, False, True, True]
    assert trace(answers) == trace(answers)
    assert predict_next(answers[:3]) == trace(answers)[3]["predicted"]


def test_no_answers_means_not_assessed():
    assert assess([]) == {"attempts": 0, "correct": 0, "known": None}


@pytest.mark.parametrize("name", ["initial", "learn", "guess", "slip"])
@pytest.mark.parametrize("value", [-0.1, 1.1, math.nan, math.inf])
def test_parameters_must_be_probabilities(name, value):
    with pytest.raises(ValueError, match=name):
        Parameters(**{name: value})


@pytest.mark.parametrize(("guess", "slip"), [(0.5, 0.5), (0.7, 0.4), (1, 0), (0, 1)])
def test_guess_and_slip_must_leave_a_signal(guess, slip):
    with pytest.raises(ValueError, match="guess \\+ slip"):
        Parameters(guess=guess, slip=slip)


@pytest.mark.parametrize("known", [-0.01, 1.01, math.nan])
def test_estimate_must_be_a_probability(known):
    with pytest.raises(ValueError, match="known"):
        update(known, True)


def test_impossible_answers_leave_the_estimate_alone():
    params = Parameters(initial=0, learn=0, guess=0, slip=0)
    assert update(0, True, params) == 0
    assert update(1, False, params) == 1


@pytest.mark.parametrize("known", [0, 1e-300, 0.5, 1 - 1e-16, 1])
@pytest.mark.parametrize("correct", [True, False])
def test_estimates_stay_between_zero_and_one(known, correct):
    for params in (Parameters(), Parameters(learn=1), Parameters(guess=0, slip=0), Parameters(learn=0)):
        for _ in range(100):
            known = update(known, correct, params)
            assert 0 <= known <= 1
            assert 0 <= predict_correct(known, params) <= 1
