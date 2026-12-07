# Client email reminders

Open a client period from **Client follow-ups**, build or refresh the pack, and
open **Request missing documents by email**. Enter the client's verified
address, select only the checklist items still needed, preview the exact email,
then approve it. The desktop sends a single checklist email. A second email is
due after 72 hours if the request is still open and those items still appear
missing in the current pack. Mark selected items received or close the
reminder to stop it. If the pack became stale, the app waits for a rebuild
rather than guessing. Deleted clients and periods remove the corresponding
queued reminders.

## Configure on each Windows profile

Use a firm-controlled mail relay that supports authenticated, implicit TLS SMTP
on port 465. Set the following environment variables for the desktop process
and restart it:

- `CA_REMINDER_SMTP_HOST`
- `CA_REMINDER_SMTP_USERNAME`
- `CA_REMINDER_SMTP_PASSWORD` (a dedicated scoped mail credential)
- `CA_REMINDER_SMTP_FROM` (the approved sender mailbox)

Do not put credentials in this repository, the installer, or screenshots.
Without all four settings, the feature cannot send. It does not enable a
hosted job or email provider. **The desktop must be open, signed in and online
for reminders to go out.** A still-open reminder overdue while the desktop was
closed is checked when the app is next opened and online. If the sender
changes, the approved automatic follow-up is cancelled.

Only the selected standard document-type labels and the recipient go into
the email. There are no attachments, customer names, dates/periods, account
numbers, amounts, links, or tracking pixels. The recipient and reminder state
live in the local workspace. SMTP acceptance is not proof of inbox delivery.
An ambiguous or interrupted send is never retried automatically. Check the
provider before manually approving another request. Use a staging relay and
dummy recipients to test before enabling on a live workspace.
