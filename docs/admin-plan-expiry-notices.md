# Admin-set plan expiry notices

An admin with MFA can set or clear a firm's **Paid through (UTC)** date on the
firm's Plan controls. The date is inclusive. The portal and desktop show a
notice from seven days before the date through the end of the recorded term
and afterward, until it is renewed or cleared. An offline desktop labels the
date as last saved and asks the customer to reconnect.

These notices do not automatically renew, charge, email, suspend, or otherwise
modify account access. Monthly import allowances still reset independently.
Existing firms start with no date and receive no expiry notice until one is set.
A date change is recorded in the service-only audit table. A stale admin form
cannot overwrite a date changed by someone else.

Roll out to staging in order: apply migration
`20261207100000_admin_plan_paid_through.sql`, deploy `admin-get-org`,
`admin-update-plan`, and `check-quota`, then ship the web and desktop clients.
Redeploy any additional Edge functions that bundle changes to shared auth only
after the migration is in place. Verify with a dummy firm and a non-admin
account before production. Verify the notice in a packaged Windows build.
