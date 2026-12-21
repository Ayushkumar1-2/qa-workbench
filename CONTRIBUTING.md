# Contributing

Bug reports, ideas and pull requests are welcome. For anything larger than a small fix, please open an issue first so
we can agree on the approach.

## Set up

You need Node.js 22 or later and Python 3.12 or later. The dev container has both.

```bash
npm ci
npx playwright install chromium firefox webkit
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt -e packages/rageval
git config core.hooksPath .githooks
npm run runtime
```

The Git hook runs the confidentiality scan and [gitleaks](https://github.com/gitleaks/gitleaks) before each push, so
gitleaks needs to be installed.

## Check your change

```bash
npm run check                    # lint, format, types
npm run test:unit
mypy packages/rageval apps/web/app/workbench apps/web/app/tests
pytest apps/web/app packages scripts
npm run og && npm run build
npm run test:e2e                 # add -- --project=chromium for one browser
npm run links
npm run lighthouse
```

Python tools are pinned with their hashes. To change one, edit the `.in` file, then run the `uv` command at the top of the
matching `.txt` file. After a change to rageval, run `python scripts/rageval_demo_data.py`, which updates the numbers on the
website.

## Rules

- Use only fictional data: `example.com` addresses and `DEMO-123` ticket numbers. The scan rejects anything that looks
  like it belongs to a real company or person, but it cannot recognise every company name, so please check too.
- Commit with your [GitHub noreply address](https://docs.github.com/en/account-and-profile/reference/email-addresses-reference#your-noreply-email-address).
  The scan rejects other addresses, because the history is public.
- Treat every input as hostile, draw it with `st.text`, and add a test tagged `security` for each new input.
- Do not add analytics, external requests, or exceptions to the Content Security Policy.
- Numbers in documentation must come from a real run.

Pull requests are squash-merged once `all-checks` passes. By contributing, you agree that your work is published under
the [MIT license](LICENSE).
