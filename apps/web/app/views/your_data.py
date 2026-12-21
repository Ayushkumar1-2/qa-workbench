"""Everything saved in this browser: list, export, import and delete.

Names come from imported files, so they are drawn with st.text, which never turns text into links or images.
"""

import streamlit as st

from workbench.items import ItemsError, SavedItem, format_size, parse_export, to_export
from workbench.store import browser_bridge, load_items, save_items

TOOL_NAMES = {"rageval": "AI evaluation", "relcert": "Release check"}

store = browser_bridge()
state = st.session_state


def count(number: int) -> str:
    return "1 item" if number == 1 else f"{number} items"


def set_state(**values: object) -> None:
    state.pop("undo", None)
    state.update(values)


# Buttons only record what to do. The work happens here, because callbacks cannot wait for the browser.
if removed := state.pop("remove", None):
    await store.remove(removed.id)
    state.undo = removed
if (chosen := state.pop("save", None)) is not None:
    try:
        await save_items(store, chosen)
    except ItemsError as error:
        state.error = f"Nothing was saved. {error}"
    else:
        state.message = f"Saved {count(len(chosen))}."
if state.pop("delete_all", False):
    await store.deleteAll()  # the page then stops this app, see src/scripts/app.ts
    st.stop()

saved = await load_items(store)
items = saved.items


@st.dialog("Delete all your data?")
def confirm_delete_all() -> None:
    st.write(
        "This removes every saved item and setting of qa-workbench from this browser. "
        "You cannot undo it. Export your data first if you want to keep a copy."
    )
    if st.button("Delete everything", type="primary", on_click=set_state, kwargs={"delete_all": True}):
        st.rerun()


@st.dialog("Replace saved items?")
def choose_versions(imported: list[SavedItem], changed: set[str]) -> None:
    st.write(
        f"The file has a different version of {count(len(changed))} that you already saved. "
        "If you replace them, your saved versions are lost."
    )
    new = [item for item in imported if item.id not in changed]
    keep = st.button("Keep my versions", type="primary", on_click=set_state, kwargs={"save": new})
    replace = st.button("Replace with the file", on_click=set_state, kwargs={"save": imported})
    if keep or replace:
        st.rerun()


st.title("Your data")
st.write("Your saved work is stored only in this browser. Clearing your browser data removes it, so export a copy.")

if message := state.pop("message", None):
    st.success(message)
if error_message := state.pop("error", None):
    st.error(error_message)
if undo := state.get("undo"):
    st.text(f"Deleted “{undo.name}”.")
    st.button("Undo", on_click=set_state, kwargs={"save": [undo]})

st.header("Saved items")
if saved.unreadable:
    st.warning(
        f"{count(saved.unreadable)} cannot be read and is not shown or exported. "
        "“Delete all my data” removes everything, including what cannot be read."
    )
if not items:
    st.write("Nothing is saved yet. Work that you save in a tool appears here.")
for item in items:
    text, button = st.columns([4, 1], vertical_alignment="center")
    text.text(f"{item.name}\n{TOOL_NAMES[item.tool]}, {item.updated[:10]}, {format_size(item.size)}")
    button.button(
        "Delete", key=f"delete-{item.id}", help="Delete this item", on_click=set_state, kwargs={"remove": item}
    )

st.header("Export and import")
st.download_button(
    "Export everything",
    to_export(items),
    file_name="qa-workbench-export.json",
    mime="application/json",
    disabled=not items,
)
with st.form("import", clear_on_submit=True):
    upload = st.file_uploader("Import a qa-workbench export", type="json", help="Up to 10 MB")
    submitted = st.form_submit_button("Import", on_click=set_state)
if submitted:
    if upload is None:
        st.error("Choose an export file first.")
    else:
        try:
            imported = parse_export(upload.getvalue())
        except ItemsError as error:
            st.error(f"Nothing was imported. {error}")
        else:
            current = {item.id: item for item in items}
            changed = {item.id for item in imported if current.get(item.id, item) != item}
            if changed:
                choose_versions(imported, changed)
            else:
                state.save = imported
                st.rerun()

st.header("Delete all my data")
st.write("Removes everything that qa-workbench has saved in this browser, including your theme choice.")
if st.button("Delete all my data"):
    confirm_delete_all()
