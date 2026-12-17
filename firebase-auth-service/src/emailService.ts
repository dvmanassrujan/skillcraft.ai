import nodemailer from 'nodemailer';
import sgMail from '@sendgrid/mail';
import dotenv from 'dotenv';

dotenv.config();

export interface VerificationEmailOptions {
  toEmail: string;
  displayName: string;
  verificationLink: string;
}

/**
 * Generates the clean plain-text version matching the required template.
 */
export function buildPlainTextEmail(displayName: string, verificationLink: string): string {
  const name = displayName?.trim() || 'Learner';
  return `Hello ${name}, Welcome to SkillCraft-AI! Verify your account by clicking this secure link: ${verificationLink}. Happy learning! The SkillCraft-AI Team`;
}

/**
 * Generates the premium SkillCraft-AI branded HTML template.
 */
export function buildHtmlEmail(displayName: string, verificationLink: string): string {
  const name = displayName?.trim() || 'Learner';
  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Welcome to SkillCraft-AI</title>
  <style>
    body {
      margin: 0;
      padding: 0;
      background-color: #070B14;
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
      color: #F8FAFC;
    }
    .wrapper {
      width: 100%;
      background-color: #070B14;
      padding: 40px 15px;
    }
    .container {
      max-width: 580px;
      margin: 0 auto;
      background: #0E1626;
      border: 1px solid rgba(59, 130, 246, 0.25);
      border-radius: 16px;
      overflow: hidden;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.5);
    }
    .header {
      background: linear-gradient(135deg, #1E3A8A 0%, #0F172A 100%);
      padding: 30px;
      text-align: center;
      border-bottom: 1px solid rgba(59, 130, 246, 0.2);
    }
    .logo-text {
      font-size: 24px;
      font-weight: 800;
      color: #FFFFFF;
      letter-spacing: -0.5px;
    }
    .logo-accent {
      color: #3B82F6;
    }
    .badge {
      display: inline-block;
      margin-top: 6px;
      font-size: 11px;
      letter-spacing: 1px;
      color: #93C5FD;
      text-transform: uppercase;
      font-weight: 600;
    }
    .content {
      padding: 35px 30px;
      color: #CBD5E1;
      font-size: 15px;
      line-height: 1.7;
    }
    .greeting {
      font-size: 18px;
      font-weight: 700;
      color: #FFFFFF;
      margin-bottom: 16px;
    }
    .btn-container {
      text-align: center;
      margin: 32px 0;
    }
    .btn-verify {
      display: inline-block;
      background: linear-gradient(135deg, #2563EB 0%, #6366F1 100%);
      color: #FFFFFF !important;
      text-decoration: none;
      font-weight: 700;
      font-size: 15px;
      padding: 14px 34px;
      border-radius: 10px;
      box-shadow: 0 4px 20px rgba(59, 130, 246, 0.4);
    }
    .link-fallback {
      font-size: 12px;
      color: #94A3B8;
      word-break: break-all;
      margin-top: 20px;
      background: #070B14;
      padding: 12px;
      border-radius: 8px;
      border: 1px solid rgba(255, 255, 255, 0.08);
    }
    .link-fallback a {
      color: #60A5FA;
      text-decoration: none;
    }
    .footer {
      background: #070B14;
      padding: 24px;
      text-align: center;
      border-top: 1px solid rgba(255, 255, 255, 0.08);
      font-size: 12px;
      color: #64748B;
    }
  </style>
</head>
<body>
  <div class="wrapper">
    <div class="container">
      <div class="header">
        <div class="logo-text">SkillCraft<span class="logo-accent">.AI</span></div>
        <div class="badge">Next-Gen AI & Tech Learning Platform</div>
      </div>
      <div class="content">
        <div class="greeting">Hello ${name},</div>
        <p>Thank you for joining <strong>SkillCraft-AI</strong>! We are thrilled to help you master new skills with the power of AI.</p>
        <p>Please verify your email address by clicking the secure button below to activate your account:</p>
        
        <div class="btn-container">
          <a href="${verificationLink}" class="btn-verify" target="_blank">Verify My Email Address 🚀</a>
        </div>

        <p style="margin-bottom: 6px;">If the button above does not work, copy and paste this secure link into your browser:</p>
        <div class="link-fallback">
          <a href="${verificationLink}" target="_blank">${verificationLink}</a>
        </div>

        <p style="margin-top: 28px; margin-bottom: 0;">Happy learning!<br><strong>The SkillCraft-AI Team</strong></p>
      </div>
      <div class="footer">
        &copy; ${new Date().getFullYear()} SkillCraft-AI. All rights reserved.<br>
        If you did not sign up for SkillCraft-AI, you can safely ignore this email.
      </div>
    </div>
  </div>
</body>
</html>`;
}

/**
 * Primary function that dispatches the email via Nodemailer (SMTP) or SendGrid.
 */
export async function sendVerificationEmail(options: VerificationEmailOptions): Promise<{ success: boolean; messageId?: string }> {
  const { toEmail, displayName, verificationLink } = options;
  const subject = 'Welcome to SkillCraft-AI! Verify your email to get started 🚀';
  const textContent = buildPlainTextEmail(displayName, verificationLink);
  const htmlContent = buildHtmlEmail(displayName, verificationLink);
  const fromAddress = process.env.EMAIL_FROM || 'SkillCraft-AI Team <no-reply@skillcraft-ai.com>';

  const provider = (process.env.EMAIL_PROVIDER || 'smtp').toLowerCase();

  // 1. SendGrid Provider
  if (provider === 'sendgrid') {
    const apiKey = process.env.SENDGRID_API_KEY;
    if (!apiKey) {
      throw new Error('SENDGRID_API_KEY is missing in environment variables.');
    }
    sgMail.setApiKey(apiKey);

    const msg = {
      to: toEmail,
      from: fromAddress,
      subject,
      text: textContent,
      html: htmlContent,
    };

    const [response] = await sgMail.send(msg);
    console.log(`✉️ SendGrid email dispatched successfully to ${toEmail} (Status: ${response.statusCode})`);
    return { success: true, messageId: response.headers['x-message-id'] as string };
  }

  // 2. Default SMTP Provider (Nodemailer)
  const smtpHost = process.env.SMTP_HOST || 'smtp.gmail.com';
  const smtpPort = parseInt(process.env.SMTP_PORT || '587', 10);
  const smtpSecure = process.env.SMTP_SECURE === 'true' || smtpPort === 465;
  const smtpUser = process.env.SMTP_USER;
  const smtpPass = process.env.SMTP_PASS;

  if (!smtpUser || !smtpPass) {
    console.warn('⚠️ SMTP_USER or SMTP_PASS not set in environment. Nodemailer will attempt unauthenticated delivery or fail in production.');
  }

  const transporter = nodemailer.createTransport({
    host: smtpHost,
    port: smtpPort,
    secure: smtpSecure,
    auth: smtpUser && smtpPass ? {
      user: smtpUser,
      pass: smtpPass,
    } : undefined,
  });

  const info = await transporter.sendMail({
    from: fromAddress,
    to: toEmail,
    subject,
    text: textContent,
    html: htmlContent,
  });

  console.log(`✉️ Nodemailer SMTP email dispatched to ${toEmail} (MessageID: ${info.messageId})`);
  return { success: true, messageId: info.messageId };
}
