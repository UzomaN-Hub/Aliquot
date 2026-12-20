# Aliquot — User Flows

**Status:** Agreed · 18 Nov 2026

## 1. Platform: onboard a lab (Super-admin)
1. Create lab: name, subdomain, logo, address, phone.
2. Create the lab's first Manager (email). Aliquot emails an invite link (expires in 72 h).
3. Lab status: Active. Suspend → staff can't sign in, patient links show "Unavailable"; data is kept. Reactivate restores everything.
4. Close (decision 034): for a lab that has stopped using the platform. Reason + the lab's address typed to confirm. Staff can't sign in; the console keeps the lab as a read-only archive under "Closed labs"; nothing is deleted and the address is never given to another lab. Reopen undoes it.

## 2. Lab setup (Manager, first sign-in)
1. Set password from invite.
2. Branding check: logo, name and result-slip signatories preview.
3. Sections on: Chemical Pathology, Haematology, Microbiology (any combination).
4. Test catalogue: starts from Aliquot's default catalogue; Manager edits prices, ranges, critical limits, turnaround times.
5. Add staff: name, email, roles, sections → invite emails.

## 3. Patient visit (Front Desk)
1. Search patient by name, phone or hospital no. → found, or Register (duplicate warning on same name + DOB or phone).
2. New request: requesting doctor (pick or add with phone), clinical details, tests/panels, priority (Routine/STAT).
3. Payment confirmation: Front Desk ticks "Paid" (amount auto-filled from catalogue prices, method: cash, transfer, POS) before labels can print. No invoices or online payment in v1. Manager can allow "Pay later" per request for corporate or HMO patients.
4. System generates lab no. and one barcode label per container; shows which containers to collect.
5. Collect sample → mark collected (time and collector recorded).
6. Sample goes to the lab.

## 4. Bench (Lab Scientist / Chief Scientist)
1. **Reception:** scan barcode → Receive, or Reject with reason (haemolysed, clotted, insufficient, wrong container, unlabelled). Rejection notifies Front Desk to recollect; recollection is a new sample on the same request.
2. **Worklist:** section's received samples, STAT first, then due time.
3. **Result entry:**
   - Chem path and haematology: grid entry, live flags, calculated values filled automatically.
   - Microbiology: staged over days (microscopy → culture → organism ID → sensitivity). The Chief Scientist can release a **preliminary report** (e.g. Gram stain, "Culture in progress, final in 48 h") to the doctor; the patient link shows it marked "Preliminary". The final report replaces it and locks the result. Built in decisions 056–059: the work is saved as versions on the microbiology workbench; the Chief Scientist sends preliminary reports, then verifies and releases (or sends back) there; amendments need a reason. Until messaging, preliminary reports are made and viewed in the app; patient links follow the final release.
4. Critical value entered → inline warning; on save, escalation starts (flow 6).
5. Save → sample moves to the verification queue.

## 5. Verify and release (Chief Scientist)
1. Verification queue for their sections, STAT first.
2. Open sample: results, flags, previous results for the patient, entry notes.
3. Verify and release (may include own entries), or send back to bench with a comment.
4. On release: PDF generated. Front Desk makes the patient's result link and taps **Send by WhatsApp**: the lab's own WhatsApp opens with the message ready (decision 061). Automatic sending to patients and doctors comes later (Option A).
5. Amend after release: reason required, new version created, patient and doctor notified "Amended result".

## 6. Critical value escalation (automatic)
1. Critical result saved → WhatsApp to requesting doctor with an acknowledge link. SMS if WhatsApp fails.
2. Not acknowledged in 15 min → Chief Scientist(s) of that section alerted; in-app banner for them. (Until a doctor can be reached by message, alerts start here; decision 045.)
3. Still not acknowledged in another 15 min → Manager alerted.
4. Any recipient acknowledges → escalation stops; who, when and how (e.g. "Phoned Dr Adeyemi") is logged. A value corrected so it's no longer critical withdraws its alert.
5. Timings are a lab setting.

## 7. Patient gets results (public; decision 043)
1. Front Desk or the Manager makes the link for a released sample (request page → **Result link**) and sends it to the patient's own phone. From Stage 10 WhatsApp sends it automatically.
2. Patient opens the link → enters the last 4 digits of their phone number. Nothing about them shows before that.
3. Sees the results in the lab's name → downloads the PDF.
4. The link expires after **48 hours** (lab setting; Uzoma, 6 Dec 2026). The patient can ask the lab for a fresh link, which stops the old one.
5. Wrong digits 5 times in a row → link paused for 30 min. **10 wrong in all → the link stops for good**, and the lab sends a new one.

## 8. Doctor acknowledges a critical (public)
1. Opens link from WhatsApp → sees patient, test, value, flag.
2. Taps "Acknowledge" → confirmation; escalation stops.
3. No login, no other patient data visible.

## 8b. Lab statement (Manager; decision 060)
1. Lab statements → choose the period (up to a year), sections, and Summary or Detailed (every sample with its patient) → enter the authenticator code.
2. The worker makes it; the list shows "Being made…" until it's ready.
3. Read it on screen: a watermark shows the reader's name and the time. Every opening is audited.
4. Download as PDF only with the code again and a written reason, both audited. Never emailed.

## 9. Daily report: dropped (decision 061; lab statements cover any period)
07:00 each day → Manager and Chief Scientists receive yesterday's numbers: received, released, rejected (reasons), criticals and acknowledgement times, turnaround breaches.

## 10. Account flows (all staff)
Sign in · forgot password (email link, 1 h) · set password from invite · change password · sign out. Session ends after 5 minutes without activity (decision 070) (a warning at 14, "Stay signed in"), when the browser closes or every tab of the lab is closed (decision 051), and in every tab at once when one tab signs out; unsaved entries are kept through re-sign-in (decision 030). Leaving the app is a full page load, so nothing typed or fetched stays in the browser's memory.

## 11. Staff member leaves (Manager; decision 025)
1. Staff → person → **Deactivate**, with a reason (e.g. "Left the lab"). A confirm dialog says what happens next.
2. In the same step: their status becomes `deactivated`, every session on every device ends, unused recovery codes and any open invite or reset links stop working, and the audit log records who did it and why.
3. Their very next click in any open tab fails and lands on sign-in. Signing in again is refused with the usual "email and password don't match" message.
4. Nothing is deleted: results they entered or verified keep their name, and the audit log keeps their history.
5. A Manager can't deactivate themselves or the lab's last active Manager.
6. **Reactivate** (e.g. they come back): a new set-password link and a fresh 2FA setup. Old passwords, 2FA and recovery codes don't come back.
7. Changing someone's roles or sections also signs them out everywhere, so the new permissions apply at once.
