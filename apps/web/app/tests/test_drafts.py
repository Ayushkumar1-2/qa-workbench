import pytest

from rageval.dataset import MAX_CASES, Case
from rageval.inputs import InputError
from workbench.drafts import Draft, lines

VALUES: dict[str, object] = {
    "id": "refund",
    "question": "How long does a refund take?",
    "category": "factual",
    "severity": "critical",
    "must_include": ["5 days|five days"],
    "tags": [],
}


def test_adding_a_case_leaves_the_old_draft_alone() -> None:
    empty = Draft()
    draft = empty.with_case(VALUES)
    assert empty.cases == ()
    assert [case.id for case in draft.cases] == ["refund"]
    assert draft.dataset().cases[0].must_include == ("5 days|five days",)


def test_a_changed_case_keeps_its_place() -> None:
    draft = Draft().with_case(VALUES).with_case({**VALUES, "id": "second"})
    draft = draft.with_case({**VALUES, "id": "renamed"}, replaces="refund")
    assert [case.id for case in draft.cases] == ["renamed", "second"]


def test_a_case_can_be_removed() -> None:
    assert Draft().with_case(VALUES).without("refund").cases == ()


@pytest.mark.parametrize("replaces", [None, "second"])
def test_two_cases_cannot_have_the_same_id(replaces: str | None) -> None:
    draft = Draft().with_case(VALUES).with_case({**VALUES, "id": "second"})
    with pytest.raises(InputError, match="already has the id"):
        draft.with_case(VALUES, replaces)


def test_every_problem_of_a_case_is_named() -> None:
    with pytest.raises(InputError) as error:
        Draft().with_case({"id": "", "question": "", "category": "nonsense"})
    assert len(error.value.problems) >= 3


def test_a_draft_cannot_grow_past_the_limit() -> None:
    draft = Draft(cases=tuple(Case(f"case-{number}", "Question?", "factual") for number in range(MAX_CASES)))
    with pytest.raises(InputError, match="up to"):
        draft.with_case(VALUES)


def test_an_empty_name_gets_a_default() -> None:
    assert Draft("  ").dataset().name == "My dataset"


def test_text_boxes_are_read_line_by_line() -> None:
    assert lines(" one \n\n two\r\nthree ") == ["one", "two", "three"]
