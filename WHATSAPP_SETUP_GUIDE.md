# SkillCraft.AI WhatsApp Cloud API Setup Guide

This guide configures the official Meta WhatsApp Business Platform Cloud API.
The Django integration remains disabled until the required production values are
entered.

## 1. Safety and number migration

The existing WhatsApp Business number is:

- `+91 7847973888`

The personal WhatsApp number must not be used for this integration.

The existing second number is currently registered in the WhatsApp Business App.
Do not automate its migration or deregistration. Meta's official onboarding
process is required.

Before any irreversible action:

1. Confirm that `+91 7847973888` is the intended business number.
2. Confirm that the personal WhatsApp number is separate and excluded.
3. Back up the WhatsApp Business App conversation history if required.
4. Confirm that the number is not required in the WhatsApp Business App after
   migration.
5. Complete the migration manually in Meta Business Manager / WhatsApp Manager.
6. Do not delete the Meta Business Account or remove the number without explicit
   approval from the account owner.

The application never performs number registration, deletion, or migration.

## 2. Meta Developer App

1. Open Meta for Developers and select the existing app:
   - App name: `SkillCraftAIHub`
2. Confirm that the WhatsApp product is added.
3. Confirm the use case: `Connect with customers through WhatsApp`.
4. In WhatsApp Manager, confirm the business portfolio and phone number.
5. Do not assume that the display name is approved.

The application does not fabricate:

- phone registration status
- display-name approval
- quality rating
- messaging limit tier
- official business account status

The Django admin status page shows only values returned by Meta.

## 3. Graph API version

The application reads `WHATSAPP_API_VERSION` from Django settings.

The official Meta versioning page currently lists `v27.0` as the latest Graph
API version:

- https://developers.facebook.com/docs/graph-api/guides/versioning/

Use the current version shown in Meta Developer App. The current repository
default is `v27.0`. Confirm the version before production deployment because
Meta can release newer versions.

Do not set an unversioned Graph URL.

## 4. Phone number setup

Use the official WhatsApp onboarding flow to register `+91 7847973888`.

For a number already registered in the WhatsApp Business App:

1. Read Meta's migration instructions before proceeding.
2. Complete the migration manually in WhatsApp Manager.
3. Keep the WhatsApp Business App unavailable for the number after migration.
4. Complete phone verification in the official Meta onboarding flow.
5. If Meta requires a registration PIN, enter it through the official flow.
6. Do not call registration endpoints repeatedly for an already registered number.

After onboarding, collect:

- Phone Number ID
- WhatsApp Business Account ID
- display phone number
- verified name
- quality rating
- code verification status
- name status

The values are available in the Django admin status page after configuring the
credentials.

## 5. Production access token

Create a Meta System User in Meta Business Settings:

1. Open Business Settings.
2. Create a System User for the WhatsApp integration.
3. Assign the required WhatsApp permissions.
4. Generate a permanent production access token.
5. Store the token only in the deployment environment.
6. Do not place the token in HTML, JavaScript, React, frontend `.env`, or Git.

Required secret values:

- `WHATSAPP_ACCESS_TOKEN`
- `WHATSAPP_APP_SECRET`
- `WHATSAPP_VERIFY_TOKEN`

The app secret is used to verify `X-Hub-Signature-256`.

The verify token is a random value chosen by the application owner. It is used
by Meta during webhook verification.

## 6. Django environment

Copy `.env.example` to `.env` for local development and fill only the required
values:

```env
WHATSAPP_ENABLED=True
WHATSAPP_ACCESS_TOKEN=<production-system-user-token>
WHATSAPP_PHONE_NUMBER_ID=<phone-number-id>
WHATSAPP_BUSINESS_ACCOUNT_ID=<whatsapp-business-account-id>
WHATSAPP_API_VERSION=v27.0
WHATSAPP_VERIFY_TOKEN=<random-verification-token>
WHATSAPP_APP_SECRET=<meta-app-secret>

WHATSAPP_OTP_TEMPLATE=skillcraft_otp
WHATSAPP_PAYMENT_TEMPLATE=skillcraft_payment
WHATSAPP_JOB_TEMPLATE=skillcraft_job

WHATSAPP_DEFAULT_COUNTRY_CODE=91
WHATSAPP_DEFAULT_LANGUAGE=en
WHATSAPP_API_TIMEOUT=30
```

Do not commit `.env`.

In Render, enter the secret values in the Render dashboard. The repository
`render.yaml` declares the required environment keys. Keep
`WHATSAPP_ENABLED=False` until credentials and templates are ready.

## 7. Message templates

Templates must be created in WhatsApp Manager and approved by Meta.

The application does not assume approval.

### Authentication template

Name: `skillcraft_otp`

Category: `AUTHENTICATION`

Language: `en`

Suggested body:

```text
Your SkillCraft.AI verification code is {{1}}.
This code expires in five minutes.
```

