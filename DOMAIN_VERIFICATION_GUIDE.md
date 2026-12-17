# 📧 Domain Email Authentication Guide (SPF, DKIM & DMARC)
### SkillCraft-AI Transactional Email Verification (SendGrid / Custom Domain)

To ensure that your custom branded verification emails (`Welcome to SkillCraft-AI! Verify your email to get started 🚀`) land directly in your users' primary inboxes instead of Spam or Junk folders (and satisfy Google & Yahoo 2024/2026 bulk-sender requirements), you must add these DNS records to your domain registrar (**Cloudflare, GoDaddy, Namecheap, AWS Route 53, or Squarespace**).

---

## 1. Quick Copy-Paste DNS Records Table

Replace `skillcraft-ai.com` with your actual registered domain name if different.

| Record Type | Host / Name | Target / Value | TTL | Priority / Purpose |
|---|---|---|---|---|
| **TXT** | `@` (or leave empty) | `v=spf1 include:sendgrid.net ~all` | Auto / 300 | **SPF**: Authorizes SendGrid IP servers |
| **CNAME** | `s1._domainkey` | `s1.domainkey.u.sendgrid.net` | Auto / 300 | **DKIM Key 1**: Cryptographic email signature |
| **CNAME** | `s2._domainkey` | `s2.domainkey.u.sendgrid.net` | Auto / 300 | **DKIM Key 2**: Automated key rotation |
| **CNAME** | `em` (or `mail`) | `sendgrid.net` | Auto / 300 | **Mail CNAME**: Custom Return-Path handling |
| **TXT** | `_dmarc` | `v=DMARC1; p=quarantine; pct=100; rua=mailto:dmarc-reports@skillcraft-ai.com; aspf=r; adkim=r` | Auto / 300 | **DMARC**: Strict spoofing protection policy |

> [!NOTE]
> If you already have an existing SPF record (e.g., from Google Workspace `include:_spf.google.com`), simply merge SendGrid into it instead of creating a second TXT record:
> `v=spf1 include:_spf.google.com include:sendgrid.net ~all`
> *(Never have two separate SPF TXT records on the same root domain).*

---

## 2. Registrar-Specific Step-by-Step Instructions

### Option A: Cloudflare (Recommended)
1. Log in to [Cloudflare Dashboard](https://dash.cloudflare.com/) and select your domain.
2. Navigate to **DNS** -> **Records**.
3. Click **Add record**:
   - **Type**: `TXT` | **Name**: `@` | **Content**: `v=spf1 include:sendgrid.net ~all` -> Save.
   - **Type**: `CNAME` | **Name**: `s1._domainkey` | **Target**: `s1.domainkey.u.sendgrid.net` | **Proxy status**: **DNS only** (Turn off grey cloud ☁️) -> Save.
   - **Type**: `CNAME` | **Name**: `s2._domainkey` | **Target**: `s2.domainkey.u.sendgrid.net` | **Proxy status**: **DNS only** (Turn off grey cloud ☁️) -> Save.
   - **Type**: `CNAME` | **Name**: `em` | **Target**: `sendgrid.net` | **Proxy status**: **DNS only** -> Save.
   - **Type**: `TXT` | **Name**: `_dmarc` | **Content**: `v=DMARC1; p=quarantine; pct=100; rua=mailto:dmarc-reports@skillcraft-ai.com; aspf=r; adkim=r` -> Save.

---

### Option B: GoDaddy
1. Sign in to your [GoDaddy Domain Portfolio](https://dcc.godaddy.com/).
2. Click your domain -> Scroll to **DNS** -> **Manage DNS**.
3. Under **DNS Records**, click **Add New Record**:
   - Select **TXT** -> Name: `@` -> Value: `v=spf1 include:sendgrid.net ~all` -> Save.
   - Select **CNAME** -> Name: `s1._domainkey` -> Value: `s1.domainkey.u.sendgrid.net` -> Save.
   - Select **CNAME** -> Name: `s2._domainkey` -> Value: `s2.domainkey.u.sendgrid.net` -> Save.
   - Select **CNAME** -> Name: `em` -> Value: `sendgrid.net` -> Save.
   - Select **TXT** -> Name: `_dmarc` -> Value: `v=DMARC1; p=quarantine; pct=100; rua=mailto:dmarc-reports@skillcraft-ai.com; aspf=r; adkim=r` -> Save.

---

### Option C: Namecheap
1. Log in to [Namecheap](https://www.namecheap.com/) -> **Domain List** -> Click **Manage** next to your domain.
2. Click the **Advanced DNS** tab.
3. Click **Add New Record**:
   - **TXT Record** | Host: `@` | Value: `v=spf1 include:sendgrid.net ~all`
   - **CNAME Record** | Host: `s1._domainkey` | Value: `s1.domainkey.u.sendgrid.net`
   - **CNAME Record** | Host: `s2._domainkey` | Value: `s2.domainkey.u.sendgrid.net`
   - **CNAME Record** | Host: `em` | Value: `sendgrid.net`
   - **TXT Record** | Host: `_dmarc` | Value: `v=DMARC1; p=quarantine; pct=100; rua=mailto:dmarc-reports@skillcraft-ai.com; aspf=r; adkim=r`

---

## 3. How to Verify DNS Propagation & Test

DNS changes usually propagate within 5 to 15 minutes (up to 24 hours globally).

### Check from Terminal:
```bash
# Check SPF Record
dig TXT skillcraft-ai.com +short

# Check DMARC Record
dig TXT _dmarc.skillcraft-ai.com +short

# Check DKIM Record
dig CNAME s1._domainkey.skillcraft-ai.com +short
```

### Free Online Validation Tools:
- [MXToolbox SPF / DKIM Lookup](https://mxtoolbox.com/spf.aspx)
- [dmarcian DMARC Inspector](https://dmarcian.com/dmarc-inspector/)
- [SendGrid Sender Authentication](https://app.sendgrid.com/settings/sender_auth) -> Click **Verify Records**.

---

## 4. Expected Result

Once verified:
1. Emails sent by SkillCraft-AI will display as **Signed by: `skillcraft-ai.com`** and **Mailed by: `em.skillcraft-ai.com`**.
2. Zero spam classification on Gmail, Microsoft Outlook, iCloud, and Yahoo Mail.
3. Custom branded verification links auto-launch the app via verified deep linking.
