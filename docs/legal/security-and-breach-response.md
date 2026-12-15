# Security and Breach Response Policy

**Version:** 0.1 · **Effective:** [date]

How [Company legal name] (Aliquot) protects laboratory data, and what happens if a personal data breach occurs.

## 1. How data is protected
### Separation between laboratories
Every laboratory's records carry its identity, and the database itself refuses to show one laboratory's records to another (row-level security, enabled and forced on every laboratory table). This is checked by automated tests on every change to the system.

### Access
- Every person has their own account, with a role that limits what they can see and do (Front Desk, Lab Scientist, Chief Scientist, Manager).
- Managers and Chief Scientists must use two-step sign-in with an authenticator app. Repeated wrong passwords or codes lock sign-in for a time.
- Sessions end after 15 minutes without activity, when every tab of the laboratory is closed, and when the browser closes. Signing out in one tab signs out every tab.
- **Platform staff cannot see clinical data.** The platform console is separated from laboratory data by design and by database permissions.

### Data in transit and at rest
- All connections are encrypted (HTTPS/TLS).
- Data is encrypted at rest by our database and storage providers.
- Passwords, sign-in tokens, invite and reset links, and patient result links are stored only as one-way hashes. Authenticator secrets are encrypted.
- Report and statement files are fingerprinted (SHA-256) and checked every time they are opened.

### Integrity and accountability
- Results are never overwritten. Corrections are new versions with a reason.
- Every change is recorded in an audit log that the system can only add to, written together with the change itself.
- Patient data leaves the system only with a recorded reason: downloads of lab statements require the Manager's authenticator code and a written reason.

### Keeping patient data out of places it doesn't belong
Patient data never appears in web addresses, server logs or error reports. Patient result links carry their key after the `#` of the address, which browsers never send to any server.

### Development and operations
- Every change is reviewed and tested automatically before release, including tests that try to read across laboratories.
- Test data uses invented people only. No real patient data is used outside the live service.
- Daily backups, held by the database provider.
- Servers run in the European Union (Frankfurt, Germany) with providers listed in the [Sub-processor list](sub-processors.md).

## 2. Breach response
A **personal data breach** is any security incident that leads to personal data being lost, destroyed, changed, disclosed or accessed without authorisation, by accident or on purpose.

### Steps
1. **Detect and report.** Anyone at Aliquot or a laboratory who suspects a breach reports it at once to [security contact email / phone]. Laboratories report suspected misuse of their accounts to their Manager and to us.
2. **Contain** within hours: lock affected accounts, end sessions, revoke links and tokens, block the cause.
3. **Assess:** what data, how many people, how sensitive, the likely harm.
4. **Notify the laboratory** (the controller) **without undue delay and within 24 hours** of becoming aware, with what we know, and update it as we learn more.
5. **Help the laboratory notify:**
   - the **Nigeria Data Protection Commission within 72 hours** of becoming aware, where the breach is likely to put people's rights at risk;
   - the **people affected**, without undue delay, where the risk to them is high, in plain words with what they can do.
6. **Fix and learn:** correct the cause, record what happened, what was done and when, and change our measures so it doesn't happen again.

### Record
Every breach is recorded (facts, effects, actions), whether or not it had to be notified, and the record is kept for at least [5] years.

## 3. Review
This policy is reviewed at least once a year and after any significant incident or change to the system.
