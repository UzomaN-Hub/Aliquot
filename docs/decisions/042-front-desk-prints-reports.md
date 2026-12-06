# 042: Front Desk prints released reports

**Date:** 2026-12-07 · **Status:** Accepted

## Context
ROLES.md gave Front Desk "status only" for results, so decision 041 kept them away from the PDF. Uzoma (medical lab scientist): many patients come back to the lab to collect their result on paper, and Front Desk hands it over. Making a scientist leave the bench to print it is how labs actually lose time.

## Decision
- Front Desk may **open and print released reports** for any section, from the request page: the container's status says "Released", with a **Print report** link beside it. It opens the newest version (an amended one if amended) in the in-app viewer, which has a **Print** button.
- Front Desk still never sees results **before** release: no result entry or review screens, and the report list and PDF answer 403 for an unreleased sample.
- Every opening is audited (`report.opened`, decision 041), so who printed what, and when, is on record.

## Alternatives considered
- **Keep "status only":** safer on paper, but it pushes the job to scientists, or to sharing scientists' sign-ins, which is far worse.
- **Front Desk sees the results screen:** more than printing needs. The PDF is the document the patient takes home.

## Consequences
- ROLES.md gains the row "Open and print released reports".
- Patients who don't come in get their result through the expiring link (Stage 9, next slice) and WhatsApp (Stage 10).
