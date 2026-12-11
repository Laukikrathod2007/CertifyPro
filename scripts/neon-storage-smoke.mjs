// Smoke test for the Neon Object Storage "uploads" bucket.
// Uploads a small text file, lists the bucket, then reads the file back.
// Credentials come from .env (written by `neon deploy`); none are printed.
//
// Run from certificate_system/:  node scripts/neon-storage-smoke.mjs
import "dotenv/config";
import { Files } from "files-sdk";
import { neon } from "files-sdk/neon";

const BUCKET = "uploads";
const KEY = "smoke-test/hello.txt";

const required = ["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_ENDPOINT_URL_S3", "AWS_REGION"];
const missing = required.filter((name) => !process.env[name]);
if (missing.length) {
  console.error(`Missing ${missing.join(", ")}. Run \`neon deploy\` or \`neon env pull\` first.`);
  process.exit(1);
}

const files = new Files({ adapter: neon({ bucket: BUCKET }) });
const body = `Hello from CertifyPro. Uploaded ${new Date().toISOString()}\n`;

await files.upload(KEY, body, { contentType: "text/plain" });
console.log(`1. Uploaded   ${BUCKET}/${KEY} (${Buffer.byteLength(body)} bytes)`);

const listing = await files.list({ prefix: "smoke-test/" });
const items = listing.items ?? listing.files ?? listing.objects ?? listing;
const keys = (Array.isArray(items) ? items : []).map((item) => item.key ?? item.name ?? item);
console.log(`2. Listed     ${keys.length} object(s) under smoke-test/: ${keys.join(", ")}`);

const file = await files.download(KEY);
const text = await file.text();
console.log(`3. Read back  ${Buffer.byteLength(text)} bytes`);
console.log(`   Contents:  ${text.trim()}`);

if (text !== body) {
  console.error("FAIL: downloaded contents do not match the upload.");
  process.exit(1);
}
console.log(`PASS: region ${process.env.AWS_REGION}, contents match.`);
