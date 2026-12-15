# Data Processing Agreement

**Version:** 0.1 · **Effective:** [date]

This Data Processing Agreement ("**DPA**") forms part of the [Terms of Service](terms-of-service.md) between **[Company legal name]** ("**Processor**", "**we**") and the subscribing laboratory ("**Controller**", "**the Lab**"). It applies to the personal data we process for the Lab, and meets the requirements of the **Nigeria Data Protection Act 2023** ("**NDPA**") and the regulations and guidance of the **Nigeria Data Protection Commission** ("**NDPC**").

## 1. Roles
1.1 The Lab is the **data controller**: it decides why and how its patients' and staff's personal data is processed.

1.2 We are the **data processor**: we process that data only to provide the service, on the Lab's documented instructions. The Terms, this DPA and the Lab's use of the service's features are those instructions.

1.3 For our own account and billing data about the Lab and its users (names, work email addresses, sign-in records), we act as controller under our [Privacy Policy](privacy-policy.md).

## 2. The processing
| | |
|---|---|
| **Subject matter** | Operating a laboratory information system for the Lab |
| **Duration** | For the subscription, then as set out in section 10 |
| **Nature and purpose** | Recording patients, requests, samples and results; producing reports and statements; giving patients access to their results; alerts; audit trails; backups; support |
| **Data subjects** | The Lab's patients; requesting doctors; the Lab's staff |
| **Personal data** | Patients: name, sex, date of birth, phone number, email and address (if recorded), hospital number, clinical details given with a request. Doctors: name, phone number, facility. Staff: name, work email, role, sign-in and activity records |
| **Sensitive personal data** | Health data: test requests, results, reports, critical values, microbiology findings |

## 3. Our obligations
We will:
1. process the personal data only on the Lab's documented instructions, including on transfers, unless the law requires otherwise. In that case we tell the Lab first, unless the law forbids it;
2. tell the Lab at once if we believe an instruction breaks the NDPA;
3. make sure everyone authorised to process the data is bound by confidentiality;
4. take the technical and organisational measures in section 6;
5. help the Lab, as far as the service allows, to answer data subjects' requests (access, correction, deletion, objection, portability);
6. help the Lab meet its duties on security, breach notification, and data protection impact assessments;
7. make available the information needed to show compliance with this DPA, and allow audits as in section 9;
8. never sell the Lab's personal data, or use it for our own purposes such as advertising or training products for others.

## 4. Platform staff and clinical data
Our platform staff cannot access clinical data. The system separates the platform's console from lab data by design and by database permissions. Support that needs a look at clinical data happens only with a Lab staff member sharing their screen, at the Lab's request.

## 5. Sub-processors
5.1 The Lab authorises the sub-processors listed in the [Sub-processor list](sub-processors.md).

5.2 We give the Lab at least 30 days' notice of any new or replacement sub-processor. The Lab may object on reasonable data protection grounds within that time. If we cannot resolve the objection, the Lab may end the affected service and receive a refund of prepaid fees for the remaining period.

5.3 We bind each sub-processor by a written contract with protections no weaker than this DPA, and remain responsible to the Lab for their performance.

## 6. Security measures
We maintain at least the measures described in the [Security and breach response policy](security-and-breach-response.md), including:
- **isolation between labs** enforced by the database itself (row-level security on every lab table), so one lab can never read another's data;
- encryption in transit (TLS) and at rest;
- two-step sign-in for Managers and Chief Scientists;
- sessions that end after 15 minutes of inactivity and when the lab is closed in every tab;
- tokens, passwords and patient links stored only as one-way hashes;
- an append-only audit log of every change, written with the change itself;
- results that are never overwritten: corrections are new versions with a reason;
- daily backups;
- no patient data in logs, error reports or web addresses.

## 7. Personal data breaches
7.1 We notify the Lab **without undue delay, and in any case within 24 hours**, after becoming aware of a personal data breach affecting the Lab's data.

7.2 The notice describes, as far as known: what happened, the categories and approximate number of people and records concerned, the likely consequences, the measures taken or proposed, and a contact person. Information we don't yet have follows in stages.

7.3 This lets the Lab, as controller, notify the NDPC **within 72 hours** where the NDPA requires, and inform affected data subjects where the breach is likely to result in high risk to them. We will help with both.

## 8. Transfers outside Nigeria
8.1 The service's servers are located in the European Union (Frankfurt, Germany), and some sub-processors operate from other countries (see the [Sub-processor list](sub-processors.md)).

8.2 We transfer personal data outside Nigeria only in line with Part VIII of the NDPA: to countries or under arrangements that give an adequate level of protection, such as binding contractual safeguards with our sub-processors, and as the NDPC may further specify. On request, we give the Lab copies of the relevant safeguards.

## 9. Audits
9.1 Once a year, or after a personal data breach, the Lab may ask us for information to show compliance with this DPA. We answer within 30 days.

9.2 If that information is not enough, the Lab (or an independent auditor bound by confidentiality) may audit our compliance with reasonable notice of at least 30 days, during business hours, at the Lab's cost, without access to other labs' data or our confidential security details beyond what is needed.

## 10. End of processing
10.1 When the agreement ends, the Lab may export its data for [90] days, as in the Terms.

10.2 After that, we delete the Lab's personal data, including copies held by sub-processors, within a further [90] days, except where the law requires us to keep it. Backups age out on their normal cycle. We confirm deletion in writing on request.

10.3 Where the law requires us to keep data, we keep it protected and use it only for that requirement.

## 11. Liability and precedence
11.1 The limits of liability in the Terms apply to this DPA, except where the NDPA does not allow them to.

11.2 If this DPA and the Terms conflict on data protection, this DPA prevails.

## Signatures
| For the Processor | For the Controller (the Lab) |
|---|---|
| Name: | Name: |
| Title: | Title: |
| Date: | Date: |
