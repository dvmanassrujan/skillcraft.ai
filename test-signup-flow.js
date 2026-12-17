/**
 * Automated Integration Test Script: Custom Firebase Signup & Verification Flow (Node.js)
 * Platform: SkillCraft-AI LMS
 *
 * Run with: node test-signup-flow.js [optional_endpoint]
 */

const http = require('http');
const https = require('https');
const url = require('url');

const DEFAULT_URL = process.env.TEST_SIGNUP_URL || 'http://127.0.0.1:8000/api/signup';

async function postJson(targetUrl, payload) {
  return new Promise((resolve, reject) => {
    const parsed = new url.URL(targetUrl);
    const bodyString = JSON.stringify(payload);
    const isHttps = parsed.protocol === 'https:';
    const client = isHttps ? https : http;

    const options = {
      hostname: parsed.hostname,
      port: parsed.port || (isHttps ? 443 : 80),
      path: parsed.pathname + parsed.search,
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Content-Length': Buffer.byteLength(bodyString),
        'Accept': 'application/json',
      },
    };

    const req = client.request(options, (res) => {
      let data = '';
      res.on('data', (chunk) => { data += chunk; });
      res.on('end', () => {
        try {
          const parsedData = JSON.parse(data);
          resolve({ statusCode: res.statusCode, data: parsedData, raw: data });
        } catch (e) {
          resolve({ statusCode: res.statusCode, data: null, raw: data });
        }
      });
    });

    req.on('error', reject);
    req.write(bodyString);
    req.end();
  });
}

async function runTest() {
  const targetEndpoint = process.argv[2] || DEFAULT_URL;
  const timestamp = Date.now();
  const mockEmail = `testuser_${timestamp}@example.com`;
  const mockPassword = `SkillCraft!${timestamp}`;
  const mockDisplayName = `Test Learner ${timestamp}`;

  console.log('\n======================================================================');
  console.log('🚀 SkillCraft-AI: Running Automated Signup Integration Test (Node.js)');
  console.log('======================================================================');
  console.log(`📡 Target Endpoint: ${targetEndpoint}`);
  console.log(`👤 Mock User Email: ${mockEmail}`);
  console.log(`🔑 Mock Password:   ${mockPassword}`);
  console.log(`🏷️  Display Name:    ${mockDisplayName}`);
  console.log('----------------------------------------------------------------------');

  const payload = {
    email: mockEmail,
    password: mockPassword,
    displayName: mockDisplayName,
    first_name: 'Test',
    last_name: `Learner${timestamp}`,
    phone_number: '+15550192834',
    target_job_role: 'AI Engineer',
  };

  try {
    const response = await postJson(targetEndpoint, payload);
    console.log(`📥 Received Response | HTTP Status: ${response.statusCode}`);

    if (response.statusCode !== 200 && response.statusCode !== 201) {
      console.error(`\n❌ Test Failed: Expected HTTP 200 or 201, got ${response.statusCode}`);
      console.error('Response Body:', response.raw);
      process.exit(1);
    }

    const resData = response.data;
    if (!resData || resData.status !== 'success') {
      console.error('\n❌ Test Failed: Invalid response structure:', resData);
      process.exit(1);
    }

    const userData = resData.data || {};
    const uid = userData.uid;
    const verificationLink = userData.debugVerificationLink;

    console.log('\n✅ ASSERTION PASSED: User successfully registered in Firebase Admin Auth!');
    console.log(`   • Firebase UID:  ${uid}`);
    console.log(`   • User Email:    ${userData.email}`);
    console.log(`   • Display Name:  ${userData.displayName}`);
    console.log(`   • Email Sent:    ${userData.emailSent}`);

    // Parse out oobCode for local test link
    let localFinishUrl = null;
    if (verificationLink) {
      try {
        const parsed = new url.URL(verificationLink);
        const innerLink = parsed.searchParams.get('link');
        let oobCode = null;
        let apiKey = null;

        if (innerLink) {
          const innerParsed = new url.URL(innerLink);
          oobCode = innerParsed.searchParams.get('oobCode');
          apiKey = innerParsed.searchParams.get('apiKey');
        } else {
          oobCode = parsed.searchParams.get('oobCode');
          apiKey = parsed.searchParams.get('apiKey');
        }

        if (oobCode) {
          const keyParam = apiKey ? `&apiKey=${apiKey}` : '';
          localFinishUrl = `http://127.0.0.1:8000/finish-signup?oobCode=${oobCode}${keyParam}`;
        }
      } catch (e) {
        // ignore parse error
      }
    }

    console.log('\n======================================================================');
    console.log('🔗 GENERATED VERIFICATION LINKS');
    console.log('======================================================================');
    if (verificationLink) {
      console.log('\n1️⃣  RAW FIREBASE VERIFICATION LINK (Dispatched in branded email):');
      console.log(`    ${verificationLink}`);
    }
    if (localFinishUrl) {
      console.log('\n2️⃣  DIRECT LOCAL WEB TEST LINK (Opens local frontend /finish-signup):');
      console.log(`    ${localFinishUrl}`);
    }
    console.log('\n======================================================================');
    console.log('🎉 SUCCESS: Custom Signup & Verification Integration Test PASSED!');
    console.log('======================================================================\n');

  } catch (err) {
    console.error(`\n❌ Request Error: ${err.message}`);
    process.exit(1);
  }
}

runTest();
