"""CodSpeed benchmarks for skills/run-aqua/scripts/aqua.py.

Every benchmark works in a temporary workspace filled with made-up
applications and answers; nothing is read from or written to a real one.
"""
import argparse
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/run-aqua/scripts"))
import aqua  # noqa: E402

APPLICATIONS = 8
QUESTIONS_PER_APPLICATION = 25
ANSWER = " ".join(["Our made-up team builds irrigation planners for example farms."] * 8)


def ns(**values):
    return argparse.Namespace(**values)


@pytest.fixture(scope="module")
def workspace(tmp_path_factory):
    """8 applications, 200 questions, 100 approved answers and 200 historical
    answers, written through aqua's own row writers."""
    w = tmp_path_factory.mktemp("aqua") / "Tech"
    aqua.init(w, ns(funnel="Tech"))
    questions, answers, history, mappings = [], [], [], {}
    for app in range(APPLICATIONS):
        aqua.add_application(w, ns(entity=f"Example Fund {app}", title="Cohort", funnel="Tech",
                                   source_url=None, source_mode="blank"))
        key = aqua.slug(f"Example Fund {app}-Cohort")
        rel = f"A Applications/{key}/Application.md"
        source = f"A Applications/{key}/Sources/form.md"
        (w / source).write_text("A made-up application form.\n", encoding="utf-8")
        for order in range(1, QUESTIONS_PER_APPLICATION + 1):
            number = len(questions) + 1
            ref = f"q{number:03d}"
            row = dict.fromkeys(aqua.Q_FIELDS, "")
            row.update(question_ref=ref, application_path=rel, source_order=str(order),
                       original_question=f"Made-up question {order} for example fund {app}?",
                       required="yes", limit="words:150", status="captured")
            if order % 2:
                answer_ref = f"a{number:03d}-v001"
                answer_path = f"A Answers/topic-{number}/v001.md"
                body = f"{ANSWER} Reference {number}."
                aqua.atomic_text(w / answer_path, f"# Topic {number}\n\nStatus: approved\n\n"
                                 f"## Answer\n\n{body}\n\n## Version note\n\nBenchmark fixture\n")
                answer = dict.fromkeys(aqua.A_FIELDS, "")
                answer.update(answer_ref=answer_ref, title=f"Topic {number}", answer_path=answer_path,
                              status="approved", preferred="yes", question_refs=ref,
                              approved_at=aqua.now(), approved_sha256=aqua.answer_digest(body))
                answers.append(answer)
                row["answer_refs"] = answer_ref
                mappings.setdefault(key, []).append(f"{ref}={answer_ref}")
            questions.append(row)
            past = dict.fromkeys(aqua.H_FIELDS, "")
            past.update(history_ref=f"h{number:03d}", application="Cohort", source_path=source,
                        source_question=row["original_question"], answer_text=ANSWER,
                        source_date="2026-05-01", kind="custom", theme="Product",
                        question_ref=ref, status="historical_unreviewed")
            history.append(past)
    aqua.write_rows(aqua.qpath(w), aqua.Q_FIELDS, questions)
    aqua.write_rows(aqua.apath(w), aqua.A_FIELDS, answers)
    aqua.write_rows(aqua.hpath(w), aqua.H_FIELDS, history)
    aqua.validate(w)
    return w, mappings, history


def test_validate_workspace(benchmark, workspace):
    w, _, _ = workspace
    benchmark(aqua.validate, w)


def test_review_sheet(benchmark, workspace):
    w, _, _ = workspace
    benchmark(aqua.review_sheet, w)


def test_assemble_application(benchmark, workspace):
    """A re-run over an unchanged application: render, compare, leave as is."""
    w, mappings, _ = workspace
    key, pairs = next(iter(mappings.items()))
    args = ns(application=key, map=pairs)
    aqua.assemble(w, args)
    benchmark(aqua.assemble, w, args)


def test_reimport_history(benchmark, workspace):
    """Idempotency check of 200 already cataloged historical answers."""
    w, _, history = workspace
    incoming = [{field: row[field] for field in aqua.H_INPUT_FIELDS} for row in history]
    benchmark(aqua.catalog_history_rows, w, incoming)


def test_load_run_plan(benchmark, tmp_path):
    """Preflight of a 20-application batch plan."""
    w = tmp_path / "Tech"
    aqua.init(w, ns(funnel="Tech"))
    aqua.write_rows(tmp_path / "questions.csv", aqua.QUESTION_INPUT_FIELDS, [
        dict(order=str(n), question=f"Made-up question {n}?", options="", required="yes",
             limit="words:100", source_ref="form.md")
        for n in range(1, 31)])
    plan = tmp_path / "plan.csv"
    aqua.write_rows(plan, aqua.PLAN_FIELDS, [
        dict(entity=f"Example Fund {n}", program="Cohort", funnel="Tech", source_file="",
             source_url="https://example.com/apply", questions_csv="questions.csv",
             history_csv="", answer_map_csv="", source_mode="blank")
        for n in range(20)])
    entries = benchmark(aqua.load_run_plan, w, plan)
    assert len(entries) == 20


def test_answer_digest(benchmark):
    """The normalization and hash behind every approval check, on a long answer."""
    text = "\r\n".join(f"Line {n} of a made-up answer with cafe\u0301 and trailing space.   "
                       for n in range(500))
    assert len(benchmark(aqua.answer_digest, text)) == 64
