# 061: Send from the lab's own WhatsApp (click to chat); no n8n

**Date:** 2026-12-15 · **Status:** Accepted

## Context
Stage 10 planned automatic messaging (Option A): each lab connects its WhatsApp number through Meta's Embedded Signup, and SMS go through Termii.
- That needs Aliquot registered with Meta as a Tech Provider. Meta's business verification asks for business registration documents.
- It also needs a Termii account and sender-name approvals.
- Uzoma asked why he needs any of that when **the lab**, not Aliquot, is the sender. He chose the zero-cost path for now.

Separately, Stage 15 planned an **n8n** morning summary emailed at 07:00. Uzoma decided it isn't needed: lab statements cover any period on demand.

## Decision
- **Option C: "Send by WhatsApp".**
  - After Front Desk makes a patient's result link, a **Send by WhatsApp** button opens the lab's **own** WhatsApp (app or WhatsApp Web) in a new tab, on a chat with the patient's number and a ready message. Front Desk presses send.
  - The message carries the link, how to open it (last 4 digits of the phone) and when it expires. **Never a result.**
  - The API builds the message (`PatientLinkOut.message`) and returns the patient's number with country code (`phone`).
- **Critical alerts:** each open alert with a requesting doctor offers **Call the doctor** (`tel:`) and **WhatsApp the doctor** (the critical value typed in, sent from the lab's WhatsApp). Escalation inside Aliquot (decision 045) is unchanged.
- Links use WhatsApp's public click-to-chat address (`https://wa.me/<number>?text=…`). No Meta API, no account, no cost.
  - A number without a country code gets no button; Aliquot stores numbers with it.
  - New tabs keep Aliquot open (decision 051).
- **No n8n, no morning summary.** n8n leaves the stack and the costs.

## Alternatives considered
- **Option A now (automatic sending).** Weeks of approvals and paperwork, a monthly cost, and it isn't needed to give patients their results. It stays the plan for later, when labs pay for automation and Aliquot is a registered business.
- **Copy the link and paste it into WhatsApp.** That already works; the button saves the typing and the wrong-chat mistakes.

## Consequences
- Patients can get results today, from the lab's number, at no cost.
- There's no delivery tracking and no automatic night-time alert to doctors; staff send and call. FLOWS is updated to say so.
- Tests: `delivery/tests/test_result_links.py` (the message has the link and instructions, never a value), `lib/messaging/whatsapp.test.ts`, `result-link/components/patient-link-action.test.tsx`, and `e2e/lab-request.spec.ts` (the button's address).
