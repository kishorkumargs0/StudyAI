import re
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.generate import build_study_set
from app.knowledge import assess, predict_next
from app.main import app, lecture_priorities

NOTES = (Path(__file__).parent.parent / "eval" / "lectures" / "hash_tables.txt").read_text()
STUDY = build_study_set(NOTES)
QUESTION = STUDY["quiz"][0]
CONCEPT = QUESTION["concept"]
RIGHT = QUESTION["answer"]
WRONG = (RIGHT + 1) % 4
HTMX = {"HX-Request": "true"}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def lecture_id():
    return db.add_lecture("Hash Tables", "CS 112", NOTES)


def submit(client, lecture_id, picked, submission, index=0):
    data = {"picked": picked, "submission": submission}
    return client.post(f"/notes/{lecture_id}/quiz/{index}", data=data, headers=HTMX)


def token(html):
    return re.search(r'name="submission" value="(\w+)"', html).group(1)


def test_answers_update_the_estimate(client, lecture_id):
    submit(client, lecture_id, RIGHT, "a")
    submit(client, lecture_id, WRONG, "b")
    assert db.concept_answers(lecture_id) == {CONCEPT: [True, False]}
    row = next(row for row in lecture_priorities(lecture_id, STUDY) if row["concept"] == CONCEPT)
    assert row["known"] == assess([True, False])["known"]


def test_duplicate_submission_counts_once(client, lecture_id):
    submit(client, lecture_id, RIGHT, "a")
    repeat = submit(client, lecture_id, WRONG, "a")
    assert repeat.status_code == 200
    assert "Correct." in repeat.text
    assert db.concept_answers(lecture_id) == {CONCEPT: [True]}


def test_submission_is_required(client, lecture_id):
    assert client.post(f"/notes/{lecture_id}/quiz/0", data={"picked": RIGHT}).status_code == 400
    assert db.concept_answers(lecture_id) == {}


def test_try_again_is_a_new_answer(client, lecture_id):
    first = token(client.get(f"/notes/{lecture_id}").text)
    second = token(client.get(f"/notes/{lecture_id}/quiz/0").text)
    assert first != second
    submit(client, lecture_id, WRONG, first)
    submit(client, lecture_id, RIGHT, second)
    assert db.concept_answers(lecture_id) == {CONCEPT: [False, True]}


def test_prediction_is_saved_before_the_answer(client, lecture_id):
    submit(client, lecture_id, WRONG, "a")
    submit(client, lecture_id, RIGHT, "b")
    saved = [row["predicted"] for row in db.quiz_history()]
    assert saved == [predict_next([]), predict_next([False])]


def test_lectures_do_not_share_knowledge(client, lecture_id):
    other = db.add_lecture("Hash Tables again", "CS 205", NOTES)
    submit(client, lecture_id, WRONG, "a")
    assert db.concept_answers(other) == {}
    assert all(row["known"] is None for row in lecture_priorities(other, STUDY))


def test_answers_replay_by_time_then_id(lecture_id):
    for correct in (True, False, False):
        db.add_attempt(lecture_id, 0, CONCEPT, 0, correct)
    conn = db.connect()
    conn.execute("UPDATE quiz_attempts SET answered_at = '2026-11-02 10:00:00'")
    conn.execute("UPDATE quiz_attempts SET answered_at = '2026-11-01 10:00:00' WHERE id = 3")
    conn.commit()
    conn.close()
    assert db.concept_answers(lecture_id) == {CONCEPT: [False, True, False]}


def test_flashcard_ratings_do_not_change_knowledge(client, lecture_id):
    submit(client, lecture_id, RIGHT, "a")
    before = db.concept_answers(lecture_id)
    client.post(f"/notes/{lecture_id}/review/0", data={"grade": "again"})
    assert db.concept_answers(lecture_id) == before
    assert db.card_states(lecture_id)[0]["interval"] == 1


def test_quiz_answers_do_not_change_due_dates(client, lecture_id):
    client.post(f"/notes/{lecture_id}/review/0", data={"grade": "good"})
    before = db.card_states(lecture_id)
    submit(client, lecture_id, WRONG, "a")
    assert db.card_states(lecture_id) == before


def test_insights_without_answers(client, lecture_id):
    page = client.get("/insights").text
    assert "Not assessed" in page
    assert "Estimated knowledge" not in page


def test_insights_shows_estimate_and_raw_accuracy(client, lecture_id):
    submit(client, lecture_id, RIGHT, "a")
    submit(client, lecture_id, WRONG, "b")
    page = client.get("/insights").text
    assert "Estimated knowledge 28% from 2 answers, quiz accuracy 50% (1/2)" in page
    assert "low estimated knowledge, missed 1 of 2" in page


def test_old_database_keeps_its_answers(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDYAI_DATA", str(tmp_path / "old"))
    (tmp_path / "old").mkdir()
    conn = sqlite3.connect(tmp_path / "old" / "studyai.db")
    conn.executescript(
        """
        CREATE TABLE lectures (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, course TEXT NOT NULL, notes TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, source TEXT NOT NULL DEFAULT 'pasted notes'
        );
        CREATE TABLE quiz_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, lecture_id INTEGER NOT NULL REFERENCES lectures(id),
            question INTEGER NOT NULL, concept TEXT NOT NULL, picked INTEGER NOT NULL, correct INTEGER NOT NULL,
            answered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE flashcard_reviews (
            lecture_id INTEGER NOT NULL REFERENCES lectures(id), card INTEGER NOT NULL, concept TEXT NOT NULL,
            repetitions INTEGER NOT NULL, interval_days INTEGER NOT NULL, ease REAL NOT NULL, due TEXT NOT NULL,
            reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (lecture_id, card)
        );
        INSERT INTO lectures (title, course, notes) VALUES ('Week 1', 'CS 112', 'Stacks push and pop.');
        INSERT INTO quiz_attempts (lecture_id, question, concept, picked, correct) VALUES
            (1, 0, 'Stack', 2, 0), (1, 0, 'Stack', 1, 1), (1, 0, 'Stack', 1, 1);
        INSERT INTO flashcard_reviews VALUES (1, 0, 'Stack', 2, 6, 2.5, '2026-11-08', '2026-11-02 10:00:00');
        """
    )
    conn.close()
    db.init()
    db.init()
    assert db.get_lecture(1)["notes"] == "Stacks push and pop."
    assert db.concept_answers(1) == {"Stack": [False, True, True]}
    assert db.card_states(1)[0]["due"] == "2026-11-08"
    assert [row["predicted"] for row in db.quiz_history()] == [None, None, None]
