# Evidence acquisition

The gateway has fixed adapters for PubMed/NCBI, Crossref and optional OpenAlex. User-controlled hosts are not accepted. The existing outbound HTTP guard enforces HTTPS, host/DNS/private-IP policy, redirect revalidation, timeout and response-size limits.

PubMed and Crossref need `PRESCRIPTA_EVIDENCE_CONTACT_EMAIL`; without it they report `configuration_required` and no request leaves. PubMed sends `tool` and that email, plus `NCBI_API_KEY` when set, batches IDs, reads JSON search/summary data and performs a bounded structured XML fetch. DTDs and entities are rejected. Crossref sends polite `mailto` and User-Agent identification and retries 429/5xx once with bounded backoff. OpenAlex requires `OPENALEX_API_KEY`; without it, that provider degrades without breaking the workspace. See the [settings](../ai/provider-configuration.md). Credentials are never persisted in plans, identifiers or audit details.

Search plans are versioned and content-hashed. Acquisition runs retain provider status and provenance. Dedupe prefers DOI, PMID/PMCID and OpenAlex ID; title/year ambiguity remains `needs_review` rather than being irreversibly merged.

Retrieved records are metadata-only unless rights are independently verified. Metadata access does not imply permission to retain or redistribute full text. No paywall bypass, publisher scraping or general crawler exists.
