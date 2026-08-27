# AqarFlow

AqarFlow is a production-oriented MVP for a white-label real-estate sales experience in Egypt. A visitor can describe what they want in English, Arabic, or a mix of both; receive three recommendations grounded in current inventory; inspect and compare units; ask project questions; and submit a qualified lead without creating an account.

The included company, projects, properties, prices, plans, and images are **fictional demo data**. They must not be presented as real listings.

## Product safeguards

- Only rows whose `status` is exactly `Available` can enter search or featured results.
- Language understanding never selects inventory. Python applies filters, scores candidates, and ranks the final list.
- Smart relaxation is bounded and every adjusted constraint is shown to the visitor.
- Project answers are retrieved from supplied project fields; unknown features are described as unlisted.
- Official sheet values are used for price, deposit, installment, delivery, and finishing. Only derived values such as remaining balance are calculated.
- Lead persistence happens before Gmail notification. A Gmail failure is logged and never deletes or invalidates the saved lead.
- Credentials are read from environment variables or Streamlit Secrets and are never rendered in the interface.

## Architecture

```text
Streamlit UI
  ├─ requirement extraction ── shared prompt/schema → OpenRouter, OpenAI, or Ollama
  ├─ inventory search ──────── available-only filter → deterministic ranking → top 3
  ├─ Ask NOVA AI ───────────── grounded company/policy router → existing inventory tools
  ├─ project questions ─────── grounded project field retrieval
  └─ lead submission ───────── Google Sheets append → Gmail notification

Repository interface
  ├─ demo mode: CSV inventory + local demo lead CSV
  └─ live mode: one Google Spreadsheet
```

Key modules:

- `app.py` — Streamlit composition and session flow.
- `src/models.py` — typed domain records.
- `src/llm.py` — provider-neutral multilingual extraction with OpenRouter, OpenAI, and Ollama adapters.
- `src/matching.py` — availability, hard filters, match weights, disclosed relaxation, payment math.
- `src/quick_filters.py` — composable homepage filter toggles and safe merge rules for manual queries.
- `src/sheets.py` — demo and Google Sheets repositories.
- `src/knowledge.py` — grounded project information retrieval.
- `src/ask_nova.py` and `components/ask_nova.py` — grounded NOVA assistant routing and chat UI.
- `src/company_knowledge.py` and `data/company-knowledge.json` — bilingual fictional company FAQs and policies.
- `src/leads.py` and `src/email_service.py` — save-first lead workflow and Gmail adapter.
- `components/` — theme, cards, details, comparison, lead form, and incremental all-properties browsing.
- `data/` — replaceable fictional development inventory.

See [`ASK_NOVA_AI.md`](ASK_NOVA_AI.md) for the assistant architecture, guardrails, demo knowledge replacement, and future integration points.

## Property discovery

Homepage quick filters are multi-select controls. They do not search until the visitor selects **Show Best Matches**, and they can be combined safely with a typed request. The qualitative **Lowest Down Payment** option never invents a numeric financial limit; it only gives lower-deposit candidates a relative preference within the compatible inventory.

Featured inventory is limited to three available units. **View All Properties** opens `?view=properties`, renders the same property cards from the shared repository, and initially shows 12 available units with **Load More** for the next batch. No separate inventory copy is maintained.

## Local installation

Python 3.11 or 3.12 is recommended.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

