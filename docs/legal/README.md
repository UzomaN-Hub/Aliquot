# Legal documents

Adopted as drafted (decision 066). They appear on the website and in the app. A legal review comes before any real launch; the questions it should answer are below.

| Document | For | Shown where |
|---|---|---|
| [Terms of Service](terms-of-service.md) | Laboratories | Sign-up, website footer |
| [Data Processing Agreement](data-processing-agreement.md) | Laboratories (signed with the Terms) | Sign-up, website |
| [Privacy Policy](privacy-policy.md) | Everyone | Website and app footer |
| [Patient privacy notice (template)](patient-privacy-notice-template.md) | Laboratories give it to patients | The laboratory's front desk and website |
| [Result-link notice](result-link-notice.md) | Patients | The result page |
| [Acceptable Use Policy](acceptable-use-policy.md) | Laboratory staff | Website, first sign-in |
| [Cookie notice](cookie-notice.md) | Everyone | Website footer |
| [Sub-processor list](sub-processors.md) | Laboratories | Website |
| [Data Retention and Deletion Policy](data-retention-policy.md) | Laboratories, the regulator | Website |
| [Security and Breach Response Policy](security-and-breach-response.md) | Laboratories, the regulator | Website |

## Questions for a legal review (before a real launch)
1. Must Aliquot register with the **Nigeria Data Protection Commission** as a data processor (or a "data controller/processor of major importance"), and is a Data Protection Officer or a compliance audit filing required?
2. Should Aliquot be a **registered company (CAC)** before signing laboratories? (Meta's business verification for automatic WhatsApp messaging also needs registration documents.)
3. **Retention:** what minimum period must Nigerian medical laboratories keep test records (the `[minimum X years]` in the retention policy)?
4. **Transfers abroad:** are the contractual safeguards with EU-hosted providers enough under Part VIII of the NDPA, or is anything more needed (for example a transfer impact assessment)?
5. **Health data:** is the medical-care basis enough for processing health data, or must laboratories collect patients' explicit consent?
6. The **limitation of liability** (12 months' fees) and the **service credits**: suitable for Nigerian law and for laboratories?
7. Anything a laboratory regulator (MLSCN) requires of a laboratory information system or its records?

Everything in `[square brackets]` is a value to decide or fill in.

## Built for these documents
- **Error tracking (Sentry)** sends no personal data: request bodies, cookies, headers, users, local variables and breadcrumbs are dropped, and emails and phone numbers are masked in error messages (decision 063). It runs once a Sentry project's DSN is set.
- **Automatic clean-up** of idempotency keys and finished jobs older than 30 days, daily at 03:00 UTC (decision 063).
