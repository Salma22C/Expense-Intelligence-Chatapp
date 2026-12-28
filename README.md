# Expense Intelligence Chatapp

A multimodal AI expense-processing application built for **Tareeq Field
Services**, a fictional Egyptian field-services company, as part of the ITIDA
Applied AI & GenAI Development individual assignment.

The application helps technicians submit expenses using natural-language
messages (including Egyptian Arabic), receipt images, or both. It extracts
structured expense records, requests missing information and human confirmation,
retains original evidence, and gives finance users a dashboard of saved
expenses.

## Table of contents

- [Problem and requirements](#problem-and-requirements)
- [Features](#features)
- [Architecture and project structure](#architecture-and-project-structure)
- [Data model and design decisions](#data-model-and-design-decisions)
- [Setup and execution](#setup-and-execution)
- [Example usage](#example-usage)
- [Testing and evaluation](#testing-and-evaluation)
- [Reliability and known limitations](#reliability-and-known-limitations)

## Problem and requirements

Technicians submit fuel, parking, spare-parts and meal expenses in inconsistent
formats. Finance staff must manually interpret messages and receipts, enter
records, and avoid mistakes in reimbursement calculations.

The application addresses the assignment requirements as follows:

| Assignment requirement | Implementation |
| --- | --- |
| Chat input and image attachments | Streamlit chat |
| Structured model response | Gemini structured output, validated with Pydantic |
| Persistent expenses | SQLite database with four related tables |
| View saved records | Finance dashboard and status filters |
| Never guess uncertain amounts | Nullable extraction fields, clarification and explicit confirmation |
| Retries and visible failures | Bounded SDK retries, visible error messages, manual extraction retry and developer logs |

## Features

- Manual technician identification and registration.
- Text-only, image-only and combined text-and-image expense submission.
- Multiple expense extraction from one submission.
- Fixed expense categories: fuel, parking, spare_parts, meals and other.
- EGP-only expense records; no automatic foreign-currency conversion.
- Original message and receipt retention, supporting evidence and SHA-256 receipt hashes.
- Pending expenses and individual clarification forms.
- Positive, precise financial amount validation and required expense dates.
- Possible-duplicate warnings and explicit confirmation for a separate payment.
- A finance dashboard that separates completed expenses from pending and review records.
- Bounded API retries, visible failures, and recovery using the saved submission.

## Architecture and project structure

The application separates the presentation, extraction, validation, business and
persistence responsibilities.

```mermaid
flowchart TD
    A[Technician: text or receipt] --> B[Streamlit chat]
    B --> C[Save original submission and receipt]
    C --> D[Gemini extraction]
    D --> E{Extraction successful?}
    E -->|No| F[Report failure and allow retry]
    F --> D
    E -->|Yes| G[Pydantic candidate validation]
    G --> H[Business rules and clarification questions]
    H --> I[Save pending expenses]
    I --> J[Technician clarification and confirmation]
    J --> K[Validate completed expense]
    K --> L{Possible duplicate?}
    L -->|Yes| M[Needs review]
    M -->|Separate payment confirmed| K
    L -->|No or duplicate explicitly resolved| N[Completed expense]
    N --> O[Finance dashboard]
    I --> O
    M --> O
```

Main project files:

```text
Expense Intelligence Chatapp/
├── main.py                 # Streamlit chat and workflow coordination
├── src/
│   ├── __init__.py
│   ├── schemas.py          # Pydantic models and expense categories
│   ├── extraction.py       # Gemini API, extraction prompt and retry configuration
│   ├── business.py         # Clarification rules and completion eligibility
│   ├── database.py         # SQLite initialization, queries and transactions
│   └── views.py            # Clarification forms and finance dashboard
├── tests/                  # Automated tests and synthetic fixtures
├── config.json             # Model selection and non-secret settings
├── pyproject.toml          # Python dependencies
├── uv.lock                 # Locked dependency versions
├── .env.example            # API-key placeholder (no real secrets)
├── .gitignore
└── README.md

Generated locally at runtime (not committed):
data/expenses.db
uploads/
.env
.venv/
```

The application also uses separate live smoke-test and synthetic receipt
generation scripts during development. Include them in the repository only if
they contain no secrets or real financial records.

## Data model and design decisions

### SQLite relationships

| Table | Purpose |
| --- | --- |
| technicians | Technician ID and name |
| submissions | Original message, receipt path, hash and technician reference |
| expenses | Individual expense candidates, financial values, dates, evidence and status |
| clarifications | Questions, answers and clarification timestamps for an expense |

A technician may create multiple submissions. One submission may contain multiple
expenses, and one expense may have multiple clarification records.

### Important decisions

| Decision | Reason / trade-off |
| --- | --- |
| SQLite | Simple local persistence with relational constraints and transactions; suitable for a small training application |
| Pydantic models | Structured candidate validation and stricter completed-expense requirements; validation alone cannot establish factual correctness |
| Decimal in Python; integer piastres in SQLite | Preserves two-decimal-place financial amounts without binary floating-point arithmetic |
| EGP only | Avoids guessing exchange rates or misinterpreting foreign amounts |
| Original receipt files and SHA-256 hashes | Retains evidence and identifies identical image bytes; hash retention alone does not prevent duplicate reimbursement |
| Pending records in the expenses table | Supports partial extraction and later completion without creating a second expense |
| Clarification history in a separate table | Supports traceability and links answers to the original expense |
| Explicit amount confirmation | Reduces the risk of accepting a plausible but incorrect model output |
| Flag possible duplicates | Allows legitimate repeated payments rather than automatically deleting similar records |

For example, 250.50 EGP is represented as Decimal("250.50") in Python and
stored as 25050 piastres in SQLite.

### Expense states

- **PENDING:** extracted but missing information or waiting for confirmation.
- **NEEDS_REVIEW:** a possible duplicate requires additional confirmation.
- **COMPLETED:** the required fields have passed validation and the technician
  has confirmed the exact EGP amount.
- **CANCELLED:** a supported database status; the current interface does not
  provide a dedicated cancellation workflow.

Completed totals exclude pending, review and cancelled records. Completion
indicates an eligible expense record, not that a real payment has been issued.

## Setup and execution

### Prerequisites

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- Gemini API key
- A Gemini model available to the API key that supports structured output and
  image input

### 1. Install dependencies

From the project root:

```powershell
uv sync
```

### 2. Configure API access

Create a local `.env` file (or copy `.env.example` if present).

```dotenv
GEMINI_API_KEY=your_api_key_here
```

Never place a real API key in this README, `config.json`, or committed files.

Check the `model` field in `config.json`. Live smoke checks were successfully
performed using `gemini-3.5-flash-lite` as the smoke-test model; availability may
vary by account and over time. The main application uses the separately
configured `model` field. No implicit model fallback is assumed.

### 3. Launch Streamlit

```powershell
uv run streamlit run main.py
```

Open the local URL printed in the terminal, typically http://localhost:8501.

The database and upload directory are created as needed. No manual database
setup is required.

## Example usage

1. Select **Technician Chat** and register a technician using an ID and name.
2. Enter a message such as `دفعت 120 جنيه بنزين النهارده`.
3. Alternatively, attach an image of a receipt. A synthetic receipt can be
   used for a receipt-only test.
4. Review the extracted pending record and original evidence in the
   clarification interface.
5. Provide missing information, correct any extracted values if needed, and
   explicitly confirm the exact amount in EGP.
6. Review any possible-duplicate warning before confirming a separate payment.
7. Switch to **Finance Dashboard** to view records, filter by status, inspect
   evidence, and see totals for completed expenses.

Example: a message reporting 120 EGP for fuel and 30 EGP for parking leads to
two expense records linked to the same submission. A receipt for 250.50 EGP
of fuel leads to a pending record storing 25050 piastres.

## Testing and evaluation

### Automated tests

```powershell
uv run python -m compileall -q main.py src tests
uv run pytest -v
```

The test suite was developed incrementally, covering schema validation,
database integration, persistence and business rules. Earlier local runs
reported the following milestones:

| Development milestone | Cumulative passing tests reported |
| --- | ---: |
| Pydantic schemas | 18 |
| SQLite table and integration checks | 22 |
| Persistence functions | 33 |
| Business and clarification rules | 40 |

A later run after the database clarification update was also reported as passing,
without a new test count.

**Final automated test result:** all tests passed in the developer's local
environment after the Streamlit clarification interface and finance dashboard
were integrated (reported December 28, 2026). The exact final test count was not
provided; 40 is the last explicitly reported cumulative count, not necessarily
the final count. Rerun the commands above to independently verify the current
checkout.

Coverage includes required and nullable fields, invalid amounts and categories,
multiple and empty extraction results, valid monetary precision, submission ID
constraints, relational database constraints, persistence and clarification rules.
These tests do not by themselves establish accuracy for all future LLM outputs.

### Live model smoke tests

Three live smoke checks were reported as passing with `gemini-3.5-flash-lite`:

1. Arabic text with multiple expenses and a relative date.
2. An unknown amount, which was returned as null.
3. A synthetic receipt containing a fuel expense of 250.50 EGP.

If the smoke-test script is included, select its configured test mode and run:

```powershell
uv run smoke_test.py
```

These are live API checks, not deterministic unit tests. They may consume API
quota and their outputs can vary.

### Manual end-to-end test results

The following observations were recorded during local Streamlit development
using synthetic data. They are not a formal benchmark of model accuracy.

| Test | Expected behavior | Observed result |
| --- | --- | --- |
| Technician registration | Record saved and recognized | Pass (reported) |
| Single expense | Fuel, 120 EGP, pending, amount confirmation requested | Pass; database showed 12000 piastres |
| Multiple expenses | Three records for 120 EGP fuel, 30 EGP parking and 80 EGP meals | Pass; three distinct expense IDs shared the same submission ID |
| Unknown amount | Store null, ask for the exact amount, remain pending | Pass for amount safety; model also missed the explicitly stated relative date and asked for it |
| Missing date | Ask for date instead of defaulting to today | Pass; date clarification displayed |
| Receipt-only | Extract fuel, 250.50 EGP | Pass; receipt also displayed later in the evidence view |
| Text plus receipt | One expense, not one per modality | Pass; repeated submissions produced separate pending records |
| Conflicting text and receipt amounts | Abstain on conflicting amount and request clarification | Baseline failed; improved prompt passed the repeated example |
| Non-expense message | No expense extracted | User reported completion; exact row-count verification not recorded |
| Foreign currency (50 USD) | Do not treat it as EGP or convert automatically | Pass; spare-parts category, unknown amount and clarification request |
| Invalid model configuration | Visible failure, no crash, original submission retained | Pass; visible error observed |
| Manual retry after recovery | Recover after restoring a working model | Successful retry reported; original submission ID not independently checked |
| Clarification completion | Update original pending record with confirmed data | Pass; expense #6 completed |
| Possible duplicate | Display warning before accepting a separate payment | Pass; warning referencing expense #8 observed |
| Finance dashboard | Show saved records and financial totals | Pass; dashboard displayed totals, counts and statuses |

Duplicate confirmation was exercised on synthetic test data, including records
that represented the same receipt. Consequently, development dashboard totals
are test data and must not be treated as real payable reimbursements.

### Prompt improvement experiment: conflicting evidence

A combined submission reported **350 EGP** in the message, but the attached
receipt displayed **250.50 EGP** for the same fuel expense.

| Stage | Extracted amount | Assessment |
| --- | --- | --- |
| Baseline prompt | 250.50 EGP | Model silently preferred the receipt; expense remained pending and required confirmation |
| Improved prompt | null | Model abstained and asked for the exact EGP amount |

The prompt was improved with explicit rules to compare text and receipt amounts
for the same expense, preserve conflicting evidence, and return null instead of
guessing or combining amounts. The repeated scenario produced the desired
abstention. This is evidence of improvement on one case, not proof of general
reliability. Whether both conflicting amounts were preserved in the extracted
evidence was not independently verified.

## Reliability and known limitations

- The application stores the original submission before extraction so API failure
  does not silently discard original evidence.
- Gemini requests have bounded SDK retry settings for selected transient HTTP
  statuses. The invalid-model manual test demonstrates visible permanent-error
  handling and recovery, not exhaustive automatic retry verification.
- Retry state is temporary and session-based. A restart does not delete the saved
  submission, but the current interface does not automatically recover its retry job.
- Pydantic validates structure and constraints, not factual correctness. Model
  outputs can still be incomplete or wrong, and human confirmation is required.
- Duplicate detection compares matching technician, amount, category and date
  against completed expenses. Receipt hashes are retained, but do not provide
  comprehensive duplicate detection or proof of fraud.
- Manual technician identification is not authentication. The finance view is
  intended for a trusted local training prototype, not public deployment.
- Receipt images and SQLite records are local files. There is no cloud backup,
  formal access-control policy or production data-retention mechanism.
- A production deployment would require authorization, secure storage, reliable
  durable job recovery, stronger evidence verification and broader evaluation.

Use synthetic receipts when testing. Do not commit the local database,
`uploads/`, `.env`, or real financial documents.
