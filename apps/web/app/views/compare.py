"""Compare two runs side by side."""

import streamlit as st

from rageval.compare import Comparison
from rageval.evaluate import parse_run
from rageval.gate import Thresholds
from rageval.inputs import InputError
from rageval.report import build_report
from workbench.projects import SavedRun, item_label, open_run, saved_runs
from workbench.results import show_cases, show_downloads, show_problem, show_summary
from workbench.store import browser_bridge, load_items

FROM_FILE = "A results file"

items = {item.id: item for item in saved_runs((await load_items(browser_bridge())).items)}


def option_name(option: str) -> str:
    return item_label(items[option]) if option in items else option


def choose(title: str, start: int) -> SavedRun | None:
    """One side of the comparison: a saved run, with its gate, or a results file, checked with the default gate."""
    st.subheader(title)
    options = [*items, FROM_FILE]
    chosen = st.selectbox(f"{title}: run", options, min(start, len(items)), format_func=option_name)
    try:
        if chosen in items:
            return open_run(items[chosen])
        upload = st.file_uploader(f"{title}: results file", type="json", help="Up to 10 MB")
        return SavedRun(parse_run(upload.getvalue()), Thresholds()) if upload else None
    except InputError as error:
        show_problem("This run cannot be opened.", error)
        return None


def show_changes(comparison: Comparison) -> None:
    lists = (
        ("Got worse", comparison.regressions),
        ("Got better", comparison.fixes),
        ("Still failing", comparison.still_failing),
    )
    for column, (title, ids) in zip(st.columns(3), lists, strict=True):
        with column:
            st.subheader(f"{title}: {len(ids)}")
            st.text("\n".join([*ids[:50], *(["and more"] if len(ids) > 50 else [])]) or "None")
    if comparison.dataset_note:
        st.warning(comparison.dataset_note)


st.title("Compare two runs")
st.write("See what got better and what got worse. Use runs that you saved here, or results files from the CLI.")
left, right = st.columns(2, gap="large")
with left:
    before = choose("Before", 1)
with right:
    after = choose("After", 0)

if before and after:
    report = build_report(after.run, after.thresholds, before.run)
    st.header("What changed")
    if report.comparison:
        show_changes(report.comparison)
    show_summary(report)
    show_downloads(report)
    show_cases(report)
else:
    st.info("Choose a run on both sides.")
    st.page_link("views/evaluate.py", label="Evaluate answers and save a run first")
