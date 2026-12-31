const fs = require("fs");
const path = require("path");

const GRAPH_VERSION = "v21.0";
const ENV_FILE = path.join(__dirname, "Config.env");

function loadEnv(filePath) {
  if (!fs.existsSync(filePath)) {
    throw new Error(`Missing ${path.basename(filePath)}. Add IG_USER_ID and IG_ACCESS_TOKEN.`);
  }

  const vars = {};
  const lines = fs.readFileSync(filePath, "utf8").split(/\r?\n/);

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const index = line.indexOf("=");
    const key = line.slice(0, index).trim();
    const value = line.slice(index + 1).trim();
    vars[key] = value;
  }

  return vars;
}

function redact(text, secret) {
  if (!text) return text;
  if (!secret) return text;
  return String(text).split(secret).join("[REDACTED]");
}

async function graphGet(pathname, token, fields) {
  const url = new URL(`https://graph.facebook.com/${GRAPH_VERSION}/${pathname}`);
  if (fields) url.searchParams.set("fields", fields);
  url.searchParams.set("access_token", token);

  const response = await fetch(url);
  const bodyText = await response.text();
  let body;
  try {
    body = JSON.parse(bodyText);
  } catch {
    body = { raw: bodyText };
  }

  return {
    ok: response.ok,
    status: response.status,
    body,
  };
}

function printResult(label, result, token) {
  console.log(`\n${label}`);
  console.log(`  HTTP ${result.status}`);
  if (result.ok) {
    console.log(`  ${JSON.stringify(result.body, null, 2).replace(/\n/g, "\n  ")}`);
    return;
  }

  const message = result.body?.error?.message || JSON.stringify(result.body);
  console.log(`  Error: ${redact(message, token)}`);
}

async function main() {
  const env = loadEnv(ENV_FILE);
  const userId = env.IG_USER_ID;
  const token = env.IG_ACCESS_TOKEN;

  if (!userId || !token) {
    throw new Error("Config.env must include IG_USER_ID and IG_ACCESS_TOKEN.");
  }

  console.log("Instagram connection test");
  console.log(`User ID: ${userId}`);
  console.log("Token: loaded from Config.env (hidden)");

  const profile = await graphGet(
    userId,
    token,
    "id,username,biography,followers_count,follows_count,media_count"
  );
  printResult("Account profile", profile, token);

  const media = await graphGet(`${userId}/media`, token, "id,caption,media_type,timestamp,permalink");
  printResult("Recent media", media, token);

  if (!profile.ok) {
    console.log("\nResult: connection failed");
    process.exitCode = 1;
    return;
  }

  const username = profile.body.username || "(username unavailable)";
  const mediaCount = Array.isArray(media.body?.data) ? media.body.data.length : 0;
  console.log(`\nResult: connected as @${username}`);
  console.log(`Fetched ${mediaCount} media item(s) in this check.`);
}

main().catch((error) => {
  console.error(`\nResult: connection failed`);
  console.error(error.message);
  process.exitCode = 1;
});
