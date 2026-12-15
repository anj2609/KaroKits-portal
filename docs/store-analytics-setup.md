# Store analytics setup: Google Play and App Store

Goal: let AdForge read Game Hub's official download numbers from Google Play and the App Store every day,
without any app update. You set up read-only access in both stores and put the details in AdForge's `.env`
on the machine (or server) that runs AdForge.

**Ground rules**

- Never paste keys, tokens or passwords into chat, email, tickets or git. They go only into `.env` and into
  key files on the AdForge machine. `.env` is git-ignored.
- Everything here is read-only. Nothing can change the apps or their store listings.
- Both stores report 1–2 days late. Empty results on day one are normal.

**Where AdForge runs:** the `appmania` server (`ssh appmania`), in Docker, from `/home/ubuntu/adforge`.
Its settings file is `/home/ubuntu/adforge/.env`. Put key files in `/home/ubuntu/adforge-secrets/`
(create it with `mkdir -m 700 ~/adforge-secrets`), never inside `~/adforge`.
The server's disk is almost full, so do the Google sign-in (Part 1) on your own laptop and copy one small file up.

App details you will need:

| | Value |
|---|---|
| Android package | `com.gamehub.game_hub` |
| App Store app (Apple ID) | `6838253810` |

---------------------------------------------------------------------------------------------------------------

## Part 1: Google Play (your own Google account, no service account)

You need: a Google account that can open the Game Hub app in Play Console and see **Download reports**.
Do steps 1.1–1.4 on **your own laptop**, then 1.5 copies the result to the server.

### 1.1 Install the Google Cloud CLI (once)

- Windows: download and run the installer from https://cloud.google.com/sdk/docs/install
  (keep the defaults). Open a new PowerShell window afterwards.
- Check it works:

```powershell
gcloud --version
```

### 1.2 Find the reports bucket

1. Open Play Console → **Download reports** → **Statistics**.
2. At the top, click **Copy Cloud Storage URI**. It looks like
   `gs://pubsite_prod_rev_01234567890987654321/stats/installs/`.
3. Keep only the bucket name: the part between `gs://` and the next `/`, for example
   `pubsite_prod_rev_01234567890987654321`.

### 1.3 Sign in once

```powershell
gcloud auth application-default login
```

- A browser opens. Sign in with the Google account that has Play Console access and allow access.
- This saves a login file on this machine (on Windows:
  `%APPDATA%\gcloud\application_default_credentials.json`). AdForge uses that file. Do not copy it anywhere else.

### 1.4 Check it can read the reports

Replace the bucket name with yours:

```powershell
gcloud storage ls gs://pubsite_prod_rev_01234567890987654321/stats/installs/
```

You should see files like `installs_com.gamehub.game_hub_202612_overview.csv`.
If you get "403" or "AccessDenied": the account you signed in with lacks report access in Play Console
(Users and permissions → that user → **View app information and download bulk reports**), or you signed in
with a different Google account. Run 1.3 again with the right one.

### 1.5 Copy the login file to the server and add the settings

From your laptop (Windows PowerShell; on Mac/Linux the file is `~/.config/gcloud/application_default_credentials.json`):

```powershell
scp "$env:APPDATA\gcloud\application_default_credentials.json" appmania:/home/ubuntu/adforge-secrets/gcloud_adc.json
```

Then on the server (`ssh appmania`):

```bash
chmod 600 ~/adforge-secrets/gcloud_adc.json
nano ~/adforge/.env
```

Add these lines to `.env`:

```
PLAY_REPORTS_BUCKET=pubsite_prod_rev_01234567890987654321
PLAY_PACKAGE=com.gamehub.game_hub
PLAY_CREDENTIALS_FILE=/home/ubuntu/adforge-secrets/gcloud_adc.json
```

**Keep in mind:** this access belongs to the person who signed in. If that person loses Play Console access,
leaves, or changes their Google password, the import stops. Run 1.3 again (as someone with access) to fix it.

---------------------------------------------------------------------------------------------------------------

## Part 2: App Store (App Store Connect API key)

You need: an App Store Connect user with the **Admin** or **Account Holder** role (only they can create API keys).
Apple has no "sign in with your own account" option for this. A key is the only way.

### 2.1 Create the key

1. Open https://appstoreconnect.apple.com → **Users and Access** → **Integrations** → **App Store Connect API**
   → **Team Keys**.
   (First time only: click **Request Access** and accept. The Account Holder may need to do this.)
2. Click **Generate API Key** (or **+**).
3. Name: `AdForge reports`. Access: **Sales**. Click **Generate**.
4. Click **Download API Key**. You get a file like `AuthKey_ABC123XYZ9.p8`.
   **Apple lets you download it only once.** If it is lost, revoke the key and make a new one.
5. Note two values shown on that page:
   - **Issuer ID** (above the keys list, a long ID with dashes)
   - **Key ID** (in the row of the new key, e.g. `ABC123XYZ9`)

### 2.2 Find the vendor number

App Store Connect → **Payments and Financial Reports** (or **Sales and Trends** → **Reports**).
The vendor number is shown at the top left (a number like `89123456`).

### 2.3 Put the key file on the AdForge machine

```powershell
scp .\AuthKey_ABC123XYZ9.p8 appmania:/home/ubuntu/adforge-secrets/
ssh appmania "chmod 600 ~/adforge-secrets/AuthKey_ABC123XYZ9.p8"
```

Then delete every other copy (Downloads folder, chat, email).

### 2.4 Add to AdForge's `.env`

```
ASC_ISSUER_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
ASC_KEY_ID=ABC123XYZ9
ASC_KEY_PATH=/home/ubuntu/adforge-secrets/AuthKey_ABC123XYZ9.p8
ASC_VENDOR_NUMBER=89123456
ASC_APP_ID=6838253810
```

### 2.5 Check

In App Store Connect → **Sales and Trends**, Game Hub should show units for recent days. That is the same data
the key reads.

---------------------------------------------------------------------------------------------------------------

## When you are done

On the server, restart the backend once so it reads the new settings and mounts `~/adforge-secrets`:

```bash
cd ~/adforge && docker compose up -d backend
```

Then open AdForge → **Analytics** → **Store downloads**:

- Each store shows a status: **Not set up** (names the settings still missing), the last import's result, or the
  exact reason it failed (for example a refused key, or a Google account without report access).
- **Import now** (editors and admins) runs both imports at once. After that they run by themselves every 6 hours.
- The first import fetches the last 90 days (`STORE_BACKFILL_DAYS`). Days the stores have not reported yet appear later.

Tell the team which parts are done (Play, App Store or both). Do not send the values themselves.

What is shown:

| | Google Play | App Store |
|---|---|---|
| Downloads | Daily device installs (as Play Console counts them) | First-time downloads (units of product types 1, 1F, 1T, F1) |
| Also | Uninstalls, active devices, updates | Redownloads, updates |
| By country | Yes | Yes |
