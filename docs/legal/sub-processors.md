# Sub-processors

**Version:** 0.1 · **Effective:** [date]

The providers that [Company legal name] (Aliquot) uses to run the service, and what each does with laboratory data. We give laboratories at least 30 days' notice before adding or replacing one (see the [Data Processing Agreement](data-processing-agreement.md), section 5).

| Provider | Service | Data it handles | Where |
|---|---|---|---|
| **Supabase Inc.** | Database (all laboratory records), daily backups | All laboratory data, including patient and health data | European Union (Frankfurt, Germany) |
| **Render Services Inc.** | Runs the application server and background worker (reports, statements), job queue | All laboratory data while it is processed | European Union (Frankfurt, Germany) |
| **Vercel Inc.** | Delivers the web application to browsers | Pages and requests passing through; no data stored | European Union (Frankfurt) functions; global delivery network |
| **Supabase Inc.** (Storage) | File storage for report PDFs, statements, logos and pictures, in a private bucket | Report and statement files | European Union (same project as the database) |
| **Functional Software Inc. (Sentry)** | Error reports, so we can fix faults | Technical details of errors only. Error reporting is configured so that no patient or other personal data is sent | United States / European Union |
| **GitHub Inc.** | Source code and automated testing | No laboratory data (tests use invented people only) | United States |

## Planned (only when the automatic messaging feature is turned on)
| Provider | Service | Data it would handle | Where |
|---|---|---|---|
| **Meta Platforms Ireland Ltd (WhatsApp Business Platform)** | Sending WhatsApp messages from the laboratory's own number | The patient's or doctor's phone number and the message (a link, never a result) | European Union and other countries |
| **Termii Inc.** | Text messages (SMS) | The phone number and the message | Nigeria |
| **Cloudflare Inc. (R2)** | File storage, replacing Supabase Storage when the service is funded | Report and statement files | [Region to confirm: EU jurisdiction] |

Today, messages are sent by the laboratory itself from its own WhatsApp and phone, so no messaging provider receives data from Aliquot.
