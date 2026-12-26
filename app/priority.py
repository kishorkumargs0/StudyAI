from datetime import date

from app.knowledge import assess

WEAKNESS_WEIGHT = 0.5
REVIEW_WEIGHT = 0.3
IMPORTANCE_WEIGHT = 0.2
UNKNOWN = 0.5
LOW_KNOWLEDGE = 0.5


def weakness(known):
    return UNKNOWN if known is None else 1 - known


def days_overdue(state, today):
    return (today - date.fromisoformat(state["due"])).days


def review_need(state, today):
    if state is None:
        return UNKNOWN
    overdue = days_overdue(state, today)
    if overdue < 0:
        return 0.0
    return min(1.0, UNKNOWN + overdue / 14)


def priority_score(weak, need, importance):
    return round(100 * (WEAKNESS_WEIGHT * weak + REVIEW_WEIGHT * need + IMPORTANCE_WEIGHT * importance))


def card_reason(state, today):
    if state is None:
        return "card not reviewed yet"
    overdue = days_overdue(state, today)
    if overdue > 0:
        return f"card overdue {overdue} day{'s' if overdue != 1 else ''}"
    if overdue == 0:
        return "card due today"
    return None


def quiz_reasons(quiz):
    if not quiz["attempts"]:
        return ["not assessed yet"]
    reasons = []
    if quiz["known"] < LOW_KNOWLEDGE:
        reasons.append("low estimated knowledge")
    if quiz["correct"] < quiz["attempts"]:
        reasons.append(f"missed {quiz['attempts'] - quiz['correct']} of {quiz['attempts']}")
    return reasons


def rank_priorities(study, answers, states, today=None):
    today = today or date.today()
    concepts = study["concepts"]
    if not concepts:
        return []
    top = concepts[0]["score"]
    cards = {card["concept"]: index for index, card in enumerate(study["flashcards"])}
    ranked = []
    for concept in concepts:
        term = concept["term"]
        quiz = assess(answers.get(term, []))
        importance = concept["score"] / top
        reasons = quiz_reasons(quiz)
        need = 0.0
        if term in cards:
            state = states.get(cards[term])
            need = review_need(state, today)
            if card_reason(state, today):
                reasons.append(card_reason(state, today))
        if importance == 1:
            reasons.append("top concept")
        score = priority_score(weakness(quiz["known"]), need, importance)
        ranked.append({"concept": term, "score": score, "reasons": reasons or ["nothing urgent"], **quiz})
    ranked.sort(key=lambda row: -row["score"])
    return ranked