Variable order:

1. six-digit OTP

The OTP is stored only as a Django password hash. It is never returned in API
responses or written to application logs.

### Payment template

Name: `skillcraft_payment`

Category: `UTILITY`

Language: `en`

Suggested body:

```text
Hello {{1}},

Your payment for {{2}} has been successfully received.

Amount: {{3}}
Transaction ID: {{4}}

Thank you for enrolling with SkillCraft.AI!
Your learning journey starts here.
```

Variable order:

1. student name
2. course or combo title
3. amount and currency
4. Razorpay payment ID or internal payment ID

### Job template

Name: `skillcraft_job`

Category: `UTILITY` or `MARKETING`, depending on the final approved content.

Suggested body:

```text
Hello {{1}},

A new career opportunity is available.

Job Role: {{2}}
Company: {{3}}
Location: {{4}}

View details:
{{5}}

SkillCraft.AI Career Assistance Team
```

Variable order:

1. student name
2. job role
3. company
4. location
5. application URL

Use `UTILITY` only when the content is a transactional career-assistance alert
that is permitted by Meta. Use `MARKETING` only for promotional outreach and
ensure consent. The current Django integration requires `whatsapp_opt_in=True`
before sending.

Template names in Django settings must match WhatsApp Manager exactly.

The initial database migration creates three template records with
`PENDING` approval status. An administrator must update each record to
`APPROVED` in Django Admin only after Meta has approved the matching template.
The integration will not send a template whose Django record is rejected,
paused, disabled, or still pending.

## 8. Webhook setup

Production callback URL:

```text
https://<production-domain>/webhooks/whatsapp/
```

In Meta Developer App:

1. Open WhatsApp > Configuration.
2. Set the callback URL to the production HTTPS URL.
3. Enter the configured `WHATSAPP_VERIFY_TOKEN`.
4. Subscribe to:
   - messages
   - message status updates
5. Save the webhook.

The Django endpoint:

- validates `hub.mode`
- validates `hub.verify_token`
- returns `hub.challenge`
- validates `X-Hub-Signature-256`
- rejects unsigned or invalid payloads
- deduplicates webhook events
- stores message statuses and delivery logs

The callback URL must be HTTPS in production.

## 9. Django admin

Open Django Admin and select WhatsApp messages.

The object tools provide:

- WhatsApp status and connection test
- actual phone number details returned by Meta
- business account phone numbers returned by Meta
- message totals
- successful and failed message counts
- latest message status
- webhook event count
- template configuration status

The admin page never displays the complete access token or app secret.

## 10. Local testing

Run:

```bash
python manage.py check
python manage.py test whatsapp_integration
```

The test suite mocks Meta requests and does not send real WhatsApp messages.

To test webhook verification locally:

```text
GET /webhooks/whatsapp/?hub.mode=subscribe&hub.verify_token=<token>&hub.challenge=test
```

For real Meta testing, use the official Meta test number and a permitted test
recipient. Do not send real messages with automated tests.

## 11. Production deployment

Run migrations:

```bash
python manage.py makemigrations whatsapp_integration accounts
python manage.py migrate --noinput
```

For Render, the existing pre-deploy command runs migrations. Confirm:

- `DEBUG=False`
- HTTPS is active
- `ALLOWED_HOSTS` contains the production domain
- `WHATSAPP_ENABLED=True`
- production secrets are entered in Render
- `WHATSAPP_API_VERSION` is current
- templates are approved
- webhook callback is configured

Run:

```bash
python manage.py check --deploy
python manage.py test
```

## 12. Troubleshooting

### Invalid access token

- Confirm that the token is a production System User token.
- Confirm that it has the required WhatsApp permissions.
- Rotate the token if it was exposed.

### Invalid Phone Number ID

- Confirm the ID from WhatsApp Manager.
- Confirm the number is registered in the same Business Account.

### Invalid Business Account ID

- Confirm the WhatsApp Business Account ID.
- Confirm the System User can access that account.

### Template rejected or paused

- Do not retry blindly.
- Review the rejection reason in WhatsApp Manager.
- Update the template and approval status in Django Admin.

### Webhook verification failed

- Confirm `WHATSAPP_VERIFY_TOKEN` matches Meta.
- Confirm the callback URL is exactly `/webhooks/whatsapp/`.
- Confirm the production domain uses HTTPS.

### Webhook signature failure

- Confirm `WHATSAPP_APP_SECRET` matches the Meta app.
- Confirm the raw request body is used for HMAC validation.

### Message not delivered

- Check the WhatsApp message record and delivery logs.
- Check Meta's error code.
- Confirm the recipient has opted in and is a valid WhatsApp number.
- Confirm the template is approved and the message limit is available.

### Number migration or display-name approval

- These actions require the official Meta process.
- Do not attempt them automatically.
- Do not claim approval or registration status until Meta returns it.
