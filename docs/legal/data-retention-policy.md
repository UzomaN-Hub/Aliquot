# Data Retention and Deletion Policy

**Version:** 0.1 · **Effective:** [date]

How long laboratory data is kept in Aliquot, and how it is deleted. The laboratory, as data controller, decides retention for its records. This policy describes the defaults and how the service supports the laboratory's own policy.

## 1. Principles
- Clinical records are **never deleted or overwritten during the subscription.** Results are versioned; corrections are new versions with a reason; the audit log can only be added to. This protects patients and the laboratory's legal position.
- Data is kept no longer than needed for its purpose, the laboratory's legal duties, and the protection of patients.
- At the end of a subscription, the laboratory can take its data with it.

## 2. Retention periods
| Data | Kept | Then |
|---|---|---|
| Patients, requests, samples, results, microbiology work, reports | For the subscription and as long as the laboratory's legal and professional duties require: **[minimum X years]** from the last result | Deleted on the laboratory's instruction after that period |
| Audit log (who did what, when) | As long as the records it describes | Deleted with them |
| Lab statements | For the subscription | Deleted with the laboratory's data |
| Patient result links | Expire after the laboratory's set time (default 48 hours); the record that a link existed stays with the audit log | — |
| Staff accounts of people who left | Deactivated, never deleted while the records they signed are kept (their name stays on what they did) | Deleted with the laboratory's data |
| Sign-in sessions | Up to 7 days, ended earlier by sign-out, inactivity or closing every tab | Removed |
| Idempotency and job records | [30] days | Removed automatically |
| Backups | Rolling [7–30] days at the database provider | Overwritten on the provider's cycle |
| Error reports (no patient data) | [90] days at the error-tracking provider | Removed automatically |

## 3. When a laboratory's subscription ends
1. The laboratory's account is **closed**: staff can no longer sign in; the data is kept as an archive, not deleted.
2. For **[90] days**, the laboratory can ask for an **export** of all its data in a common machine-readable format.
3. On the laboratory's written instruction, or after the export period if the laboratory gives no instruction and no law requires us to keep the data, we **delete** it, including copies at our providers, within a further **[90] days**. Backups age out on their normal cycle.
4. We confirm deletion in writing on request.

A closed laboratory can be reopened during the archive period, with all its data as it was.

## 4. Requests from patients
Patients' requests (access, correction, deletion) go to their laboratory, which decides them. Deletion of health records is often limited by the laboratory's legal duty to keep them; the laboratory explains this to the patient. We help the laboratory carry out its decision.

## 5. How deletion is done
Data is deleted from the database and file storage so it cannot be read again by the service, and remaining copies in backups expire on the provider's cycle without being restored, except to recover the whole service after a disaster.
