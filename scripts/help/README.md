# Regenerate the Italus manual

The running studio serves plain HTML, CSS and JavaScript through FastAPI/Uvicorn. The Help URL is `/help`. Both the landing page and workspace point to this route. There is no TypeScript build for this feature.

The capture uses Playwright Core with Edge or Chromium, a 1440 × 900 viewport, a device scale factor of 2, and a fresh browser profile. Install Playwright Core in the Node environment used for documentation, or point `NODE_PATH` at an existing installation. Set `ITALUS_HELP_BROWSER` to a Chromium-family browser executable if the default discovery does not find one. These dependencies are only needed to regenerate or verify the guide.

From the application root in PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\help\capture.py
.\.venv\Scripts\python.exe scripts\help\render.py frontend\assets\manual frontend\pages\help.html
```

`capture.py` copies the installed app and frontend into a new temporary directory. It creates a mystery project and an archive through the project lifecycle service. The temporary server binds a free loopback port, disables external network connections and permits writes for the setup example only. It never opens the live project directory. The app normally keeps project manifests, plans, canon, prose, receipts and SQLite runtime records in server-managed storage. Browser storage remembers preferences such as the theme.

`demo.py` supplies synthetic chapter library entries, model and pricing examples, a reviewable draft, validation findings and ledger receipts. The browser runs the actual pages, menus, planner, editor and report renderers. These pictures illustrate the author workflow. They do not measure provider performance, certify an invoice or test an installed model.

`figures.cjs` defines each capture as a navigation action and a section, slug, title and caption. Keep its order aligned with `topics.json`. After a successful capture it writes the figure catalog. The renderer checks PNG signatures, filenames, section coverage and reading order before emitting static, accessible HTML. It leaves navigation and full-resolution image links usable with JavaScript disabled. Search and the enlargement dialog use a small script.

To update a passage, edit the corresponding topic, then render. When a screen changes, recapture before rendering. Actual data fields in the sample must follow the endpoint's current response shape. Browser-native confirmation prompts and operating-system dialogs vary by browser. The manual describes their decisions in text.

`frontend/assets/manual/` is the output location. When publishing a new patch, include only current catalog assets. Capture and verification never need a provider credential.

