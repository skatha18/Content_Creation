# Content Creation

This folder tests the Instagram Graph API connection using the credentials in `Config.env`.

## Files

- `Config.env` — Instagram user ID and access token
- `test-instagram.js` — connection test script
- `package.json` — npm shortcut for the test

## Run the connection test

```powershell
npm run test:instagram
```

Or:

```powershell
node test-instagram.js
```

A successful run prints the Instagram username, follower counts, and recent media. The access token is never printed.