python -m pip install -r requirements.txt
copy .env.example .env       # Windows
# cp .env.example .env       # macOS/Linux
streamlit run app.py
```

The default `DATA_MODE=demo` starts without Google credentials. Language extraction defaults to local Ollama, as described below. Demo lead submissions append to `data/demo_leads.csv`, which is ignored by Git. On Streamlit Community Cloud, use live Google Sheets mode because the local filesystem is ephemeral.

## Configuration and white-labeling

All company identity is centralized in `src/config.py` and can be replaced without editing the UI:

| Variable | Purpose |
| --- | --- |
| `COMPANY_NAME`, `COMPANY_SHORT_NAME` | Display identity |
| `COMPANY_LOGO_URL` | Public HTTPS logo URL; an initials mark is used when blank |
| `COMPANY_EMAIL`, `COMPANY_PHONE`, `COMPANY_LOCATION` | Contact and lead destination |
| `COMPANY_DESCRIPTION`, `PAGE_TITLE` | Site copy and browser title |
| `PRIMARY_COLOR`, `ACCENT_COLOR` | Brand palette |
| `DATA_MODE` | `demo` or `google_sheets` |
| `LLM_PROVIDER` | `openrouter`, `openai`, or `ollama` (default) |
| `LLM_TIMEOUT_SECONDS` | Shared OpenRouter/OpenAI timeout and default Ollama generation timeout; defaults to 6 seconds |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | OpenRouter credential and configurable model; model defaults to `openrouter/free` |
| `OPENROUTER_SITE_URL`, `OPENROUTER_APP_NAME` | Optional OpenRouter attribution metadata |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | Local service URL and model; defaults to `http://localhost:11434` and `granite3.3:latest` |
| `OLLAMA_HEALTH_TIMEOUT_SECONDS`, `OLLAMA_TIMEOUT_SECONDS` | Local health timeout and optional Ollama-specific generation-timeout override |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Direct OpenAI credential and explicitly selected model |
| `GOOGLE_SPREADSHEET_ID` | Live operational spreadsheet |
| `[google_service_account]` | Preferred Streamlit Secrets table for hosted Google Sheets authentication |
| `GOOGLE_CREDENTIALS_JSON` | Existing inline JSON/file-path credential input used for local OAuth fallback and Gmail |
| `GMAIL_SENDER` | Authorized Gmail sender address |
| `INVENTORY_CACHE_TTL` | Inventory refresh interval in seconds |

Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` for local Secrets testing. Never commit the resulting file.

## Google Sheets setup

Create one spreadsheet with these exact worksheet names and a header row in row 1.

### `Properties`

`property_id`, `project_id`, `title`, `property_type`, `location`, `price`, `area_m2`, `bedrooms`, `bathrooms`, `down_payment`, `installment_amount`, `installment_frequency`, `installment_years`, `delivery_date`, `finishing`, `status`, `featured`, `cover_image_url`, `image_urls`, `floor_plan_url`, `last_updated`

Use `|` between multiple image URLs. Only the literal status `Available` is recommended. Typical installment frequencies are `Monthly`, `Quarterly`, `Semi Annual`, or `Annual`.

### `Projects`

`project_id`, `project_name`, `developer`, `location`, `description`, `amenities`, `delivery_information`, `maintenance_information`, `reservation_information`, `project_image_urls`

Use `|` between amenities and between project images. Project images belong here; do not duplicate them into every property row.

### `Leads`

`lead_id`, `created_at`, `name`, `phone`, `budget`, `max_down_payment`, `desired_property_type`, `desired_location`, `bedrooms`, `purpose`, `preferred_contact_time`, `interested_property_id`, `interested_project_id`, `match_score`, `lead_status`, `conversation_summary`

### `Viewings`

`viewing_id`, `lead_id`, `property_id`, `requested_date`, `requested_time`, `status`, `created_at`

The Viewings tab is reserved for the next scheduling step and is not written by V1.

Enable the Google Sheets API in a Google Cloud project. Share the private spreadsheet with the Service Account email as Editor; do not enable public-link access. Set `GOOGLE_SPREADSHEET_ID` and change `DATA_MODE` to `google_sheets`.

Google Sheets authentication uses this priority:

1. The nested `st.secrets["google_service_account"]` table on Streamlit Community Cloud.
2. The existing `GOOGLE_CREDENTIALS_JSON` value for local development. It may contain inline authorized-user/service-account JSON or a local path such as `token.json`.
3. If neither source exists, the repository raises a safe configuration error, the app logs the missing configuration without credential values, and the normal inventory-loading error UI is shown.

The Service Account is created directly from the in-memory Secrets dictionary and is given only `https://www.googleapis.com/auth/spreadsheets`, the scope already required for reading inventory and appending leads. No credential or private-key file is written to disk.

## Gmail API setup

Enable the Gmail API in the same Google Cloud project.

