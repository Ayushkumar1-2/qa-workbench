# Privacy

qa-workbench has no accounts, no server, no database, no analytics and no trackers. The tools run in your
browser or on your own machine, so there is nowhere for your data to be sent.

## What leaves your device

Nothing that you open, type or save in the tools.

- **Loading the site.** The pages are hosted on GitHub Pages. Like any web host, GitHub can see your IP address and
  which pages you load. See [GitHub's privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
- **Links.** A link to another site opens only when you click it.

Each page has a Content Security Policy that stops it from contacting other sites. Automated tests record every
request to confirm this.

## What is saved in your browser

| What | Where | Why |
| --- | --- | --- |
| Work that you choose to save in a tool | IndexedDB, database `qa-workbench` | So you can continue later |
| Your light or dark choice | localStorage, `qa-workbench-theme` | So the site remembers it |
| Layout of the browser app: colours, menu width, open or closed menu | localStorage, names starting with `stActiveTheme`, `stSidebar` or `sidebar` | Set by Streamlit, the library that draws the app |

Your browser also keeps copies of the site's files, as it does for every site.

## Deleting it

Open **Your data** in the [browser app](https://ayushkumar1-2.github.io/qa-workbench/app/) and choose
**Delete all my data**. It removes everything in the table above. Clearing the site data in your browser settings
does the same.

## Tools in this repository

Each tool adds its own section here when it is released. No tool has been released yet.

## Questions

Open an issue at [github.com/Ayushkumar1-2/qa-workbench](https://github.com/Ayushkumar1-2/qa-workbench/issues).
Issues are public, so do not include personal data.
