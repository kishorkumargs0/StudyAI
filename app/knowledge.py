from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Parameters:
    initial: float = 0.3
    learn: float = 0.1
    guess: float = 0.25
    slip: float = 0.1

    def __post_init__(self):
        for name, value in asdict(self).items():
            check_probability(name, value)
        if self.guess + self.slip >= 1:
            raise ValueError("guess + slip must be less than 1")


def check_probability(name, value):
    if not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1, got {value}")


DEFAULTS = Parameters()


def predict_correct(known, params=DEFAULTS):
    check_probability("known", known)
    return known * (1 - params.slip) + (1 - known) * params.guess


def posterior(known, correct, params=DEFAULTS):
    check_probability("known", known)
    if correct:
        from_known = known * (1 - params.slip)
        from_unknown = (1 - known) * params.guess
    else:
        from_known = known * params.slip
        from_unknown = (1 - known) * (1 - params.guess)
    total = from_known + from_unknown
    if total == 0:
        return known
    return from_known / total


def update(known, correct, params=DEFAULTS):
    after_answer = posterior(known, correct, params)
    return min(1.0, after_answer + (1 - after_answer) * params.learn)


def trace(answers, params=DEFAULTS):
    known = params.initial
    steps = []
    for correct in answers:
        predicted = predict_correct(known, params)
        known = update(known, correct, params)
        steps.append({"predicted": predicted, "correct": bool(correct), "known": known})
    return steps


def predict_next(answers, params=DEFAULTS):
    steps = trace(answers, params)
    return predict_correct(steps[-1]["known"] if steps else params.initial, params)


def assess(answers, params=DEFAULTS):
    if not answers:
        return {"attempts": 0, "correct": 0, "known": None}
    return {
        "attempts": len(answers),
        "correct": sum(answers),
        "known": trace(answers, params)[-1]["known"],
    }
