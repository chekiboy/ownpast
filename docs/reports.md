# Reports

The reports module collects every document the agents wrote into one list: journals, session reports, curation reports and decisions pages, from every identity. You use it to read what happened and to decide what waits for you.

## Where reports come from

- **An identity's own folder:** its journal entries, session reports, curation reports and decisions pages. These are private to that identity and the admin.
- **Shared folders** you name in the `OWNPAST_SHARED_REPORTS` setting, for reports other tools write, such as code reviews or investigations. These can be markdown or JSON.

A report that names another identity than the folder it sits in still belongs to its folder's owner; the app shows a warning on it.

## Reading them

The **Reports** page lists them side by side. You can filter by kind and by whose they are. Each kind has its own view:
- a **session report** shows the task, the steps, the decisions and the drift, with that session's journal entry beside it;
- a **curation report** shows each proposed change with a small diagram of what it would do, and buttons to apply, reject, add a note or revert (see [Curation](curation.md));
- a **decisions page** shows the questions a session put to you, each with its options, the recommended one and a note field; every question can also be put to discussion. You send your answer once, and the waiting session reads it;
- a **markdown report** is shown as written.

The **Sessions** page lists every session that left a document, one line each, with its reports, journal and decisions pages. A line opens the session's main document: its report, else the decisions page that waits for you, else its newest document.

A report's address in the app is a short code, so a link does not reveal what it opens.

## Commands

A run that waits for your decisions uses the `/ownpast:decisions` skill: it saves the page with `ownpast decisions save` and waits for your answer with `ownpast decisions wait`.

| Command | What it does |
|---|---|
| `ownpast open <report id>` | Opens a report in the app, starting the server if needed |
| `ownpast show <report id>` | Prints a report as JSON, as the calling identity sees it |
| `ownpast decisions save` | Saves a decisions page read from stdin and prints its address |
| `ownpast decisions wait` | Waits until you answer a decisions page, then prints your answer, one line per question |
