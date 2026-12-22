from rageval_demo_data import OUTPUT, demo_data


def test_the_website_shows_the_results_of_the_current_code() -> None:
    assert OUTPUT.read_text("utf-8") == demo_data(), "Run: python scripts/rageval_demo_data.py"
