# Secure result links: hashed tokens, URL fragments and guess limits

**Where it's used:**
- `apps/api/app/modules/delivery/service.py` (`create_patient_link`, `check_link`, `open_link`, `patient_pdf`);
- `apps/api/migrations/versions/20261207_0019_result_links.py`;
- `apps/web/src/app/r/page.tsx` and `apps/web/src/features/result-link/`.

Decision 043.

## The problem
A patient should see their result from a WhatsApp message, without an account, and nobody else should, even if the message is forwarded or a phone is lost.

## 1. A long random token, stored hashed
The link holds 32 random bytes (43 characters). Guessing one is hopeless: there are more possible tokens than atoms in a planet.

We store only its **SHA-256 hash**. If the database ever leaked, the hashes couldn't be turned back into working links. It's the same rule as for passwords, invite links and refresh tokens (CLAUDE.md).

Because we keep only the hash, the full link exists exactly once: in the answer to **Make the link**. That's also why we don't store that answer for idempotent replay; it would put the token back in the database.

## 2. The `#` trick
Our links look like `https://…/r#Xy3…`. The part after `#` is the **fragment**. Browsers never send it to any server: it isn't in the request, so it isn't in access logs, proxies or the `Referer` header, and WhatsApp's link preview can't see it. The page's JavaScript reads it (`window.location.hash`) and sends it in a POST body, which isn't logged.

With `/r/Xy3…` instead, every server on the way would write the token into its logs.

## 3. Something only the patient knows
A forwarded link alone isn't enough: the page asks for the **last 4 digits of the phone number** the patient gave the lab. Nothing about the patient is shown before that, not even their name.

The digits are compared with `hmac.compare_digest`, which takes the same time whether the first digit is wrong or the last. That leaks nothing through timing.

## 4. Limiting guesses
Four digits means 10,000 possibilities, so guesses must be limited:
- 5 wrong in a row → paused 30 minutes;
- 10 wrong in all → the link is stopped, and the lab sends a new one.

Why the second rule? With only "5 then wait 30 minutes", someone could try 5 every half hour for 48 hours: about 480 guesses, roughly a 1-in-20 chance. With a cap of 10, it's 1 in 1,000.

Every try, right or wrong, goes into the audit log. A wrong try is **committed first and then refused**. If we raised the error inside the transaction, the rollback would erase the count, and the limit would never trigger. A test checks exactly that.

## 5. One narrow door to find the lab
Before the digits we don't know which lab the link belongs to, and every table is locked to one lab by RLS. The function `result_link_lab(hash)` answers one question, "which lab?", and returns nothing else. Then everything runs inside that lab's transaction, under RLS, like any staff request. It's the same idea as the sign-in page's `public_lab_by_slug`.

## 6. A short-lived grant
After the right digits, the API returns the results plus a **grant**: a signed token (JWT) valid for 15 minutes, with its own audience `result-link`. It can download that one link's PDF and nothing else, and it can't be used as a staff sign-in. It's kept in memory, so it's gone when the tab closes.

## 7. One live link per sample
Making a new link (for example, the patient lost the message) **revokes** the old one. Only the newest link works, so an old forwarded message stops working too.

**Try it:**
- Release a sample whose patient has a phone number.
- On the request page, click **Result link → Make the link** and copy it.
- Open it in a private window.
- Try wrong digits (see the tries left), then the right ones.
