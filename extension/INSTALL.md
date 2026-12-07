# ClassPulse AI — Chrome extension: install, daily use, uninstall

The extension is the main way to use ClassPulse. It runs in Chrome's side panel (and a full page for longer
tasks) and talks to a small **local helper** on this computer through Chrome Native Messaging. The helper is the
project's own Python code: masking (Piiranha + rules), checks, storage, review and summaries. Chrome starts it
when the panel opens and stops it when the panel closes; you never start it in a terminal.

The extension can run reflection analysis and class summaries through **local Ollama**, via the existing native
helper, or keep using manual ChatGPT/Claude imports. Piiranha still only masks names, phone numbers and e-mail
addresses. The helper sends only the prepared prompt to `http://127.0.0.1:11434`; it does not read chat sites or
other tabs. There are no accounts. Data and local execution records stay in this project folder.

Status: tested on macOS (Apple M5 Pro, macOS 27) with Playwright's Chromium and the real helper. The Windows
files exist but **have not been run on Windows**. Not published on the Chrome Web Store.

## One-time setup

You need the project folder with its Python environment set up (`TEAMMATES.md`, "Set up": Python 3.12,
`.venv`, `pip install -r requirements.txt`). Chrome 116 or newer.

### 1. Register the local helper (once per computer)

- **Mac:** double-click `extension/native_host/Install ClassPulse helper (Mac).command`
  (or run `.venv/bin/python extension/native_host/install_host.py`).
- **Windows (not yet tested):** double-click `extension\native_host\install_windows.bat`.

It writes the "host manifest" that tells Chrome which program to start and that only this extension
(ID `eoeepjfkliiljhbhhaibeclmlpgemicn`) may use it:

| System | Written to | Purpose |
|---|---|---|
| macOS | `~/Library/Application Support/Google/Chrome/NativeMessagingHosts/edu.classpulse.host.json` | host manifest |
| macOS | `…/NativeMessagingHosts/edu.classpulse.host.sh` | tiny launcher: checks Chrome can read the project folder and `.venv`, then starts `extension/native_host/classpulse_host.sh` |
| Windows | `extension\native_host\edu.classpulse.host.json` (in the project) | host manifest |
| Windows | registry `HKEY_CURRENT_USER\Software\Google\Chrome\NativeMessagingHosts\edu.classpulse.host` | points Chrome to that file |

Run the installer again after moving the project folder.

### 2. Load the extension in Chrome

1. Open `chrome://extensions`, switch on **Developer mode** (top right).
2. Click **Load unpacked** and choose the `extension` folder inside the project.
3. Pin it: click the puzzle icon in the toolbar, then the pin next to **ClassPulse AI**.

### 3. macOS only: keep the project outside Desktop, Documents and Downloads

macOS protects the Desktop, Documents and Downloads folders, and programs that Chrome starts cannot read them.
Giving Chrome "Desktop Folder" or "Full Disk Access" permission does **not** help: macOS does not pass Chrome's
permission on to the helper (tested on macOS 27 with Chrome restarted). If the panel says *"Chrome is not allowed to
open the folder that contains ClassPulse"*:

1. Quit Chrome and move the project folder, for example to your home folder (`~/ET project`). If you still want it
   on the Desktop, make a shortcut there: `ln -s ~/"ET project" ~/Desktop/"ET project"`.
2. Run the installer again (step 1), and on a Mac also `launcher/build_launcher.sh --desktop` for the Streamlit
   app's double-click icons.
3. Reopen Chrome and click **Retry**. If you had turned on Full Disk Access for Chrome only for this, you can turn
   it off again.

## Every day

Click the **ClassPulse** icon in the toolbar. The side panel opens; the header shows **Connected** when the helper
is running. The first masking after opening takes a few seconds while the model loads.

- **Student**: choose a topic, write a reflection or *Try a fictional example*, *Preview submission*, then
  *Submit this text* or *Back to edit*. The status then shows *Awaiting analysis*.
- **Faculty**: class overview (with small-group suppression), *Review pending items*, the class-summary draft.
- **Manage**: the six steps (choose records → copy prompt → ChatGPT/Claude → paste reply and source → check → save)
  and the class summary prompt. Alternatively use the local controls described below.
- **Full page ↗** opens the same task in a tab with charts, evidence tables, review history, course and data
  setup, source corrections and run records. *Open side panel* goes back.

Closing the panel keeps the task (draft, pasted reply, step) until Chrome quits; saved records are permanent.
The old Streamlit app (`classpulse_app.py`, `launcher/`) still works on the same data as a fallback; avoid
writing from both at the same moment (writes are locked, but the screens do not refresh each other).

