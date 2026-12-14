# StudyForge team assistant

The Windows 1.1.0-rc.2 package uses a fixed HTTPS service. The submitted v1.0.0 package keeps its original direct provider flow.

## Approve a computer

1. Have the student open **AI Study Assistant** and copy the selectable **Device ID** under **Task setup**. The ID is visible before sending notes. No Google account or API key is needed on the computer.
2. Confirm the request directly with the intended student or instructor. A local StudyForge account alone does not establish device approval.
3. In the team's Railway project, open **studyforge-gemini → Variables**. Append the 32-character device ID to `STUDYFORGE_APPROVED_DEVICES`, separated from the existing IDs by a comma. Preserve the other IDs. Apply the change and wait for deployment to succeed. Remove an ID in the same way to revoke it.
4. On the approved computer, choose a topic and task, enter fictional material, check **Allow external processing**, then select **Generate**. An existing session can retry once the deployment is ready. **Open saved response** works without contacting the service.

Approval is per Windows user profile. Every eligible StudyForge user sharing that profile can use its allowance. The app creates a signing key under `%LOCALAPPDATA%\StudyForge\.studyforge-assistant-device` with Windows user protection. It survives a change of demo database or ZIP folder. Never distribute this file. A new Windows profile requires fresh approval. The ID is a fingerprint of the public key, independent of the computer name or serial number.

## Operations

Keep `GEMINI_API_KEY` only in Railway service variables. Set `PORT=8080`, mount a persistent volume at `/data` and run one replica. The public URL is pinned in `src/services/ai_payload.py`. Keep control of that hostname for as long as clients use it. Changing it requires a new client build.

From the repository root with the project environment active, stage the limited Docker build context, then use the authenticated Railway CLI in the staging directory. Confirm the linked project and service before uploading.

```powershell
python -B gateway/stage.py
Set-Location dist/railway
railway status
railway up --service studyforge-gemini --environment production --detach -m "Deploy reviewed assistant gateway"
railway deployment list --service studyforge-gemini --environment production
```

Check **SUCCESS** on the new deployment. GET `/health` only indicates process availability. Verify provider access with a fictional exercise on an approved profile. A 403 at the access check means the ID needs approval. For a 401 check the system clock. When Gemini is busy, wait and retry manually.

## Data and usage

The desktop checks device approval with a signed, empty request after consent and topic authorization. Generation independently verifies the signature and timestamp and checks the fixed fields for one of the four learning tasks. The service receives the topic title and relevant learning text, forwards these to Gemini, and returns structured content. Device IDs and StudyForge account IDs are excluded from Gemini requests. The desktop rechecks local authorization before caching.

The gateway stores a device fingerprint, request signature and time for usage accounting. It deletes rows older than 24 hours during subsequent reservations. The application omits prompts, outputs and raw provider errors from logs. Hosting and provider systems may retain operational metadata. Use only fictional, non-sensitive data.

Each approved profile can make up to 20 attempts per rolling 24 hours with three seconds between requests. The team limit is 100 attempts per rolling 24 hours. Failed upstream attempts count. An unavailable ledger blocks generation. These caps limit requests. Hosting charges and the cost of each provider call still depend on the team's plans.