- Google Workspace: configure domain-wide delegation for the service account and the `https://www.googleapis.com/auth/gmail.send` scope. Add a `delegated_user` field containing the authorized mailbox to the secret JSON, and set `GMAIL_SENDER` to the same mailbox.
- Consumer Gmail: generate an OAuth authorized-user credential with a refresh token and the Gmail send scope outside the deployed app, then store that JSON as `GOOGLE_CREDENTIALS_JSON`.

The credential also needs Sheets access. Test both a sheet append and an email from the deployment environment before launch. If Gmail fails after a sheet append, the visitor still sees a successful submission and the technical error is written to `logs/aqarflow.log`.

Gmail authentication is unchanged by the Streamlit Service Account addition. It continues to use `GOOGLE_CREDENTIALS_JSON` plus `GMAIL_SENDER`. When Sheets uses `[google_service_account]`, leave `GOOGLE_CREDENTIALS_JSON` blank unless Gmail is also configured; for hosted Gmail, store the required JSON inline in Secrets rather than referring to a local `token.json` path.

## Language provider setup

The application has one provider-neutral generation interface. All providers receive the same real-estate instructions and structured requirement schema. The selected provider only performs language understanding; deterministic Python verification remains the final authority for extracted requirements, and Python still filters availability, applies constraints, calculates scores, and ranks properties. Switching providers requires configuration only.

Every provider uses `LLM_TIMEOUT_SECONDS` (default 6 seconds). `OLLAMA_TIMEOUT_SECONDS` can optionally override it for local Ollama generation. A missing key, unreachable service, timeout, server error, empty response, or malformed structured response is logged safely and falls back directly to deterministic extraction. Providers are not silently chained.

### OpenRouter

OpenRouter uses the official OpenAI Python client with the OpenAI-compatible endpoint:

```text
LLM_PROVIDER=openrouter
LLM_TIMEOUT_SECONDS=6
OPENROUTER_API_KEY=...
OPENROUTER_MODEL=openrouter/free
OPENROUTER_SITE_URL=
OPENROUTER_APP_NAME=AqarFlow
```

`OPENROUTER_MODEL` is always configurable because free-model availability can change. The site URL and app name only provide optional request attribution.

### Direct OpenAI

Direct OpenAI uses the normal OpenAI endpoint and the Responses API. It never routes through OpenRouter:

```text
LLM_PROVIDER=openai
LLM_TIMEOUT_SECONDS=6
OPENAI_API_KEY=...
OPENAI_MODEL=YOUR_MODEL_NAME
```

Choose an available model explicitly in `OPENAI_MODEL`.

### Local free development with Ollama

Ollama is the default when `LLM_PROVIDER` is omitted. Configure `.env` with:

```text
LLM_PROVIDER=ollama
LLM_TIMEOUT_SECONDS=6
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=granite3.3:latest
```

Start Ollama and confirm the configured model is installed:

```bash
ollama serve
ollama list
```

`ollama list` must include `granite3.3:latest`. If it is missing, install it manually:

```bash
ollama pull granite3.3:latest
```

AqarFlow checks that the service is reachable and that the configured model exists before generation. It never downloads a model automatically. Then run:

```bash
streamlit run app.py
```

On Windows with the project virtual environment, the equivalent command is:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

No OpenRouter or OpenAI key is required when `LLM_PROVIDER=ollama`.

For hosted production, prefer OpenRouter or direct OpenAI with credentials stored in the hosting platform's secret environment variables. Ollama remains a local-development option unless you intentionally operate a reachable production Ollama server. Only the selected provider's credential is required.

Automated tests mock all three providers and make no live external LLM requests.

## Images and Supabase Storage

The sheets contain public HTTPS URLs, not image binaries. A practical Supabase setup is:

1. Create public buckets such as `project-images`, `property-images`, and optionally `floor-plans`.
2. Store shared exteriors, amenities, landscaping, and master plans under the project.
3. Store unit interiors and unit-specific floor plans under the property ID.
4. Paste public CDN URLs into the matching sheet fields, separated with `|` for galleries.
5. Keep sensitive documents in a private bucket; this MVP expects only public marketing images.

