# Ask NOVA AI

Ask NOVA AI is a customer-facing, bilingual property assistant layered on top of the existing AqarFlow/NOVA application. It answers company and policy questions, retrieves project and unit facts, runs property recommendations, and compares grounded inventory values without creating a second inventory or ranking engine.

All company contact details, policies, projects, properties, prices, and payment plans in the current repository are fictional demo data.

## Architecture

```text
Streamlit chat panel (`components/ask_nova.py`)
  ├─ session-scoped conversation and requirement context
  ├─ current property/project/compare context
  └─ compact results → existing property/project views

Grounded router (`src/ask_nova.py`)
  ├─ deterministic intent classification → company_info / company_policy /
  │   property_search / inventory_availability / property_details /
  │   project_list / project_details / project_recommendation / comparison /
  │   clarification_required / general_real_estate / unknown
  ├─ company tools → `src/company_knowledge.py`
  ├─ policy tools  → `data/company-knowledge.json`
  ├─ property tools → existing `Property` records
  ├─ project tools  → existing `Project` records and `src/knowledge.py`
  ├─ recommendations → existing `src.llm.extract_requirements`
  │                    + `src.matching.search_properties`
  └─ comparisons → existing `src.comparison` / Arabic comparison logic

Existing repository (`src/sheets.py`)
  ├─ demo CSV inventory
  └─ Google Sheets inventory
```

The assistant receives in-memory records returned by the configured repository. It does not read an additional property file, copy property records into chat storage, or send the full inventory to an LLM.

## Company demo information

Company contact details and general policies live in [`data/company-knowledge.json`](data/company-knowledge.json). The file has an explicit `demo_data` marker and separate English and Arabic policy text.

To replace the demo company information:

1. Update the `company` values.
2. Replace each policy's `en` and `ar` text with approved wording.
3. Keep policy keys stable, or update their routing terms in `src/company_knowledge.py`.
4. Have legal/commercial owners approve reservation, cancellation, pricing, and disclaimer wording before production use.

This file is intentionally separate from property/project inventory because office hours and company-wide policies are not unit attributes.

## Property and project tools

`src/ask_nova.py` exposes small grounded functions rather than building large prompts:

- `get_property_by_id()` resolves a current or explicitly mentioned unit.
- `get_project_by_id()` and `search_projects()` resolve project context.
- `route_nova_message()` classifies the message before any old search requirements are used.
- `search_nova_properties()` calls the existing multilingual requirement extractor and deterministic matcher.
- Inventory-availability questions apply exact filters to `Available` records and report the real count; they never substitute another property type.
- Project recommendations either aggregate the existing ranked property matches or ask which grounded metric to use.
- `answer_property_question()` renders only fields present on the current `Property` record.
- Existing project knowledge functions answer amenities, delivery, maintenance, reservation, developer, location, and project inventory questions.
- Existing comparison summary logic handles multi-property comparisons. Lowest price, area, or down-payment questions are calculated directly from current available records.

Search continues to exclude `Reserved` and `Sold` units through the existing `available_properties()` behavior. Direct questions about a known unavailable unit still report its actual current status.

## AI and grounding behavior

The current LLM integration is used only to extract structured requirements for recommendation requests. It receives the customer's current message and known inventory locations—not the property inventory. Python verifies extracted values, applies availability rules, filters, scores, and ranks units.

Company FAQs, policies, property facts, project facts, and comparisons are deterministic. They do not ask an LLM to recreate inventory facts. Arabic is the default response language; clearly English-only customer messages may receive English. The `NOVA_SYSTEM_PROMPT` constant documents the same language and non-hallucination contract for any future response-phrasing layer.

When a fact is not present, Ask NOVA AI uses a confirmation response instead of inventing an answer:

- English: “I don't have confirmed information for that yet. A NOVA sales advisor can confirm it for you.”
- Arabic: “المعلومة دي مش متوفرة عندي بشكل مؤكد حاليًا، ويقدر مستشار مبيعات من NOVA يأكدها لك.”

## Conversation and page context

Chat messages, the active structured requirements, and result IDs live only in Streamlit session state. They survive normal Streamlit reruns during the active browser session but are not written to the lead sheet or browser storage.

Follow-up recommendation messages merge into the active Ask NOVA requirement context. “New search,” “start over,” “بحث جديد,” and the chat's **Clear** action reset that context.

When available, the app passes:

- the currently opened property ID;
- the current project page ID;
- existing comparison property IDs; and
- the assistant's latest result IDs.

This lets questions such as “What's the down payment?” or “Tell me more about this project” resolve without duplicating detail routes.
The first three property result IDs support minimal ordinal follow-ups such as “الأولى مقدمها كام؟”. Project-list and recommendation result IDs similarly support references such as “المشروع التاني فين؟”. If a value question has no resolvable entity context, NOVA asks which unit or project the customer means instead of searching or inventing a value.

## UI behavior

- Desktop: fixed bottom-right launcher and a constrained chat panel.
- Mobile: nearly full-screen panel with safe viewport insets.
- Welcome text, controls, progress copy, suggestions, and the input placeholder are Arabic by default.
- Native Streamlit chat input provides Enter-to-send, Shift+Enter line breaks, and an empty-input disabled send control.
- Suggestion buttons queue normal chat requests through the same router.
- A small browser component scrolls the panel to the newest message when permitted.
- Property cards use current inventory data and open the existing property details experience.
- Project actions open the existing project route.

## Connecting or changing the LLM

No separate AI credentials are required for Ask NOVA. It reuses `LLM_PROVIDER` and the selected OpenRouter, direct OpenAI, or Ollama configuration documented in `README.md`.

To replace the extraction provider, keep the callable contract used by `search_nova_properties()`:

```python
extractor(text, known_locations=(), existing=None) -> Requirements
```

The replacement must preserve the evidence checks and return `None` for unstated requirements. Do not move inventory selection or ranking into the model.

## Future CRM, WhatsApp, and booking integration

Future handoff integrations should consume an explicit user action and verified structured context after the assistant response. Suitable extension points are:

- a handoff CTA in `components/ask_nova.py`;
- a separate service beside `src/leads.py`;
- ID-only references to properties/projects; and
- save-first external notification semantics.

Do not make company FAQ messages or property saving create leads automatically. CRM, WhatsApp, calendar booking, and automatic lead qualification are not implemented in this MVP.

## Tests

`tests/test_ask_nova.py` covers Egyptian-Arabic company and policy variants, explicit route domains, Arabic defaults, clarification, state isolation, verified financial extraction, qualitative lowest-down-payment behavior, project listing, contextual and ordinal references, comparisons, guardrails, and empty inventory. `tests/test_nova_boom.py` executes the required ten-query orchestration matrix plus commercial-type normalization, property/project ordinal context, actual availability counting, and stale-state isolation. Streamlit interaction tests cover the localized launcher, welcome state, suggestion chips, input, and a complete company FAQ submission.

Run all tests with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
