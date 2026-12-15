# Aliquot — Page Inventory

**Status:** Agreed · 18 Nov 2026 · 38 pages + 6 printed/message templates

## A. Platform console (super-admin) — 5
1. Super-admin login
2. Labs list (tenants, status, usage)
3. Create lab
4. Lab detail (subdomain, branding, status, suspend/reactivate, close/reopen)
5. Platform settings

   Added by decision 019: **Platform team** (`/console/team`), **Super-admin profile** (`/console/team/<id>`), **Accept invite** (`/console/accept-invite`).

## B. Lab app — authentication — 3
6. Login (lab-branded)

   Added by decision 055: **Lab landing page** (public, at the lab's address `/l/<lab>`; three templates; the Sign in button). Staff Home moved to `/l/<lab>/home`.

7. Forgot password
8. Set password (invite / reset)

## C. Lab app — shared — 3
9. Home dashboard (content changes by role; Front Desk: results to give out, samples to collect, requests to pay, decision 053; scientists: their sections' waiting, overdue, STAT and to verify; Manager: today so far, decision 054)
10. Notifications and critical alerts centre
11. My account

## D. Front desk — 7
12. Patients (search and list)
13. Register patient
14. Patient profile (details + request history)
15. New request (select tests/panels)
16. Request detail (sample status timeline)
17. Label print
18. Collection queue

## E. Bench — 8
19. Sample reception (scan, receive, reject)
20. Section worklist
21. Result entry — Chemical Pathology
22. Result entry — Haematology
23. Microbiology workbench (microscopy → culture → ID → sensitivity; `/samples/<id>/micro`, saved as versions, decision 057)
24. Verification queue
25. Result review and verify
26. Amend released result

## F. Manager — 8
27. Staff
28. Add / edit staff (roles, sections)
29. Test catalogue
30. Test editor (parameters, units, ranges, critical limits)
31. Organisms and antibiotics (`/catalogue/microbiology`; the lab's lists and panels, decision 056)
32. Branding and lab settings (decision 046); **Landing page editor** at `/settings/landing` (decision 055)
33. Reports: **lab statements** at `/statements` (period, sections, summary or detailed; authenticator code to make and to download; read on screen with a watermark; decision 060)
34. Audit log

## G. Public (no login) — 3
35. Patient result access (identity check) — `/r#<token>` (decision 043)
36. Patient result view and download
37. Doctor critical-alert acknowledgement

## H. Marketing — 1
38. Aliquot landing page (portfolio front door)

## Templates (designed, not pages)
- PDF result slip × 3 (Chemical Pathology, Haematology, Microbiology)
- Barcode sample label
- WhatsApp critical alert message
- WhatsApp result-ready message
