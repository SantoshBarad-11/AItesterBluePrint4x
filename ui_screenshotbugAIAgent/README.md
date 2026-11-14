# AITester4x - Screenshot to Bug Reporter (web UI)

Light-mode front end for the n8n workflow
[`08_screenshot_Bugreporter_AIAgent_CheckField_UI.json`](../chapter_08_n8n/Agent/08_screenshot_Bugreporter_AIAgent_CheckField_UI.json).

Drop a screenshot, optionally add logs / steps / environment, and the workflow drafts a complete
bug report with DeepSeek V4.1 Flash and files it as a Jira bug with the screenshot attached.

No build step, no runtime dependencies: static files plus one Vercel function.

## Files

| File | Purpose |
| --- | --- |
| `index.html` | The form, result panels and connection dialog |
| `styles.css` | Indigo `#2563EB` on slate, light mode only |
| `app.js` | Dropzone, image preview, client-side compression, submit handling |
| `api/submit.js` | Serverless proxy that forwards the upload to the n8n form webhook |
| `vercel.json` | 60s function duration and security headers (incl. CSP) |
| `.env.example` | Template for the endpoint configuration - never commit a real `.env` |

## How the upload reaches n8n

The page posts `multipart/form-data` to `/api/submit`. The function forwards the body byte-for-byte
to `https://<your-n8n-host>/form/<webhookId>`.

A proxy is used rather than a direct browser POST because n8n's form webhook sends no CORS
response headers - the browser could submit but never read the result.

### Field order matters

n8n's Form Trigger handler indexes the uploaded parts positionally:

```js
const entryIndex = Number(key.replace(/field-/g, ''));
const field = isNaN(entryIndex) ? null : formFields[entryIndex];
```

`app.js` therefore builds the payload by hand, always appending exactly five parts in the same
order as the trigger's `formFields.values`:

| Part | Trigger field | Type | Notes |
| --- | --- | --- | --- |
| `field-0` | Screenshot | file | Required. Becomes the binary key `Screenshot` |
| `field-1` | Error logs | textarea | Optional |
| `field-2` | Steps you took | textarea | Optional |
| `field-3` | Severity | dropdown | Optional, one of `S0 Blocker` … `S4 Trivial` |
| `field-4` | Environment | text | Optional |

The key detail: the trigger is pinned at `typeVersion: 2.2`, and for versions below `2.4` n8n
derives the binary property name from the field **label**, not `fieldName`. Index 0 is labelled
`Screenshot`, so the vision chain reads `binaryImageDataKey: "Screenshot"` correctly.

If you edit the form in n8n, keep the field order identical or update `buildPayload()` in
[app.js](./app.js) to match.

Empty optional fields are still sent as empty parts - the prompt uses
`{{ $json['Error logs'] || 'None provided' }}`, and an empty string is falsy, so it falls back
cleanly.

## Configuration

Set these in Vercel under **Project → Settings → Environment Variables**, then redeploy. They are
read at request time, so a restart is enough - no rebuild needed.

| Variable | Required | Description |
| --- | --- | --- |
| `N8N_BASE_URL` | yes* | Your n8n host, e.g. `https://your-workspace.app.n8n.cloud` |
| `N8N_FORM_PATH` | no | Form path. Defaults to `/form/f7e42273-5158-4492-bb35-ca4c9b742485` (the trigger's `webhookId`) |
| `N8N_FORM_URL` | no | Full form URL. Takes precedence over `N8N_BASE_URL` |

\* Only one of `N8N_BASE_URL` / `N8N_FORM_URL` is required.

Until one is set, the UI shows a banner and refuses submissions rather than failing silently.

The client cannot redirect the proxy at an arbitrary host - loopback, link-local and RFC1918
targets are rejected - so the deployed function cannot be used as an open relay.

## Deploy

```powershell
cd C:\AITesterBlueprint4x\ui_screenshotbugAIAgent
npx vercel deploy --prod
```

Or push to a Git branch connected to the Vercel project - `vercel.json` is picked up automatically.

## Local development

```powershell
npx vercel dev
```

`vercel dev` serves the static files and runs `api/submit.js` with your project's environment
variables, so the proxy path behaves the same as production.

## Operational notes

- **Deployment protection.** Vercel's *Vercel Authentication* blocks anonymous access. Leave it
  off (Settings → Deployment Protection) or external testers will hit a login wall.
- **Respond mode.** The Form Trigger has no `responseMode` parameter, so n8n defaults to
  *Form Is Submitted* (`onReceived`). n8n acknowledges the upload immediately and keeps processing.
  The workflow's `Bug Filed (Form Ending)` node therefore never renders - harmless here, since this
  UI has its own success screen. To make the response wait for the whole workflow, set
  **Respond When → Workflow Finishes** on the trigger in n8n; the proxy already allows 55s.
- **Upload size.** Vercel Hobby caps request bodies at 4.5 MB. `app.js` downscales any image over
  3.4 MB to 1920px on the long edge and re-encodes it as JPEG before uploading.
- **Jira credential.** `Create Jira Bug` and `Attach Screenshot` need a live Jira credential on the
  n8n instance; the DeepSeek node needs `deepSeekApi`.
