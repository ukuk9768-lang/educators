# Daily dev Reel: setup

Free tools: GitHub Actions, Kokoro voice, Python, FFmpeg, Instagram publishing API.
Do the parts in order. Never paste a token into a chat.

## Part 1: GitHub (make a test video)
1. Sign up at github.com and create a new **public** repository, e.g. `daily-reel`.
2. **Add file > Upload files**: upload `bot.py` and `requirements.txt`, then commit.
3. **Add file > Create new file**: name it `.github/workflows/daily.yml`, paste the contents of `daily.yml`, commit.
4. Open **Actions > Daily Reel > Run workflow**. Leave "Publish to Instagram" unticked.
5. When it finishes, download the **reel** file at the bottom of the run and watch it.

## Part 2: Instagram access key
1. At developers.facebook.com create an app (Business type) and add Instagram publishing with **Facebook Login for Business**.
2. Open **Tools > Graph API Explorer**, pick your app, and add these permissions:
   `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management`.
3. **Generate Access Token** and select your **Vibess** Page and Instagram account.
4. Open **Tools > Access Token Debugger**, paste the token, choose **Extend Access Token**.
5. Back in the Explorer, paste the extended token and run `me/accounts`. Copy the `access_token` shown under **Vibess**.

Meta changes these screens often, so names may differ.

## Part 3: Turn it on
In your repository: **Settings > Secrets and variables > Actions**.
- Secret `IG_USER_ID` = `17841437952134623`
- Secret `IG_TOKEN` = the Vibess Page token from Part 2
- Run the workflow once with "Publish to Instagram" ticked, and check your Instagram.
- After that it posts every day at 6:00 pm Pakistan time by itself.

It then posts daily at about 6:00 pm Pakistan time (GitHub can run late).
To stop it, add a variable `AUTO_POST` = `false` (**Variables** tab).

## Good to know
- It reads GitHub descriptions as written by each project. It filters obvious risky words and unlicensed repos, but cannot verify claims. Check your page now and then.
- Music is optional: upload a royalty-free `music.mp3` to the repository.
- If a run fails, GitHub emails you. An expired or revoked token is a likely cause.
