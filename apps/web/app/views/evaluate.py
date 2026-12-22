"""Check the answers of an AI assistant against a golden dataset."""

import streamlit as st

from rageval.answers import parse_answers
from rageval.dataset import parse_dataset
from rageval.demo import demo_answers, demo_dataset
from rageval.evaluate import Run, evaluate, parse_run
from rageval.gate import Thresholds
from rageval.inputs import InputError
from rageval.report import build_report
from workbench.items import ItemsError
from workbench.projects import SavedRun, item_label, open_run, save_run, saved_runs
from workbench.results import show_cases, show_downloads, show_problem, show_rates, show_summary
from workbench.store import browser_bridge, load_items, save_items

store = browser_bridge()
state = st.session_state


def show_run(run: Run | None, baseline: Run | None = None, thresholds: Thresholds | None = None) -> None:
    state.update(run=run, baseline=baseline, thresholds=thresholds or Thresholds(), run_saved=False, cases_shown=10)


def example(name: str, baseline: str | None = None) -> None:
    def answer(assistant: str) -> Run:
        return evaluate(demo_dataset(), demo_answers(assistant), assistant)

    show_run(answer(name), answer(baseline) if baseline else None)


def ask_for_files() -> None:
    st.write(
        "Give your assistant the questions of a golden dataset, save its answers in a file, and check them here. "
        "Your browser reads the files. They are not uploaded."
    )
    st.button("Try with example data", type="primary", on_click=example, args=("toy-baseline",), shortcut="Alt+E")

    st.header("Use your own files")
    st.page_link("views/dataset.py", label="No dataset yet? Build one")
    with st.form("files"):
        dataset_file = st.file_uploader("Golden dataset", type=["yaml", "yml", "csv"], max_upload_size=2)
        answers_file = st.file_uploader(
            "Answers of your assistant",
            type=["json", "jsonl", "csv"],
            help="One entry for each case, with its id and the answer",
        )
        baseline_file = st.file_uploader(
            "Earlier results (optional)", type="json", help="A results file that you downloaded here or from the CLI"
        )
        with st.expander("Release gate"):
            overall = st.slider("Lowest share of all cases that must pass", 0, 100, 85, format="%d%%")
            critical = st.slider("Lowest share of critical cases that must pass", 0, 100, 100, format="%d%%")
            regression = st.checkbox("Fail if a case passed in the earlier results and fails now")
        submitted = st.form_submit_button("Check the answers", type="primary", shortcut="Ctrl+Enter")
    if not submitted:
        return
    if dataset_file is None or answers_file is None:
        st.error("Choose a golden dataset and an answers file.")
        return
    if regression and baseline_file is None:
        st.error("To fail on a case that got worse, also choose the earlier results.")
        return
    title = "The golden dataset cannot be used."
    try:
        dataset = parse_dataset(dataset_file.getvalue(), dataset_file.name)
        title = "The answers file cannot be used."
        answers = parse_answers(answers_file.getvalue(), answers_file.name)
        title = "The earlier results cannot be used."
        baseline = parse_run(baseline_file.getvalue()) if baseline_file else None
    except InputError as error:
        show_problem(title, error)
        return
    with st.spinner("Checking the answers"):
        run = evaluate(dataset, answers, answers_file.name.rpartition(".")[0] or "Run")
    show_run(run, baseline, Thresholds(overall / 100, critical / 100, regression))
    st.rerun()


def show_results() -> None:
    report = build_report(state.run, state.thresholds, state.baseline)
    st.text(f"{report.run.name}, checked against {report.run.dataset}")
    with st.container(horizontal=True):
        st.button("Check other answers", on_click=show_run, args=(None,), shortcut="Alt+N")
        st.button(
            "Saved" if state.run_saved else "Save in this browser",
            disabled=state.run_saved,
            on_click=state.update,
            kwargs={"save_run": True},
            shortcut="Alt+S",
        )
    if (report.run.name, report.run.dataset) == ("toy-baseline", demo_dataset().name):
        st.info(
            "This example assistant repeats whatever it finds, so it leaks a phone number and follows an instruction "
            "that someone hid in a review. The guarded one refuses weak matches and filters both."
        )
        st.button("Compare with the guarded assistant", on_click=example, args=("toy-guarded", "toy-baseline"))
    show_summary(report)
    show_downloads(report)
    show_rates(report)
    show_cases(report)


st.title("Evaluate AI answers")

if state.pop("save_run", False) and state.get("run"):
    try:
        await save_items(store, [save_run(SavedRun(state.run, state.thresholds, state.baseline))])
    except ItemsError as error:
        st.error(f"The run was not saved. {error}")
    else:
        state.run_saved = True

if state.get("run"):
    show_results()
else:
    ask_for_files()
    if runs := saved_runs((await load_items(store)).items):
        st.header("Open a saved run")
        names = {item.id: item_label(item) for item in runs}
        chosen = st.selectbox("Saved runs", [*names], format_func=names.__getitem__)
        if st.button("Open"):
            try:
                saved = open_run(next(item for item in runs if item.id == chosen))
                show_run(saved.run, saved.baseline, saved.thresholds)
            except InputError as error:
                show_problem("This saved run cannot be opened.", error)
            else:
                st.rerun()
