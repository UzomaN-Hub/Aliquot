# Aliquot — Design Direction

**Status:** Agreed · 18 Nov 2026 · Designs made in Google Stitch from anchor screens.

## Concept
Haematoxylin & Eosin (H&E), the classic pathology stain. Calm and editorial: the content carries the design, not decoration.

## Colour (decision 014: three colours, muted, never glossy)
| Mode | Background | Main colour (buttons, top bar, highlights) | Text | Attention |
| --- | --- | --- | --- | --- |
| **Light** | Bone `#F6F3EC` (off-white) | **Prussian blue** `#1B3A5C` (Perls' iron stain) | near-black `#1F1E1C` | Eosin |
| **Dark** | **Graphite** `#1E1E1C` | Prussian softened `#A9BCD0` | off-white `#F2EFE8` | Eosin |

- **Eosin** `#E0566F` (text-safe `#B23B56` light, `#EB8A9A` dark): attention only. Critical results, STAT, one accent per page, under 5% of any screen.
- **Tints, not new colours:** secondary and muted text are warm greys mixed from the text colour. The selected row is a Prussian tint (`#E3E8EE` / `#2C3138`). Hairlines are warm (`#E4DFD3` / `#3A3936`). Raised panels (sign-in form, menus) are `#FBF9F4` / `#262523`.
- **The page background is always Bone, in both modes (decision 018).** Dark mode darkens the furniture, not the room: only the top bar and containers marked `data-surface` (nav bars, panels, cards, menus, dialogs) turn graphite. `data-tone="dark"` makes a block graphite in either mode (landing dark sections, footer). `data-tone="bar"` is Prussian in light mode and graphite in dark (landing nav and section bar, decision 021); over a full-width dark block (`data-nav-tone="dark"`) both bars turn graphite. The main colour only fills small elements and bars, never a whole page.
- **Dialogs blur the page behind them**, so the decision in front is the only thing in focus.
- **Theme:** Auto (default) is dark from 19:00 and light from 08:00 by the device clock. **Light** and **Dark** override it and are remembered on the device. The control is on sign-in pages and in the app menu. The operating system's dark mode does not decide it.

**Contrast (decision 008, re-checked in 014):** all text meets WCAG AA 4.5:1 on its background, including selected and hover rows. The smallest text colour is **muted**. **Faint is never used for text**, only for field edges and underlines, where it meets the 3:1 rule for non-text marks. Plain Eosin is for fills and borders; Eosin *text* uses the text-safe value. Exact values live only in `apps/web/src/styles/tokens.css`.

## Typography
| Font | Use |
| --- | --- |
| Instrument Serif | Landing headlines, sign-in style page headlines, lab name/wordmark, PDF headings only |
| Atkinson Hyperlegible Next | All interface text |
| Atkinson Hyperlegible Mono | Result values, lab numbers, units, timers (tabular figures) |

Why Atkinson: designed so similar characters (0/O, 1/l/I, 5/S) can't be confused. Misreading a result is a patient-safety issue.
Sizes: app body 14px, public pages 16px, landing headline 44–56px. Weights 400–600.
Headline setting (landing and lab wordmark): large Instrument Serif with tight letter-spacing (about -0.03em) and short line-height (about 1.0); body text keeps normal spacing. Landing headlines may end with a full stop in Eosin, Aliquot's signature mark. Used only on headlines, never in the app.

## Rules
1. **One primary action per screen.** Only filled main-colour (Prussian) button. Everything else is a text link or appears on demand (e.g. row actions on selection).
2. **Two button styles:**
   - Marketing: full pill, Prussian fill, Bone text (landing only; revisited at the landing stage). The landing's big action pill is Prussian, then graphite on hover, in light mode; graphite, then Prussian, in dark mode; white inside the nav, turning to whichever colour contrasts with the bar (decision 021).
   - Sign-in style pages: the big pill (`size="xl"`, 60px, full width, arrow tile), Prussian, ink on hover (decision 020).
   - In-app: 2px radius, Prussian fill.
   - Secondary actions: underlined text link, never a second boxed button.
3. **Shape follows importance, near-square (decision 009):** controls (buttons, fields, result cells) 2px · modals, menus and working panels 4px · landing hero panels and the sign-in card 28px (decision 020) · table rows square with hairline dividers, never card-per-row. The selected nav item has no filled block: ink colour, semibold and a 2px Haematoxylin bar on its left edge.
   - **Avoid the generic look.** For every component, name the usual AI/shadcn default (10px soft rectangles, lavender pill highlights, shimmer skeletons, spinner buttons) and don't use it.
4. **No badges, pills or eyebrow tags as decoration.** (Landing exception, decision 018: section header rows (number + label + tagline) and the "Coming soon" tag are functional navigation and status. Sign-in exception, decision 020: the card's page tag ("Sign in") and the "Secure sign-in" status say where you are.) Status (CH, CL, H, L, STAT) is shown as coloured text, not chips, unless a badge is functionally necessary.
5. **Hierarchy through type, not boxes.** Small muted label above a large figure replaces cards and borders.
6. **No gradients, shadows (except menus/dialogs), stock illustrations, emoji, or decorative icons.**
7. **Navigation is role-based, in a top bar, never a sidebar (decision 014).** The Prussian top bar holds the lab's name on the left, the 3–6 places this role uses most, and on the right the person's name with a menu (nine-dot button). The menu lists everything else they can do, the theme control and Sign out. Work is laid out across the page by importance, not stacked in a side column.
7a. **Sign-in pages (decision 020):** one wide card (up to 720px, at least 560px tall on desktop) centred over a slowly drifting, heavily blurred blood film (drawn, not a photo), with a Bone or graphite veil for contrast. The card is shaped like a request form: a strip naming who it's for and a small tag naming the page, a dashed perforation, a large Instrument Serif headline (last part Prussian, Eosin full stop), line fields, the big pill, a perforated rule with "Forgot your password?", and a foot with help on the left and Privacy policy · Terms on the right. Pages not built yet open "Coming soon". The lab's name (or the Aliquot wordmark) stands large at the top left; a "Secure sign-in" status and the theme control are at the top right. Never a split screen or a card floating on a gradient.
7b. **Fields have two looks (decision 020).** *Line*: numbered mono label, one 2px underline, a Prussian line that draws across on focus. Used on sign-in, set-password and short forms with room to breathe. *Box*: the near-square box, for bench screens, result entry, search, multi-line text and dense forms. Most public fields are lines; not all fields are.
7c. **The Aliquot wordmark:** the mark (a drop of Eosin falling into a tube) beside the name from `PLATFORM_NAME`, large wherever the platform introduces itself: landing nav and footer (40–56px), console sign-in, console top bar.
8. **Tempo:** generous space on landing and public pages; efficient density on bench screens (36–40px rows).
9. **Flags never rely on colour alone:** H, L, CH, CL always appear as text.
10. **Grid:** 4px base. Vary container sizes deliberately by importance; never uniform blocks.
11. **Platform credit:** "Powered by Aliquot" appears once, small and muted, in sentence case, on lab-facing login and public pages. No other system labels, reference codes or version stamps.

## Feedback & states
Feedback appears where the action happened. The surface escalates only as severity rises.

### Which surface to use
| Surface | Use for | Behaviour |
| --- | --- | --- |
| Inline (field) | Validation errors | Shown on blur or submit, never while typing. Message under the field says what to do. Field border turns Eosin |
| Inline (form) | Submit with several errors | One-line summary at the top; focus moves to the first invalid field |
| Inline (row) | Background jobs (PDF, WhatsApp, SMS) | Status text in the row: "Sending…" → "Sent 10:42" or "Failed · Retry" |
| Toast | Confirming a finished, low-risk action ("Sample received", "Result saved") | Bottom-left, 4 s, one at a time, Undo link when reversible. Never for errors that need action or for critical results |
| Banner | Ongoing conditions: offline, session about to expire, section TAT breach, lab suspended, unacknowledged critical alerts | Top of the page or section, stays until the condition clears |
| Modal | Irreversible or high-stakes decisions: release, amend after release, reject sample, deactivate staff, suspend lab | Names the consequence, asks for a reason where the audit needs one. Primary button uses the action's verb ("Release result"), never "OK" |

### Severity without new colours
| Level | Treatment |
| --- | --- |
| Critical / error | Eosin text and hairline, "!" glyph, plain words ("Critical", "Couldn't save") |
| Warning | Haematoxylin text on `#E9E5F2` tint, "!" glyph, the word "Warning" |
| Success | Haematoxylin text with a check glyph. No green |
| Info | Muted Haematoxylin text, no glyph |

Result flags: CH/CL in Eosin; H/L in Haematoxylin semibold with ↑/↓. Every flag also shows its letters.

### Critical values
- On entry: the value turns Eosin and an inline line appears: "Critical. The doctor will be alerted when this result is saved." No modal, so the scientist keeps their rhythm.
- For Chief Scientists and Managers: a persistent banner with the count of unacknowledged criticals until each one is acknowledged. Not dismissible.

### Loading
- Page and table loads use skeletons shaped like the final layout. No full-page spinners.
- Show loading only after 300 ms, and hold it at least 500 ms once shown, so nothing flickers.
- Buttons keep their width, show "Saving…", and block double submits.
- Optimistic updates only for low-risk actions (mark collected). Never for verify, release or amend.

### Empty states
- First use: one sentence on what goes here, plus the single action that fills it ("No staff yet. Add staff").
- Filtered empty: say what was searched and how to clear it ("No samples match 'Eze'. Clear search").
- Nothing to do: calm confirmation ("Worklist clear").
- No illustrations.

### Errors and edge cases
- 404, 403 ("You don't have access to Haematology. Ask your manager."), 500 with a reference ID for support.
- Session expired: sign-in modal over the page, keeping unsaved entries.
- Offline: banner "You're offline. Changes can't be saved until you reconnect." Form data is kept.
- Unsaved changes: warn before leaving result entry or editors.
- Concurrent edit: "Ada saved this sample 2 min ago. Review her changes."

### Disabled controls
Avoid them. Keep controls enabled and explain on use ("Select at least one test"). Disable only when an action can never apply, and say why.

### Focus and motion
- Visible focus: 2px Haematoxylin ring with a 2px offset. Result entry works fully by keyboard.
- Motion: state changes 150–200 ms ease-out. Landing page animation is defined in ANIMATION.md.
- **Quiet motion everywhere else (decision 020):** pages settle in (under 0.5 s), forms, rows and details arrive in reading order, dialogs and menus pop in, the current top-bar rule draws in, line fields draw their focus line, the Aliquot mark's drop falls once. CSS only, transform and opacity only, under 0.7 s, nothing waits on a script. Never animate a result value, a flag, or anything being read to make a decision. Ambient motion only on sign-in pages: the backdrop's slow drift (decision 014) and the status dot.
- Reduced motion: every animation is off (`none`); everything is simply there.

### Copy
Sentence case. Say what happened, then what to do. No "Oops", "successfully", "please" or exclamation marks.

## Implementation guardrails (so code can't drift)
- **Tokens only.** Tailwind config contains only Bone/graphite, Prussian blue, Eosin and their tints. Default Tailwind colours are removed, so no other colour can be used.
- **Fonts locked.** `font-serif` = Instrument Serif, `font-sans` = Atkinson Hyperlegible Next, `font-mono` = Atkinson Hyperlegible Mono. No other font families.
- **Components first, just in time (decision 010).** Pages compose shared components (Button, Field, Table, Banner, Toast, Modal, Skeleton, EmptyState, Flag); no one-off styling in pages. Each component is built when the first page needs it.
- **/styleguide route** renders every component and state on one page: a living catalogue and the visual-regression baseline, not an approval gate.
- **Screenshot review.** Each finished page is screenshotted (Playwright) and checked against this file before it's marked done.
- **Lint:** ESLint bans raw hex values and arbitrary Tailwind colour classes in app code.

**Fields side by side (2 Dec 2026):** put them in a `FieldRow` (`components/ui/field.tsx`). Each Field has three parts (label and hint · control · error), and the row lines those parts up across columns with CSS subgrid, so a hint or an error on one field never pushes its neighbour's box out of line. One FieldRow per visual row; on phones fields stack. A composite control (age + unit) is ONE Field.
