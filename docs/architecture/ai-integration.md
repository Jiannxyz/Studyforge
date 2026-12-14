# AI Study Assistant integration

The assistant is available to an authenticated account with access to the selected topic through the existing workspace. Choose **Practice quiz**, **Explain topic**, **Summarize material**, or **Answer feedback**. Feedback uses a practice question from the selected topic. For a quiz, select one answer per question and choose **Check answers**. **Save as AI practice result** writes a clearly labeled practice score through Assessments and publishes the existing assessment change event.

## Windows prerelease 1.1.0-rc.2

The packaged app contacts the [team service](../../gateway/README.md) over HTTPS. StudyForge shows a public device ID on the assistant screen. The team verifies each new ID independently and manages approval in Railway. No Gemini key is needed on the client. On Windows, the profile's signing key stays protected locally, independently of the academic database. The service checks approval before the client sends learning material and verifies every generation request. The device ID stays between the team service and desktop.

## Configure Gemini

The original v1.0.0 build used direct Gemini access. On this branch, source developers can still choose direct access using the process environment. Run this in Git Bash from the repository root. The subshell limits the key to the launched process and its children. `.env.example` lists the variables for reference.

```bash
(
  export STUDYFORGE_LLM_PROVIDER=gemini
  export STUDYFORGE_LLM_MODEL=gemini-3.5-flash-lite
  read -rsp 'Gemini API key: ' GEMINI_API_KEY
  printf '\n'
  export GEMINI_API_KEY
  ./.venv/Scripts/python.exe src/main.py
)
```

Create the key in Google AI Studio and paste it only at the hidden local prompt. Keep it out of command arguments, Git, build inputs, recorded demonstrations and support messages. Gemini is the initial provider exposed through a typed client interface. [Gemini API keys](https://aistudio.google.com/docs/api-key) · [Gemini 3.5 Flash-Lite](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite) · [GenerateContent](https://aistudio.google.com/api-reference/generate-content/generate-content) · [Structured output](https://aistudio.google.com/docs/structured-output)

Use fictional educational examples for live verification. Before real use, confirm that the configured account, billing tier, audience, region and permitted data satisfy Google's terms and institutional policy. Google may process submitted content under different terms for paid and unpaid use. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

## API Option behavior

- **API1** — An async Flet event awaits `httpx.AsyncClient`. The database authorization and cache operations run outside the network await. The rest of the workspace stays usable.
- **API2** — The student chooses a topic and task. Prompts include the topic title and fields for that task. Quiz uses material, difficulty and question count. Explanation uses material, difficulty and a question. Summary uses material. Feedback uses a question and an answer. Internal account and topic IDs stay local.
- **API3** — Progress appears while generating. There is one request in flight per workspace, a three-second minimum interval between requests, a 25-second Gemini request deadline and a 40-second overall deadline for hosted access and generation.
- **API4** — Errors report configuration, connection, timeout, rate limiting, provider and malformed-response failures with user-facing text. Transport exception details and raw provider errors stay out of user-facing errors and their displayed tracebacks.
- **API5** — **Open saved response** reads the last successful response for that account, topic and task. The UI preserves the fetch time and labels it as saved. Failed requests leave it available. The generated content is encrypted in the local database and follows existing local backup and access rules. A database backup retains the cache present at snapshot time.
- **API6** — Requests have bounded inputs and outputs. There are no automatic retries, tools, functions, executable responses or provider redirects. The gateway sends the provider credential only to Gemini. Device approval is separate from StudyForge account permissions. Signing out discards workspace results and a stale session cannot commit an in-flight response to the cache.

Generated content can contain errors. The assistant sends material only after the user checks **Allow external processing** for the current request. Use generic notes and questions you are permitted to share. Offline, saved responses can still be opened. Course management, scheduling and the bundled ML predictor remain available without the API.

In direct mode, the desktop launcher writes handled transport, timeout, HTTP, rate-limit and response validation failures to `studyforge.log` in the app data directory. Entries include fixed categories and HTTP status codes. The rotating operational file is separate from the SQLite security audit trail.

## Original direct-provider verification

On December 11, 2026, the production services validated a live Gemini response for each task using fictional educational material and a disposable data directory. All four results were available offline after reopening the data and restoring a backup. In the same workflow, three scores produced 55% mastery and a model-backed 30-minute plan preview. Saving a locally scored practice quiz raised mastery to 66.25%, refreshed the dashboard and invalidated that preview. These checks exercised the production services and ViewModels headlessly. The visible Windows walkthrough remains a release check.

## Windows build input

Bundle the full assets directory, including the ML model, with the database scripts.

```text
--add-data src/data/schema.sql:data src/data/identity_schema.sql:data src/assets:assets
```

The artifact belongs under `assets/models/` inside the package. scikit-learn, plotting tools, source datasets and provider keys stay outside the application bundle.
