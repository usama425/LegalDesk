<div align="center">

<img src="legal_desk/public/images/legaldesk-logo.svg" width="72" alt="LegalDesk logo">

# LegalDesk

**Law firm case and matter management for Frappe**

Conflict Checks · Matters with Ethical Walls · Hearing Diary with Court-Day Deadlines · Timekeeping · Invoices from Time (LEDES 1998B) · Client Trust Money · Document Vault · Client Portal

![Frappe](https://img.shields.io/badge/Frappe-v14%20%7C%20v15%20%7C%20v16-0089FF?logo=frappe&logoColor=white)
![ERPNext](https://img.shields.io/badge/ERPNext-optional-2F9E44)
![Socket.io](https://img.shields.io/badge/Realtime-Socket.io-010101?logo=socketdotio&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)

</div>

---

LegalDesk runs the practice side of a law firm, from the first phone call to the final invoice:
- **Intake starts with a conflict check.** The names involved in a new instruction are searched against every client, every client's other names and related companies or people, and every party on every matter, with fuzzy name matching. A managing partner clears the check, waives it with the client's signed consent, or declines the work. A matter can't be opened until its check is cleared.
- **Lawyers run matters** with a team, the parties on each side, the court and case number, the stage, and a billing arrangement: hourly, fixed fee, capped fee, contingency or pro bono, with a budget and rates per timekeeper. Matters are **need-to-know**: people see only the matters they work on. Confidential matters are hidden from the other partners too, and **ethical walls** screen named people from a matter completely.
- **The Diary** lists every hearing and deadline. Recording a hearing's outcome schedules the next hearing, posts an update the client can see and starts the deadlines that follow from it. **Deadline rules** count calendar days or court days around each court's weekends and holidays. Reminders and a morning digest go out by email.
- **Timekeeping** works from a weekly timesheet grid or a running timer. Time is rounded to the billing increment and priced from the matter's rates.
- **Billing** starts with a pre-bill review of each matter's unbilled work. Invoices handle fee caps, fixed fees, discounts and tax. Payments, write-offs and overdue reminders follow, and a **LEDES 1998B** file with UTBMS codes can be exported for corporate clients.
- **Client trust money** (retainers) is deposited, applied to invoices and refunded, and can never go below zero.
- **The document vault** keeps versions, a SHA-256 fingerprint for each file, check-out and check-in, a privileged flag, templates that generate letters as PDFs, and a one-click ZIP of a whole matter.
- **Clients** use the `/my-cases` portal to see where each matter stands, upcoming hearings, updates, shared documents, invoices and money held in trust. They can also send documents and messages to their legal team.

It runs on **plain Frappe**. When **ERPNext** is installed as well, payments and trust movements can be posted as draft **Journal Entries**, with client money kept on its own trust bank and liability accounts.

## Table of contents

- [Features](#features)
- [How a matter flows](#how-a-matter-flows)
- [Modules and DocTypes](#modules-and-doctypes)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Conflict checking](#conflict-checking)
- [Deadlines and court days](#deadlines-and-court-days)
- [Time and billing maths](#time-and-billing-maths)
- [Client trust money](#client-trust-money)
- [Client portal](#client-portal)
- [Roles and permissions](#roles-and-permissions)
- [Reports, screens and dashboard](#reports-screens-and-dashboard)
- [Automation](#automation)
- [ERPNext integration (optional)](#erpnext-integration-optional)
- [API](#api)
- [Running tests](#running-tests)
- [Project structure](#project-structure)
- [Technical highlights](#technical-highlights)
- [Roadmap](#roadmap)
- [Screenshots](#screenshots)
- [License](#license)

## Features

### Intake and conflict checks
- **Conflict Check**: the prospective client plus every name involved (other side, related people, opposing counsel), each with its role in the new matter.
- **Run Check** searches:
  - clients and their other names (trading names, former names)
  - companies and people related to clients (parent companies, directors, spouses and so on)
  - every party on every matter, with that party's role, whether it is adverse, and whether the matter is still live
- **Results are classified** as Direct Conflict, Former Client, Related Party, Possible Match or Existing Client, most serious first, with the similarity score and where each match was found. Matches on matters the person searching may not see are masked.
- **Decisions**:
  - **Cleared**: needs written reasons when anything matched
  - **Waived**: needs the client's signed consent attached, plus reasons
  - **Declined**
  - A managing partner decides. A setting lets lawyers decide too, but never on their own requests.
- **Create Matter** from a cleared check brings the client across (creating it when new), and the other side as parties.
- The names on a decided check are locked, so the record stays true to what was searched. The **Conflict Check Register** report and print format document every decision.

### Matters
- **Intake → Open → On Hold → Closed**, changed only with the buttons:
  - opening needs a cleared or waived conflict check (a setting)
  - closing refuses while client money is held in trust or work is unbilled, and offers to cancel open deadlines and hearings
  - only a managing partner reopens a closed matter
- **People**: the responsible and originating lawyers, a team with roles (the responsible lawyer is added as Lead), and parties with their roles (plaintiff, defendant, opposing counsel, witness, expert and so on), adverse or not.
- **Billing arrangement**:
  - hourly, fixed fee, capped fee, contingency (%) or pro bono
  - the matter's own rate, rates per timekeeper and a discount
  - a fee budget (and an hours budget), with an alert to the responsible lawyer when 80% of the fee budget is used (a setting)
- **Confidential** matters and **ethical walls** (screened users, with a reason; nobody can be screened from a matter they work on).
- **Overview on the form**: hours, unbilled, billed, owed, money in trust, budget used, hours by person (chart) and what is coming up. The form also has buttons for every action: hearing, deadline, client update, expense, document from template, record time, start timer, invoice, trust deposit, and download all documents.
- **Totals kept on each matter and client**: hours, unbilled, billed, collected, outstanding, trust balance, next hearing and next deadline. Clients move between Prospect, Active and Former Client on their own.

### Diary: hearings and deadlines
- **Hearings** take the court, case number and judge from the matter, warn about a clash with the lawyer's other hearings, and are colour-coded by type.
- **Record Outcome**: Adjourned (with the next date), Order Reserved, Order Made, Judgment Delivered, Settled, Dismissed, Withdrawn. It:
  - creates the next hearing, linked to the previous one
  - replaces an adjourned hearing's preparation deadlines with the next hearing's own
  - starts the judgment and court order deadline rules
  - moves the matter's stage to Judgment
  - posts a Matter Update, shared with the client or kept internal, and optionally emails it
- **Deadlines**: manual or created by rules, with a priority, the person responsible, and Mark Done or Reopen. Missed deadlines are flagged every morning and the managing partners are told.
- **Diary page**: hearings and deadlines day by day for a week, two weeks or a month, filtered by lawyer and court, with missed deadlines on top. You can record outcomes and tick off deadlines there, and the page updates live.
- **Calendar views** for hearings and deadlines, with drag and drop to reschedule. The rule deadlines move with the hearing.

### Time and billing
- **Time entries**: own time only, unless you are in accounts or a managing partner. They need an open matter, refuse future dates, can lock old entries after N days, and have a daily hour limit. Each entry gets an activity with UTBMS codes and a narrative written for the client.
- **Timesheet page**: the week as a matter × day grid. Click a cell to add, see or delete time, and see billable hours against the weekly share of the annual target.
- **Running timer**: start it from any matter. It stays at the bottom of every desk page, and stopping it opens the time dialog with the hours filled in.
- **Expenses**: quantity × unit cost plus a markup, from expense types with UTBMS expense codes.
- **Billing page (pre-bill)**: matters with unbilled work, by value, with the age of the oldest work and the money held in trust. Review a matter line by line, leave lines out, write off what should not be charged, and create the draft invoice.
- **Invoices**:
  - built from a matter's unbilled time and expenses up to a date
  - fixed fees are billed once, and capped fees get an automatic adjustment line that holds the matter to its cap
  - discounts (from the matter or the client) and tax (optionally on expenses)
  - a **Pre-Bill** print format for partner review
- **After submitting**: the work is marked Billed, and cancelling the invoice puts it back. Record payments (never more than is owed), pay from trust, write off the balance, email the invoice with its PDF to the client, or download the **LEDES 1998B** file.
- **Overdue invoices** change status every morning, and the client gets reminders 7 and 30 days after the due date (a setting).

### Client trust money
- **Deposits** (retainers, money on account), **transfers to invoices**, **refunds to the client** and **payments to third parties** (court fees, experts) are submitted Legal Trust Entries.
- Each matter's balance can never go below zero:
  - the matter row is locked while an entry is submitted
  - a transfer to an invoice can't exceed what the invoice owes
  - a deposit can't be cancelled once its money has been used
- Each entry stores the balance after it. The **Trust Ledger** report has running balances per matter, and the **Trust Statement** print format goes to the client.

### Document vault
- **Legal Documents** live on a matter with a category, a date and a confidentiality level: Normal, Confidential, or **Privileged** (never shared with the client).
- **Versions**:
  - **Upload New Version** keeps every earlier file with its fingerprint, size, author and a note
  - **Check Out** locks the document for editing, and only that person (or a managing partner) can check it in
- Every file gets a **SHA-256 fingerprint**, which shows it has not changed since it was stored.
- **Templates**: Jinja templates (engagement letter, letter before action, hearing notice) generate a dated PDF on the matter, with a preview against any matter.
- **Download All Documents**: one ZIP with the current version of every document on the matter, filed by category, plus a `manifest.csv` (title, category, version, confidentiality, fingerprint, path).

### Client portal
- `/my-cases`: the matters shared with the client, with status, stage, where things stand, the next hearing, the lawyer and the money in trust, plus invoices to pay with PDF downloads.
- `/my-case?matter=…`: upcoming and past hearings (with the outcomes the lawyer shared), updates, shared documents, invoices, trust balance, the lawyer's contact details, a message form and document upload.

## How a matter flows

```
Conflict Check ──run──► Possible Conflict / No Conflict Found ──decide──► Cleared · Waived (signed consent) · Declined
                                                                             │
                                                         Create Matter ◄─────┘
                                                               │
                                                               ▼
                                                     Intake ──open──► Open ◄──► On Hold
                                                               │
            ┌──────────────────────────────────────────────────┼────────────────────────────────────────────┐
            ▼                                                  ▼                                            ▼
   time + expenses (Unbilled)                     hearings ──outcome──► next hearing,              deadlines from rules
            │                                     client update, deadlines                         (court days, holidays)
            ▼                                                                                               │
   Billing page (pre-bill) ──► Legal Invoice ──submit──► work Billed                                 reminders, digest
                                     │
                     payments · transfer from trust · write-off ──► Paid
                                                               │
                                                               ▼
                         Close (trust money returned or used, work billed or written off) ──► Closed ──► Former Client
```

## Modules and DocTypes

| Module | DocTypes |
|---|---|
| **Legal Setup** | LegalDesk Settings, Legal Court, Legal Practice Area, Legal Activity, Legal Expense Type, Legal Timekeeper, Legal Payment Mode, Legal Deadline Rule (+ Legal Court Holiday, Legal Timekeeper Practice Area) |
| **Legal Clients** | Legal Client, Legal Party, Legal Conflict Check (+ Legal Client User, Legal Client Related Party, Legal Conflict Search Term, Legal Conflict Hit) |
| **Legal Matters** | Legal Matter, Legal Hearing, Legal Deadline, Legal Matter Update (+ Legal Matter Party, Legal Matter Team, Legal Matter Rate, Legal Matter Wall) |
| **Legal Billing** | Legal Time Entry, Legal Expense, Legal Invoice, Legal Payment, Legal Trust Entry (+ Legal Invoice Line) |
| **Legal Documents** | Legal Document, Legal Document Template (+ Legal Document Version) |

That is 34 DocTypes, plus 3 desk pages, 2 calendar views, 9 script reports, 8 number cards, 4 dashboard charts, 6 print formats, 2 web pages, 6 email templates and a workspace.

## Installation

Use the branch that matches your bench:

| Branch | Frappe | ERPNext (optional) | Python |
|---|---|---|---|
| [`version-16`](https://github.com/usama425/LegalDesk/tree/version-16) | v16 | v16 | 3.14 |
| [`version-15`](https://github.com/usama425/LegalDesk/tree/version-15) | v15 | v15 | 3.10 or newer |
| [`version-14`](https://github.com/usama425/LegalDesk/tree/version-14) | v14 | v14 | 3.10 or newer |

```bash
cd ~/frappe-bench

# get the app (the branch must match your Frappe version)
bench get-app https://github.com/usama425/LegalDesk --branch version-16

# install on any site (ERPNext is optional)
bench --site your-site.local install-app legal_desk
bench build --app legal_desk
bench --site your-site.local migrate
```

Requirements:
- Frappe v14, v15 or v16, with the socket.io server and the scheduler running (both are part of every standard bench)
- ERPNext v14, v15 or v16, optional
- No extra Python packages. PDFs use Frappe's own PDF generator, and documents from templates are stored as HTML when no PDF engine is available.

On install, LegalDesk creates:
- **Roles**: Legal Managing Partner, Legal Lawyer, Legal Staff, Legal Accounts, and Legal Client (website only)
- **9 practice areas** with their usual billing arrangement and colour (Litigation, Corporate and Commercial, Employment, Family, Intellectual Property, Real Estate, Criminal Defence, Arbitration, Personal Injury)
- **12 activities** with UTBMS activity and task codes, and **9 expense types** with UTBMS expense codes (photocopying, courier, court fees, experts, translation and more)
- **4 payment modes**: Bank Transfer, Cheque and Card (reference required) and Cash
- **6 deadline rules** (see [Deadlines and court days](#deadlines-and-court-days))
- **3 document templates**: Engagement Letter, Letter Before Action and Hearing Notice to Client
- **LegalDesk Settings** with sensible defaults: 0.1-hour billing increment rounded up, a 16-hour daily limit, 30-day payment terms, an 80% conflict match threshold, hearing reminders 7 and 1 days before (3 days before for clients), and the client portal switched on

## Getting started

1. Open **LegalDesk** from the apps screen (the sidebar on v14), or go to `/desk/legaldesk`.
2. To try everything at once, open **LegalDesk Settings** and click **Load Sample Data**. It builds a sample firm, Hartley & Mehta LLP, in the background (about a minute):
   - five lawyers and paralegals with logins (`…@hartleymehta.example`), an accounts user, and three courts (two with court holidays)
   - eight clients and eight matters across the billing arrangements: hourly with a budget, capped fee, fixed fee, contingency, a confidential acquisition with an ethical wall, and a closed lease
   - each matter opened through a cleared conflict check, plus one declined direct conflict, one waiver with signed consent and one check still waiting
   - three months of time and expenses, invoices paid, part-paid and paid from trust, and retainers in trust
   - hearings with outcomes (directions, an adjournment that scheduled the next hearing, and a judgment that started the appeal deadline) and hearings coming up
   - documents with versions, a privileged opinion, a letter generated from a template, and client updates
   - a portal login for the Northwind client (`maria.lopez@northwind.example`; set a password from the User form to try `/my-cases`)
3. For your own firm:
   - set the firm's name, logo and address, billing rules and tax in the settings
   - add **Timekeepers** (each linked to a login, with rates) and **Courts** (with their holidays)
   - check the **Deadline Rules** and **Document Templates**
4. Take on work: create a **Conflict Check**, run it, decide it, then **Create Matter**, add the team and click **Open Matter**.
5. Work from the **Diary**, the **Timesheet** and the **Billing** page. Share matters with clients from the client form with **Give Portal Access**.

## Conflict checking

**What is searched**: every client name and other name, with the client's status (Prospect, Active or Former Client); every company or person related to a client; every party and party alias on every matter, with its role, whether it is adverse, and whether the matter is live.

**Matching**: names are normalised (accents, punctuation, "&", company suffixes such as Ltd, LLC, GmbH or plc, and titles), then scored from 0 to 100 as the best of:

```
exact (also in another word order)        100
fuzzy ratio of the sorted words           SequenceMatcher × 100
shared words                              common ÷ all × 100
one name inside the other                 85 (one word) or 90 (two or more)
initials                                  85   (IBM ↔ International Business Machines)
```

Matches at or above the threshold (80, a setting) are classified:

| Match | Means |
|---|---|
| The other side is a current client | **Direct Conflict**: acting against your own client |
| The new client is adverse to a client on a live matter | **Direct Conflict** |
| The other side is a former client | **Former Client**: review duties of confidentiality |
| The other side is related to a client (parent, director, spouse…) | **Related Party** |
| Anything else above the threshold, including opposing counsel matching a client | **Possible Match** |
| The new client is already a client | **Existing Client** (for information) |

Any match other than Existing Client makes the check a **Possible Conflict**. Changing the names on an undecided check clears its results, so a decision always relates to the names that were searched.

## Deadlines and court days

```
calendar days:  due = trigger date ± N days, moved to the next court day (or the previous one for "before"
                rules) when it falls on the court's weekend or a court holiday
court days:     due = N court days after (or before) the trigger date, skipping weekends and court holidays
```

Each court has its own closed weekdays and holidays, and the firm's default weekend applies when a court has none. The installed rules:

| Rule | Trigger | Due |
|---|---|---|
| Appeal After Judgment | judgment delivered | 30 calendar days after |
| Comply With Court Order | order made | 14 calendar days after |
| Written Submissions Before Hearing (litigation) | hearing scheduled | 7 court days before |
| Brief the Client Before Hearing | hearing scheduled | 2 court days before |
| Engagement Letter | matter opened | 3 calendar days after |
| Limitation Check (litigation) | matter opened | 7 calendar days after |

Rules can be limited to a practice area. A rule never creates the same deadline twice. Hearing deadlines move when the hearing is rescheduled and are cancelled when it is adjourned or cancelled.

## Time and billing maths

```
billable hours = hours rounded up (or to the nearest) billing increment       1.23 h → 1.3 h at 0.1 h
rate           = the matter's rate for the timekeeper → the matter's rate → the timekeeper's standard rate → firm default
amount         = billable hours × rate      (0 when not billable; contingency and pro bono time is never billable)
standard value = billable hours × the timekeeper's standard rate                        (for realization)

fees           = time + fixed fee (billed once per matter) + adjustments
fee cap        = adjustment −(fees on this invoice − (cap − fees billed before)) when over the cap
discount       = fees × discount %                       (the matter's, else the client's)
tax            = (fees − discount [+ expenses]) × tax rate
total          = fees − discount + expenses + tax
outstanding    = total − applied from trust − payments − written off
status         = Draft · Unpaid · Partly Paid · Overdue · Paid · Written Off · Cancelled
```

The reports use:

```
utilization  = billable hours ÷ (annual target × days in the period ÷ 365)
realization  = fees billed ÷ the same time at standard rates
collection   = money received ÷ fees billed
profit       = money received − hours × the timekeeper's cost rate
```

**LEDES 1998B**: one pipe-delimited line per fee and expense with its 24 standard fields. The file includes the UTBMS task, activity and expense codes, the timekeeper's ID, name and classification (PT, AS, OC, LA), and the client's own matter reference. An invoice discount becomes an invoice-level adjustment (`IF`) line, so the lines always add up to the invoice total.

## Client trust money

```
balance       = deposits − transfers to invoices − refunds − payments to third parties     (submitted entries only)
submit        = lock the matter (and invoice) row ─► refuse if the balance would go below zero,
                or a transfer is more than the invoice owes ─► store the balance after
cancel        = a deposit only while the money it brought in is still unspent
close matter  = refused while the balance is above zero
```

Clients see their trust balance in the portal (a setting), and the **Trust Statement** print format lists every movement by matter with running balances. The statement only includes the matters the person printing it may see.

## Client portal

| Page | What |
|---|---|
| `/my-cases` | the client's shared matters (status, stage, a "where things stand" note from the lawyer, next hearing, lawyer, money in trust) and invoices to pay, with PDF downloads |
| `/my-case?matter=…` | upcoming hearings (date, time, court, courtroom), past hearings with the outcomes the lawyer shared, updates (theirs and the firm's), shared documents (never privileged ones), invoices, the trust balance, the lawyer's contact details, a message form and document upload |

- Clients get portal access from the client form (**Give Portal Access** creates a website login), land on `/my-cases` after logging in, and find it in the portal menu.
- **Sharing**:
  - a person can act for several clients, for example a general counsel
  - each matter can be hidden from the portal
  - invoices and trust balances can be switched off in the settings
- **Messages and uploads**: messages become Matter Updates marked "From Client". Uploads are filed as documents shared on the matter, are checked by file type and size, and are allowed per portal user. The team is notified of both straight away.
- Every portal endpoint finds the client's matters from the logged-in user, never from a parameter. Uploads and messages are POST only and rate limited, and portal users can open their own submitted invoices through Frappe's print view (`has_website_permission`).

## Roles and permissions

| Role | Can |
|---|---|
| **Legal Managing Partner** | everything: decides conflict checks, sees every matter except confidential ones they are not on, reopens matters, moves trust money, writes off, settings and sample data |
| **Legal Lawyer** | the matters they work on: opens, holds and closes them, hearings, deadlines, documents, their own time and expenses, draft invoices |
| **Legal Staff** | paralegals and secretaries: the matters they work on (diary, documents, their own time); cannot open or close matters |
| **Legal Accounts** | the billing side of every matter: time, expenses, invoices, payments, trust money and write-offs (hearings, deadlines and documents stay need-to-know) |
| **Legal Client** | website only: `/my-cases` |

- **Need-to-know, row by row**:
  - a matter, and everything in it (hearings, deadlines, updates, documents, time, expenses, invoices, payments, trust money), is visible to its team and its responsible and originating lawyers
  - people always see their own time and expenses
  - managing partners see every matter that is not confidential
  - accounts see the billing side
  - a screened user never sees the matter, whatever their role
  - the rule is applied twice, as SQL for lists, reports and link searches (`permission_query_conditions`) and per document (`has_permission`), and the reports apply it to their own SQL
- **Field level**: a timekeeper's cost rate is at permission level 1 (managing partners and accounts).
- Every desk endpoint checks roles, document permissions or matter access itself.

## Reports, screens and dashboard

**Desk pages**:
- **Diary**: hearings and deadlines day by day, with missed deadlines on top
- **Timesheet**: the week as a matter × day grid, with the weekly target
- **Billing**: the pre-bill list and line-by-line review

**Script reports**:

| Report | Shows |
|---|---|
| Legal Hearing Cause List | hearings in a period by court and time, with case number, lawyer and judge |
| Legal Upcoming Deadlines | open and missed deadlines with days left, by person, type or matter |
| Legal Matter Pipeline | per practice area: open, on hold, in intake, opened and closed in the period, average days to close, billed, unbilled and owed (chart) |
| Legal Billable Hours | per timekeeper: hours, billable and non-billable, target, utilization, value, billed and written off (stacked chart) |
| Legal Unbilled Work | per matter: unbilled time and expenses with aging buckets (chart) |
| Legal Receivables Aging | unpaid invoices by days overdue (chart) |
| Legal Matter Profitability | per matter: hours, value at standard rates, fees billed, collected, cost of time, profit, margin, realization and collection |
| Legal Trust Ledger | every trust movement with running balances per matter |
| Legal Conflict Check Register | every check with its result, decision, who decided and why |

**Dashboard**: 8 number cards (open matters, hearings this week, deadlines due, missed deadlines, my hours this month, unbilled work, receivables, trust money held) and 4 charts (billable hours per week, matters by practice area, invoiced per month, hearings by court) on the **LegalDesk** workspace.

**Print formats**:
- **Invoice**: fees, expenses, discount, tax, money applied from trust and payments, a summary of time by timekeeper, and payment instructions
- **Pre-Bill**: for internal review, every line with UTBMS codes, standard and billed amounts, realization, budget and money in trust, and a sign-off box
- **Matter Report**: parties, team, money, hearings, upcoming deadlines and updates, marked privileged and confidential
- **Conflict Check**: the names searched, the matches and the decision
- **Payment Receipt**
- **Trust Statement**

## Automation

| When | Job |
|---|---|
| Daily | Deadline reminders (7, 3 and 1 days before; missed deadlines flagged and managers told) → hearing reminders (team 7 and 1 days before, client 3 days before) → overdue invoices and client reminders → next hearing and next deadline on every open matter |
| Every day at 07:00 | The morning digest: each lawyer's hearings and deadlines for today and tomorrow |

The daily steps run in that order, each in its own savepoint, so one failure is logged without stopping the rest. Every email is optional: nothing is sent without an outgoing email account, and a mail problem never stops the action that sends it. Reminders remember which ones were sent, so nobody gets the same reminder twice.

Real-time (Socket.io):
- `legal_diary_update` refreshes open Diary pages when hearings or deadlines change
- `legal_time_update` refreshes open Timesheets
- `legal_alert` shows desk pop-ups (new team member, client message or upload, budget alert, conflict decision)

Events are published after the transaction commits.

## ERPNext integration (optional)

With ERPNext installed, LegalDesk adds:
- an **Accounting** tab in LegalDesk Settings: Post to ERPNext, Company, Cost Center, Operating Bank Account, Fee Income Account, Expense Recovery Account, Tax Account, Trust Bank Account and Client Trust Liability Account
- an **Account** field on each Legal Payment Mode
- a **Journal Entry** link on Legal Payment and Legal Trust Entry

When posting is on, each submitted movement becomes a draft Journal Entry for the accountant:

| Movement | Debit | Credit |
|---|---|---|
| Client payment | the payment mode's account | fee income, recovered expenses and tax, in the invoice's proportions |
| Trust deposit | trust bank | client trust liability |
| Transfer from trust to an invoice | trust liability, and the operating bank | trust bank, and income and tax |
| Refund, or payment to a third party | trust liability | trust bank |

Cancelling the payment or trust entry deletes its draft entry, and refuses while the entry is submitted. Cancelling or deleting the Journal Entry clears the link. The fields are added on install and on every migrate, so ERPNext can also be installed later.

## API

Desk (`legal_desk.api`, role, permission and matter-access checked):

| Method | Does |
|---|---|
| `open_matter` / `hold_matter` / `close_matter(matter, outcome, force)` / `reopen_matter` | matter status |
| `matter_dashboard(matter)` | figures for the matter overview |
| `generate_document(matter, template)` / `download_matter_documents(matter)` | documents (PDF from a template, ZIP of a matter) |
| `diary_data(start, days, timekeeper, court)` | data for the Diary page |
| `record_outcome(hearing, outcome_type, ...)` / `cancel_hearing` / `complete_deadline` / `reopen_deadline` | the diary |
| `move_hearing` / `move_deadline` | calendar drag and drop |
| `timesheet(timekeeper, start)` / `add_time(...)` / `delete_time` | time |
| `unbilled_matters()` / `unbilled_work(matter)` / `make_invoice(matter, up_to, time_entries, expenses)` / `write_off_work` | billing |
| `record_payment` / `apply_trust` / `deposit_trust` / `write_off_invoice` / `download_ledes` | money |
| `load_sample_data()` | sample firm |

Portal (`legal_desk.portal_api`): `download_document` and `download_invoice` (for the client's own matters and invoices), `upload_document` and `send_message` (POST only, rate limited).

## Running tests

```bash
bench --site your-site.local set-config allow_tests true
bench --site your-site.local run-tests --app legal_desk
```

The suite covers:
- **`tests/test_calculations.py`** (17 tests, pure functions, no database needed):
  - name normalisation, similarity, conflict classification and ordering
  - court days and deadline rules
  - reminders
  - rounding, rate resolution, time and expense values, invoice totals, fee caps and fixed fees, invoice status and aging
  - trust rules
  - utilization, realization and collection
  - the LEDES 1998B file
- **`tests/test_conflicts.py`** (6 tests): direct conflicts both ways, unrelated names, reasons and signed consent for decisions, names locked after a decision, no opening without a cleared check, creating a matter from a check.
- **`tests/test_billing.py`** (9 tests): rounding and matter rates, the daily hour limit, invoicing and cancelling, fee cap, fixed fee billed once, contingency, payments and overpayment, write-offs, the LEDES export.
- **`tests/test_trust.py`** (4 tests): a retainer paying an invoice, never below zero, a spent deposit can't be cancelled, closing a matter only when money and work are settled.
- **`tests/test_diary.py`** (6 tests): rule deadlines on opening, hearing deadlines moving with the hearing, adjournment, judgment and the appeal clock, outcome and scheduling rules, deadlines changed only with the buttons.
- **`tests/test_permissions.py`** (5 tests): need-to-know access, ethical walls, lists and documents following the matter, only lawyers opening matters, and the client portal showing only what is shared.

Integration tests build a small firm of their own (lawyers with logins, a court and clients) inside the test transaction and roll it back after each test.

## Project structure

```
legal_desk/
├── legal_desk/
│   ├── hooks.py                    # apps screen, assets, calendars, row-level permissions, portal, scheduler, JE hooks, jinja
│   ├── install.py                  # roles, practice areas, UTBMS activities and expense types, rules, templates, settings, ERPNext fields
│   ├── api.py                      # desk endpoints: matters, diary, time, billing, trust, documents
│   ├── portal_api.py               # client portal data and endpoints: downloads, uploads, messages
│   ├── tasks.py                    # daily maintenance and the morning digest
│   ├── utils/
│   │   ├── calculations.py         # pure rules: names and conflicts, court days, deadlines, rounding, rates, totals, trust, ratios, LEDES
│   │   ├── conflicts.py            # conflict index, search, decisions, matter from a check
│   │   ├── matters.py              # matter lifecycle, totals, client summaries, matter overview
│   │   ├── diary.py                # hearings, outcomes, deadline rules, reminders, digest, Diary page data
│   │   ├── billing.py              # time, expenses, invoices, fee caps, payments, overdue, LEDES, timesheet
│   │   ├── trust.py                # trust balances, locks, transfers, deposits, ledgers
│   │   ├── documents.py            # files, versions, check-out, fingerprints, templates, ZIP, client uploads
│   │   ├── permissions.py          # need-to-know rules as SQL and per document, portal access
│   │   ├── accounting.py           # optional ERPNext Journal Entries
│   │   ├── demo.py                 # Load Sample Data
│   │   └── emails.py, notify.py, messages.py, settings.py, dashboard.py, jinja.py
│   ├── legal_setup/                # settings, courts, practice areas, activities, expense types, timekeepers, payment modes, rules
│   ├── legal_clients/              # clients, parties, conflict checks, Conflict Check Register, 2 print formats
│   ├── legal_matters/              # matters, hearings, deadlines, updates, Diary page, calendars, workspace, 3 reports, Matter Report
│   ├── legal_billing/              # time, expenses, invoices, payments, trust, Timesheet + Billing pages, 5 reports, 3 print formats
│   ├── legal_documents/            # documents with versions, templates
│   ├── public/                     # desk + portal CSS, shared JS (dialogs, timer, status colours, alerts), logo
│   ├── templates/emails/           # hearing and deadline reminders, daily digest, matter update, invoice, invoice reminder
│   ├── www/                        # /my-cases, /my-case
│   └── tests/                      # pure rules tests, integration tests and test data builders
├── pyproject.toml
└── README.md
```

## Technical highlights

- **A conflict engine you can test**: name normalisation and a five-way similarity score as pure functions. The index covers clients, aliases, related parties and every matter party, results are classified by seriousness, and matches the searcher may not see are masked.
- **Need-to-know security in two layers**: one rule as SQL (`permission_query_conditions`, reused inside the reports' own queries) and per document (`has_permission`). It covers teams, confidential matters, ethical walls, a billing view for accounts, and portal access derived from the session.
- **Court-day arithmetic**: deadlines counted in calendar or court days around each court's weekends and holidays, with rolling, and kept in step when hearings move, adjourn or are cancelled.
- **Money always recalculated from source**: invoice payments, trust applied and outstanding amounts are rebuilt from submitted documents, and work statuses follow the invoice through submit and cancel.
- **Concurrency-safe client money**: row locks on the matter and invoice while trust entries and payments are submitted, so two transfers can't spend the same money and an invoice can't be overpaid.
- **Fee arrangements** handled at invoice level: hourly, fixed fee billed once, a cap enforced by a self-maintaining adjustment line, contingency, pro bono and discounts.
- **E-billing**: a LEDES 1998B export with UTBMS codes, timekeeper classifications and a discount line that keeps totals consistent.
- **Document integrity**: SHA-256 fingerprints, version history, check-out locks, a privileged flag the portal can never show, and a ZIP export with a manifest.
- **Live desk pages** (Diary, Timesheet, Billing) updated over Socket.io after commit, and a running timer that survives page changes.
- **Works on first install**:
  - roles, practice areas, UTBMS activities and expense types, payment modes, deadline rules and document templates are created on install
  - one-click sample data runs through the real flows
  - email and ERPNext are optional

## Roadmap

- [ ] Online payment of invoices from the portal (payment gateway)
- [ ] Court e-filing and cause-list import
- [ ] Two-way calendar sync (Google, Outlook) for hearings and deadlines
- [ ] Matter budgets by phase (UTBMS task codes)
- [ ] E-signature for engagement letters and consents
- [ ] LEDES XML 2.x export

## Screenshots

_Add screenshots of the Diary, the Timesheet grid with the running timer, the Billing page review, a matter with its overview, a conflict check with results, an invoice and the client portal here._

## Contributing

Bug reports, ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, code style and how to run the tests, and use the [issue forms](https://github.com/usama425/LegalDesk/issues/new/choose) to report a bug or request a feature.

Security problems should be reported privately as described in [SECURITY.md](SECURITY.md).

## License

MIT. See [license.txt](license.txt).
