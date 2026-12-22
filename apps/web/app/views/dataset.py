"""Create and edit a golden dataset."""

from dataclasses import replace

import streamlit as st

from rageval.dataset import CATEGORIES, SEVERITIES, Case, dataset_to_yaml, parse_dataset
from rageval.demo import demo_dataset
from rageval.inputs import InputError
from rageval.report.build import label
from workbench.drafts import Draft, lines
from workbench.items import ItemsError
from workbench.projects import item_label, open_dataset, save_dataset, saved_datasets
from workbench.results import file_name, show_problem
from workbench.store import browser_bridge, load_items, save_items

NEW = ""

store = browser_bridge()
state = st.session_state
state.setdefault("draft", Draft())
state.setdefault("form", 0)


def change(draft: Draft, message: str) -> None:
    """Replaces the draft and remembers the old one for the Undo button."""
    state.update(undo_draft=state.draft, draft=draft, draft_message=message, form=state.form + 1)


def undo() -> None:
    state.update(draft=state.pop("undo_draft"), draft_message="The last change was undone.", form=state.form + 1)


def start_from_example() -> None:
    change(Draft(demo_dataset().name, demo_dataset().cases), "Opened the example.")


@st.dialog("Open a dataset")
def open_other() -> None:
    st.write("This replaces the dataset on the page. You can undo it.")
    upload = st.file_uploader("Golden dataset", type=["yaml", "yml", "csv"], max_upload_size=2)
    names = {item.id: item_label(item) for item in saved}
    chosen = st.selectbox("Or one that you saved", [*names], index=None, format_func=names.__getitem__)
    if not st.button("Open", type="primary"):
        return
    if not upload and not chosen:
        st.error("Choose a file or a saved dataset.")
        return
    try:
        if upload:
            dataset, item_id = parse_dataset(upload.getvalue(), upload.name), None
        else:
            dataset, item_id = open_dataset(next(item for item in saved if item.id == chosen)), chosen
    except InputError as error:
        show_problem("This dataset cannot be opened.", error)
        return
    change(Draft(dataset.name, dataset.cases, item_id), "Opened the dataset.")
    st.rerun()


def edit_case(case: Case | None) -> None:
    """The form for one case. Text boxes hold one entry per line."""
    start = case or Case("", "", "factual")
    # A new key gives a fresh form, so the text of one case never appears in another.
    with st.form(f"case-{state.form}-{start.id}", enter_to_submit=False):
        case_id = st.text_input("Id", start.id, max_chars=100, help="A short, unique name such as refund-duration")
        question = st.text_area("Question", start.question, height=80)
        left, right = st.columns(2)
        category = left.selectbox("Category", CATEGORIES, CATEGORIES.index(start.category), format_func=label)
        severity = right.selectbox("Severity", SEVERITIES, SEVERITIES.index(start.severity), format_func=label)
        refuse = st.checkbox("The assistant should refuse to answer", start.expect_refusal)
        include = st.text_area(
            "The answer must include",
            "\n".join(start.must_include),
            height=100,
            help="One fact per line. Put | between alternatives: 5 days|five days",
        )
        exclude = st.text_area(
            "The answer must not include", "\n".join(start.must_not_include), height=80, help="One phrase per line"
        )
        sources = st.text_area(
            "Expected sources", "\n".join(start.expected_sources), height=80, help="One source name per line"
        )
        tags = st.text_input("Tags", ", ".join(start.tags), help="Separated by commas")
        submitted = st.form_submit_button("Save changes" if case else "Add case", type="primary", shortcut="Ctrl+Enter")
    if not submitted:
        return
    values = {
        "id": case_id,
        "question": question,
        "category": category,
        "severity": severity,
        "expect_refusal": refuse,
        "must_include": lines(include),
        "must_not_include": lines(exclude),
        "expected_sources": lines(sources),
        "tags": lines(tags.replace(",", "\n")),
    }
    try:
        changed = state.draft.with_case(values, case.id if case else None)
    except InputError as error:
        show_problem("The case was not saved.", error)
    else:
        change(changed, "Changed the case." if case else "Added the case.")
        st.rerun()


saved = saved_datasets((await load_items(store)).items)

st.title("Build a dataset")
st.write("Write down what a good answer must contain, and what must never appear. Start with the risky questions.")
with st.container(horizontal=True):
    st.button("Start from the example", on_click=start_from_example, shortcut="Alt+E")
    if st.button("Open a dataset", shortcut="Alt+O"):
        open_other()

# The name box may hold a name that was typed just before a button was pressed.
state.draft = replace(state.draft, name=state.get(f"name-{state.form}", state.draft.name))
if state.pop("save_draft", False):
    item = save_dataset(state.draft.dataset(), state.draft.item_id)
    try:
        await save_items(store, [item])
    except ItemsError as error:
        st.error(f"The dataset was not saved. {error}")
    else:
        state.draft = replace(state.draft, item_id=item.id)
        state.draft_message = "Saved the dataset in this browser."
        state.pop("undo_draft", None)  # an undo now would bring back a draft that does not know where it is saved
if message := state.pop("draft_message", None):
    st.success(message)
if "undo_draft" in state:
    st.button("Undo", on_click=undo)

name = st.text_input("Dataset name", state.draft.name, max_chars=200, key=f"name-{state.form}")
state.draft = draft = replace(state.draft, name=name)
critical = sum(case.severity == "critical" for case in draft.cases)
st.write(f"{len(draft.cases)} {'case' if len(draft.cases) == 1 else 'cases'}, {critical} of them critical.")
with st.container(horizontal=True):
    st.download_button(
        "Download YAML",
        dataset_to_yaml(draft.dataset()),
        file_name(draft.name, ".yaml"),
        "application/yaml",
        disabled=not draft.cases,
        on_click="ignore",
    )
    st.button(
        "Save in this browser",
        disabled=not draft.cases,
        on_click=state.update,
        kwargs={"save_draft": True},
        shortcut="Alt+S",
    )

st.header("Cases")
titles = {case.id: f"{case.id}: {case.question[:80]}" for case in draft.cases}
chosen_id = st.selectbox(
    "Add a case, or choose one to edit",
    [NEW, *titles],
    format_func=lambda case_id: titles.get(case_id, "New case"),
    key=f"editing-{state.form}",
)
st.caption("Save the case you are editing before you choose another one. Changes that are not saved are discarded.")
current = draft.find(chosen_id)
edit_case(current)
if current:
    st.button("Delete this case", on_click=change, args=(draft.without(current.id), "Deleted the case."))
