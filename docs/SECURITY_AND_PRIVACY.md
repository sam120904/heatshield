# Security and privacy

HeatShield currently has no user accounts. Forecast and alert-history APIs are public. Subscription creation requires explicit consent and contact verification. The operator-only cache refresh requires `ADMIN_API_TOKEN`; it is disabled when unset.

## Data collected and purpose

| Data | Why it is used | Storage |
| --- | --- | --- |
| Email address or Telegram chat ID | Deliver verification and forecast alerts | `subscribers.contact_value` in the configured SQL database |
| Optional display name | Subscription personalization; currently not required for delivery | `subscribers.name` |
| City or searched coordinates | Select the forecast location | Subscriber row |
| Language and threshold band | Format alert and decide when it qualifies | Subscriber row |
| Consent timestamp and policy version | Record the affirmative form action | Subscriber row |
| Verification timestamp | Record successful possession of the contact channel | Subscriber row |
| Unsubscribe/verification token digests | Validate cancellation and one-time contact verification without retaining raw secrets | Subscriber and `subscriber_tokens` tables |
| Alert and notification status | Deduplicate alerts and troubleshoot delivery | `alerts` and `notification_log` tables |

SMTP credentials and the Telegram bot token are server-side environment settings. Subscriber data is not encrypted at the application field level; use restricted database credentials, encrypted disks/backups, and limited operator access. The SMTP adapter uses STARTTLS. Telegram calls the HTTPS Bot API.

## Consent, verification, and cancellation

The browser requires an explicit consent checkbox. Email addresses are lowercased and trimmed; Telegram chat IDs are validated as numeric identifiers. New subscriptions remain inactive until a 32-byte URL-safe verification code is entered. The code digest is stored, the code expires after 30 minutes, and successful verification consumes it. Verification is sent through the configured SMTP or Telegram channel; console dry-run does not reveal verification codes and cannot activate a subscription.

The initial unsubscribe token and each later alert-link token are random capabilities. The application stores SHA-256 digests. The raw initial token is returned to the browser and included in the verification message; an alert-specific raw token is included in the intended alert message. Possession permits unsubscribe or deletion. Tokens do not expire so one-click links remain usable; cancellation revokes all links by deactivating the subscriber, and deletion removes all associated token digests. The unsubscribe page disables caching, sends no referrer, and removes the token from the address bar after loading it. Avoid forwarding these messages or exposing their links.

Unsubscribe disables future notifications but retains the subscriber row. **Delete my data** calls `POST /api/delete-subscription` and removes the subscriber, its token digests, and notification-log rows. Global forecast alert history remains because it does not contain contact details. There is no automatic retention purge yet; unsubscribed subscriber data remains until a deletion request or operator-maintained database cleanup.

Before contact verification was added, existing subscribers had no recorded consent or proof of contact ownership. Migration `d79a3f5b21c4` leaves their rows and unsubscribe digests intact but deactivates them. They must subscribe and verify again before receiving alerts.

## Known limits

- Contact details are clear text in the database and may also be present in provider systems.
- Verification codes are delivered through email or Telegram, with no challenge resend endpoint; after expiry, submit a new subscription and delete the old pending record using its token.
- The alert scheduler is separate from the web process. Database uniqueness protects logical alerts and jobs; exact-once provider delivery is not possible after ambiguous timeouts.
- Notification delivery is synchronous, has no retry queue/backoff, and can have ambiguous outcomes after provider timeouts.
- Rate limiting is in-process and keyed by the connection IP. It is not shared across replicas; configure trusted proxy behavior deliberately before deployment.
- No compliance certification or legal review has been performed.
