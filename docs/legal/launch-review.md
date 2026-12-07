# Legal launch review: CA Unpacker

**Reviewed:** 7 December 2026. Drafts only; this branch does not add public URLs, record acceptance, or change product behavior.

- [Terms of Service](terms-of-service.md)
- [Privacy Policy](privacy-policy.md)

## Before publishing

| Owner | Decision or check |
| --- | --- |
| Founders | Confirm the full contracting/legal operator, entity type, business address, support inbox, and public complaint contact with a named owner. Do not substitute the brand for the legal provider. |
| Founders and finance | Confirm sales countries, B2B versus consumer sales, taxes and invoicing, payment provider, billing interval, manual versus automatic renewal, cancellation and refund rules. The code tracks monthly file usage; it is not proof of a recurring billing integration. |
| Operations | Inventory the live Supabase project and backup regions, website request/security logs and cookies, release/storage hosts, support and AI provider settings, and any firm-managed SMTP path. Confirm what each provider stores and for how long. |
| Operations and counsel | Agree retention and deletion rules for online identity, dormant accounts, device and usage data, support tickets and logs, invoices, and backups. Assign responsibility to handle privacy requests and security incidents. Verify applicable notification and log-retention deadlines rather than promising “instant deletion.” |
| Counsel | Review Indian law in force on the actual launch date, complaint and privacy rights, the consumer-sales model, any professional confidentiality obligations, liability and dispute terms, and any international sales. Add any required terms or notices specific to countries where the software will be sold. |
| Product and engineering | Verify each feature and disclosure against the signed build and deployed services. Only after approval, add readable Terms and Privacy links before sign-up or purchase and in website/app account screens. Record the version of terms accepted and timestamp where appropriate. Keep optional online assistance and any other consent separate; don't call acknowledgement of a privacy notice blanket consent. |
| QA | Verify links signed out, with keyboard and on mobile; exercise the actual support, withdrawal and deletion workflows using dummy data. Confirm online/offline boundaries from the packaged Windows app; validate mail/provider behavior on staging before enabling it. |

## Code-to-copy checks

- Account fields, device fingerprints and monthly aggregate counts: `supabase/migrations/20260903100000_auth_schema.sql`, `supabase/functions/heartbeat/index.ts`, `supabase/functions/check-quota/index.ts`.
- Local processing: `apps/engine/library.py`, document parsers and pack writers. Office AnyDoc is called using its local conversion path; don't describe development research tools as production processors.
- Optional support egress: `apps/engine/support/remote.py`, `supabase/functions/support-bot/index.ts`, `supabase/functions/support-request/index.ts`, `supabase/migrations/20261204120000_support_requests.sql`. Source wiring does not prove hosted functionality is enabled.
- Hosting and software distribution: `netlify.toml`, `apps/web/src/lib/supabase.ts`, `apps/web/src/lib/github.ts`, `apps/engine/updates.py`.
- Not assumed deployed: the paid-through notice on `feat/admin-paid-through` and opt-in CA-approved client emails on `feat/client-email-reminders`. Remove or retain the conditional language based on the final launch feature set. Do not promise a client portal, automatic cancellation, or remote erasure of local workspaces.

## Primary legal sources for Indian counsel

- [Digital Personal Data Protection Act, 2023](https://www.indiacode.nic.in/indiacode/handle/123456789/22037?view_type=browse), [Act commencement notification G.S.R. 843(E)](https://www.meity.gov.in/static/uploads/2025/11/c56ceae6c383460ca69577428d36828b.pdf), and [DPDP Rules, 2025](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf). The Gazette phases in provisions. In particular, the notification puts the Act's main notice and processing provisions in the 18-month phase, not all in force as of this draft. Check later notifications and the actual launch date.
- [Information Technology (SPDI) Rules, 2011](https://upload.indiacode.nic.in/showfile?actid=AC_CEN_45_76_00001_200021_1517807324077&filename=GSR313E_10511%281%29_0.pdf&type=rule). Assess the current transition framework and whether the operator receives sensitive information in practice, including via support.
- [Consumer Affairs official rules index](https://consumeraffairs.gov.in/pages/consumer-protection-acts) and [2026 E-Commerce Amendment Gazette](https://egazette.gov.in/WriteReadData/2026/276125.pdf). Check applicability, commencement, display and grievance obligations for the actual seller and checkout, even if most customers are accounting firms.
- [CERT-In Directions and official FAQs](https://www.cert-in.org.in/Directions70B.jsp). Review applicable incident reporting, log-retention and operational requirements with the responsible engineer and counsel.
