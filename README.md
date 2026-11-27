# Database Dashboard (static)

Cleaned view of `inf_db_backup.sql` – 19 collections, 36k records, no backend needed. Exact data (emails, phones, DOB, addresses).

```
index.html                dashboard page
css/style.css             styling (auto light/dark)
js/data-loader.js         loads data/manifest.json + one JSON file per collection (on demand)
js/app.js                 overview charts, searchable/sortable tables, detail drawer, CSV export
data/manifest.json        list of collections, columns, counts, overview stats
data/collections/*.json   the cleaned data, one file per collection
build.py                  re-creates everything from a .sql dump
```

## Host on GitHub Pages
1. Create a repo and upload the contents of this folder (keep the structure).
2. Settings -> Pages -> Deploy from branch -> `main` / root.
3. Open `https://<user>.github.io/<repo>/`.

## Run locally
`python -m http.server 8000` in this folder, then open http://localhost:8000
(double-clicking index.html will not work: browsers block `fetch` on file://).

## Privacy
This build contains exact emails, phone numbers, birth dates and addresses. GitHub Pages sites are public, so use a private host (or a protected site) for it.
For a public-safe copy: `python build.py inf_db_backup.sql --mask` (hides emails/phones, birth date shown as year only).
Never exported in any mode: passwords, OTPs, sessions, PAN/Aadhaar and bank account numbers (only "provided yes/no" and last 4 digits).
Rebuild any time: `python build.py path/to/new_backup.sql`.
