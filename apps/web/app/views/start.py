"""First page: what is ready, and what runs where."""

import platform

import streamlit as st

st.title("Python is running in your browser")
st.write(
    f"Python {platform.python_version()} and Streamlit {st.__version__} are running on your device. "
    "Files you open here are read by your browser and are not uploaded."
)
st.header("Tools")
st.write("The AI evaluation and release check tools are in development and will open from the menu on the left.")
st.page_link("views/your_data.py", label="See what is saved in this browser")