## Local analysis with Ollama

1. Open Ollama and confirm the model is already installed. The tested first choice on this Mac is
   `qwen3.5:35b-mlx`. The selector also supports `muse-glimmer:30b-mlx`, `qwen3:30b` and `deepseek-r1:32b`;
   these have not been compared on this task. ClassPulse never downloads or changes models automatically.
2. After updating these files, go to `chrome://extensions` and click **Reload** on ClassPulse AI (version 0.3.0).
   Reopen the panel. The extension ID and permissions are unchanged; the same registered helper is used.
3. In **Manage**, click **Check Ollama connection**. Create a prompt for the desired set (start with 5 fictional
   reflections), choose the model, then **Analyse current batch locally**.
4. Keep a ClassPulse panel/page open during generation. The reply, source and check report appear automatically.
   Inspect them and **Save**. This does not automatically accept held items; review them in Faculty with a reason.
5. Once the chosen set has enough valid reflections, click **Generate class summary locally**. After generation,
   a separate `qwen3.5:35b-mlx` review checks summary claims against their cited full masked reflections. Keep the
   page open for both phases; inspect the report and raw reply, then save the draft. Topics below k are excluded.
6. Open **Faculty** → **AI evidence review**, expand the findings and compare the source text. Existing saved drafts
   have **Review evidence locally**; rerunning adds another record. The report recommends one next action but may
   miss errors or flag acceptable wording. A complete current review is needed to choose *use as a starting point*.
   The instructor still chooses and writes a reason; the app never records a decision automatically. Existing
   decisions cannot be overwritten by a new AI review. *Do not use* does not require a successful review.

No additional Chrome host permission, CORS setting, API key or `OLLAMA_ORIGINS` change is needed because Python,
not browser JavaScript, makes the loopback request. Requests ignore proxies and reject redirects. No external
fallback is used. The timeout is 300 seconds; oversized input and incomplete output fail explicitly. Use a smaller
analysis batch if the conservative context check refuses it; large summaries can still be exported manually.

Raw local attempts (including failures) are retained in `outputs/classpulse/local_runs/`, separately from saved
imports. Generation never overwrites historical analyses or review decisions. Editing a generated reply makes it
a manual import, without a local-run association. Closing all ClassPulse pages may stop the helper and interrupt
generation or review; reopen and check the task, then explicitly start a new run if needed.
Separate review attempts, including failures and unmodified replies, are stored under `evidence_reviews/` in the
selected data directory. Changed sources, draft, context or review prompt invalidate the report. A failed review
keeps the draft but prevents adoption until a complete current review is available. Historical summaries without
full source snapshots clearly identify their newly captured current masked-source snapshot.

## If something is wrong

The panel shows the cause and a **Retry** button:

| Message | What to do |
|---|---|
| cannot reach local Ollama / timed out | open Ollama, check the connection, then explicitly retry; nothing is imported automatically |
| selected model is not installed | choose an installed supported tag; ClassPulse does not download it |
| helper is not installed | run the installer (step 1), then Retry |
| not allowed to use the helper | the extension ID does not match: run the installer again |
| not allowed to open the folder | move the project out of Desktop / Documents / Downloads (step 3) |
| Python environment is missing | set up `.venv` in the project folder |
| helper stopped or could not start | see `launcher/logs/native_host.log` in the project folder |
| masking model could not be loaded | check `.model_cache` (first start needs internet to download it) |

## Uninstall

1. `chrome://extensions` → ClassPulse AI → **Remove**.
2. Remove the helper registration: Mac `extension/native_host/Uninstall ClassPulse helper (Mac).command`;
   Windows `extension\native_host\uninstall_windows.bat`. Your data in `outputs/classpulse/` is not touched.

## Permissions

`sidePanel` (the panel), `nativeMessaging` (only the ClassPulse helper; Chrome allows only this extension ID),
`storage` (the task state, in memory until Chrome quits, and the language choice). No website access, no
network calls from browser JavaScript, no access to other tabs or chat sites. The Python helper can call the fixed
local Ollama loopback endpoint for user-requested analysis and summaries.

## Automated check (developers)

`.venv/bin/python scripts/extension_check.py` runs the extension in Playwright's Chromium with the real helper
and the real masking model on a temporary copy. It needs the test browser once:
`PLAYWRIGHT_BROWSERS_PATH=.playwright-browsers .venv/bin/python -m playwright install chromium`.
Branded Chrome cannot be automated with unpacked extensions; the toolbar click itself is not automated.
