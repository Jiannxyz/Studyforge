# AI Study Assistant integration

The assistant is available to an authenticated account with access to the selected topic through the existing workspace. Choose **Practice quiz**, **Explain topic**, **Summarize material**, or **Answer feedback**. Feedback uses a practice question from the selected topic. For a quiz, select one answer per question and choose **Check answers**. **Save as AI practice result** writes a clearly labeled practice score through Assessments and publishes the existing assessment change event.

## Configure Gemini

Choose a Gemini model that supports JSON structured output. The development environment and packaged application read configuration from the process environment. Configure it in the same terminal that launches StudyForge.

```bash
export STUDYFORGE_LLM_PROVIDER=gemini
read -r -p 'Supported Gemini model ID: ' STUDYFORGE_LLM_MODEL
export STUDYFORGE_LLM_MODEL
read -rsp 'Gemini API key: ' GEMINI_API_KEY; printf '\n'
export GEMINI_API_KEY
./.venv/Scripts/python.exe src/main.py
```

To test the Windows package, run its `StudyForge.exe` in that terminal. Supply credentials through local configuration. Keep the key out of command arguments, Git, build inputs, recorded demonstrations and support messages. Gemini is the initial provider exposed through a typed client interface. [Google model list](https://aistudio.google.com/docs/models) · [Gemini REST generation](https://ai.google.dev/api/generate-content) · [Structured output](https://ai.google.dev/gemini-api/docs/structured-output)

Use fictional educational examples for live verification. Before real use, confirm that the configured account, billing tier, audience, region and permitted data satisfy Google's terms and institutional policy. Google may process submitted content under different terms for paid and unpaid use. [Gemini API terms](https://ai.google.dev/gemini-api/terms)

## API Option behavior

- **API1** — An async Flet event awaits `httpx.AsyncClient`. The database authorization and cache operations run outside the network await. The rest of the workspace stays usable.
- **API2** — The student chooses a topic and task, enters educational content, and selects difficulty or question count where relevant. Prompts contain the topic title and entered fields. Internal account and topic IDs stay local.
- **API3** — Progress appears while generating. There is one request in flight per workspace, a three-second minimum interval between requests, a five-second connection timeout and a 25-second overall timeout.
- **API4** — Errors report configuration, connection, timeout, rate limiting, provider and malformed-response failures with user-facing text. No raw provider error body is displayed.
- **API5** — **Open saved response** reads the last successful response for that account, topic and task. The UI preserves the fetch time and labels it as saved. Failed requests leave it available. The generated content is encrypted in the local database and follows existing local backup and access rules. A database backup retains the cache present at snapshot time.
- **API6** — Requests have bounded inputs and outputs. There are no automatic retries, tools, functions, executable responses or provider redirects. The credential is sent in the provider-request header. Signing out discards workspace results and a stale session cannot commit an in-flight response to the cache.

Generated content can contain errors. The assistant sends material only after the user checks **Allow external processing** for the current request. Use generic notes and questions you are permitted to share. Offline, saved responses can still be opened. Course management, scheduling and the bundled ML predictor remain available without the API.

## Windows build input

Use the existing Flet pack commands with one additional `--add-data` entry. Supply all input pairs after the same flag.

```text
--add-data src/data/schema.sql:data src/data/identity_schema.sql:data src/assets/models/learning-risk-v1.json:assets/models
```

The artifact belongs under `assets/models/` inside the package. scikit-learn, plotting tools, source datasets and provider keys stay outside the application bundle.