Any storage provider with stable public HTTPS URLs can replace Supabase without code changes.

## Replace the demo data

1. Copy the CSV headers into the four Google tabs.
2. Import and validate client inventory, especially status and financial fields.
3. Replace fictional image URLs with client-approved public URLs.
4. Set `featured=true` on three or four available units.
5. Configure company identity and credentials.
6. Switch to `DATA_MODE=google_sheets` and run the acceptance flow before publishing.

## Tests

```bash
python -m pytest -q
```

The suite covers multilingual parsing, unavailable-unit exclusion, strict filtering, ranking, normalized match scores, smart relaxation, payment calculations, missing inventory, lead creation, sheet mapping, save-before-email behavior, and grounded project answers. External services are mocked.

## Streamlit Community Cloud deployment

1. Push the repository to a private GitHub repository.
2. Create a Streamlit Community Cloud app with `app.py` as the entrypoint.
3. Open **App → Settings / Advanced settings → Secrets**.
4. Paste the production TOML using `.streamlit/secrets.toml.example` as a guide. Add `GOOGLE_SPREADSHEET_ID` at the top level and the complete `[google_service_account]` table exactly as downloaded from Google Cloud.
5. Use `DATA_MODE="google_sheets"`; do not rely on demo lead CSV storage in production.
6. Do not upload `credentials.json`, `token.json`, a Service Account JSON file, `.env`, or `.streamlit/secrets.toml` to GitHub.
7. Confirm that the private spreadsheet is shared with `client_email` as Editor and that Gmail delegation/OAuth works if email notifications are enabled.
8. Validate mobile layout, image accessibility, lead append, and email receipt before sharing the URL.

Minimal hosted Sheets configuration:

```toml
DATA_MODE = "google_sheets"
GOOGLE_SPREADSHEET_ID = "YOUR_SPREADSHEET_ID"

[google_service_account]
type = "service_account"
project_id = "YOUR_GOOGLE_CLOUD_PROJECT_ID"
private_key_id = "YOUR_PRIVATE_KEY_ID"
private_key = """-----BEGIN PRIVATE KEY-----
YOUR_PRIVATE_KEY_MATERIAL
-----END PRIVATE KEY-----
"""
client_email = "YOUR_SERVICE_ACCOUNT_EMAIL"
client_id = "YOUR_SERVICE_ACCOUNT_CLIENT_ID"
auth_uri = "https://accounts.google.com/o/oauth2/auth"
token_uri = "https://oauth2.googleapis.com/token"
auth_provider_x509_cert_url = "https://www.googleapis.com/oauth2/v1/certs"
client_x509_cert_url = "YOUR_SERVICE_ACCOUNT_X509_CERT_URL"
universe_domain = "googleapis.com"
```

## Security and operations

- `.env`, Streamlit secrets, OAuth tokens, service-account files, logs, and local demo leads are Git-ignored.
- Grant only Sheets and Gmail-send scopes; rotate leaked credentials immediately.
- Keep the spreadsheet private and limit edit access.
- Use public storage only for approved marketing images.
- Logs contain technical errors and lead IDs but should not log raw credentials or full conversation content.
- Sheet rows are operational data; establish backups and retention rules with the client.

## Known MVP limitations

- No customer accounts, admin panel, CRM, WhatsApp, sales-rep assignment, or analytics.
- Project knowledge is limited to fields in the Projects sheet; it does not index brochures or contracts.
- Nearby-location relaxation uses a small configured map and should be customized per client geography.
- No live calendar booking; the Viewings schema only prepares the next version.
- Inventory cache can be several minutes behind the source. Reduce `INVENTORY_CACHE_TTL` where operationally necessary.
- Gmail authentication setup differs between Workspace and consumer accounts and must be completed outside the app.

## V2 roadmap (documented, not implemented)

- Company dashboard and demand analytics
- Supabase/PostgreSQL inventory database
- Admin and inventory management
- WhatsApp and automated follow-up
- Sales-rep assignment and CRM integrations
- Advanced lead scoring and conversion analytics
- Multi-company administration and custom domains
- Advanced viewing scheduling
- Production frontend migration when scale and product maturity justify it
