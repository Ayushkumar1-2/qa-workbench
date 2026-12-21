"""First page: which tools are ready, and what runs where."""

import platform

import streamlit as st

st.title("Python is running in your browser")
st.write(
    f"Python {platform.python_version()} and Streamlit {st.__version__} are running on your device. "
    "Files you open here are read by your browser and are not uploaded."
)
st.header("AI evaluation")
st.write(
    "Check the answers of an AI assistant against golden cases: facts, refusals, sources, personal data and "
    "planted instructions. Then decide whether it is ready to release."
)
st.page_link("views/evaluate.py", label="Evaluate answers")
st.page_link("views/compare.py", label="Compare two runs")
st.page_link("views/dataset.py", label="Build a dataset")
st.header("Release check")
st.write("This tool is in development.")
st.header("Your data")
st.page_link("views/your_data.py", label="See what is saved in this browser")
