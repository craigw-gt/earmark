# Setting up Earmark

This takes about 45 minutes the first time. You need a computer for steps 5 and 6. Everything else works from your phone.

**What you'll end up with:** a private web app at an address like `https://yourname.duckdns.org`. You can share articles to it from Android, and it makes audio in a British male voice with the text attached. Everything also turns up in a private podcast feed.

**Running cost:** the server only. IONOS VPS S+ (1 vCore, 2GB RAM, 60GB storage, one IPv4 address included) was £5 a month plus a one-off £10 setup fee, both excluding VAT, on a monthly contract you can cancel, when this was written. That's £84 for the first year and £72 a year after, including VAT. Check the order summary for current figures. The web address is free.

---

## 1. Put the code on GitHub

The server downloads the code from GitHub. There are no passwords or personal details in the code, so the repository can be public.

1. Sign in at [github.com](https://github.com) and click **New repository**. Name it `earmark`, set it to **Public**, and tick **Add a README**.
2. On the new repository page, click **Add file → Upload files**.
3. Unzip `earmark.zip` on your computer, open the `earmark` folder, select **everything inside it** and drag it into the upload area.
4. Click **Commit changes**.
5. Check that the repository shows folders called `app`, `deploy` and `scripts` at the top level. If you see a single `earmark` folder instead, you dragged the folder rather than its contents. Delete it and try again.

Note your repository address, for example `https://github.com/your-username/earmark`.

## 2. Get a free web address

1. Go to [duckdns.org](https://www.duckdns.org) and sign in with Google or GitHub.
2. Under **sub domain**, type a name (for example `yourname-earmark`) and click **add domain**.
3. Leave the page open. You'll paste your server's IP address in here in step 4.

## 3. Rent the server

1. Go to [ionos.co.uk/servers/vps](https://www.ionos.co.uk/servers/vps) and choose **VPS S+**.
2. Choose these options when ordering:
   - **Contract:** **monthly**. There's a one-off £10 setup fee (plus VAT).
   - **Data centre:** **UK**.
   - **Operating system / image:** **Ubuntu 26.04** if listed, otherwise **Ubuntu 24.04**. Both work.
   - Skip any extras (Plesk, backups, applications). The app doesn't need them.
3. When the server is ready, open the **IONOS Cloud Panel**, go to **Servers & Cloud**, and click your server. Note two things:
   - its **IP address** (four numbers, such as `82.165.1.2`)
   - the **initial password** for the **root** user, shown in the server's login details.
4. In the same panel, find the server's **Firewall policy** and make sure it allows incoming **TCP 22, 80 and 443**. Add 80 and 443 if they're missing. Without them the app can't get its HTTPS certificate and won't load.

## 4. Point your address at the server

Back on DuckDNS, paste the IP address into the **current ip** box next to your subdomain and click **update ip**.

## 5. Connect to the server

On a **Mac**, open the Terminal app. On **Windows**, open PowerShell. Then type this, using your own IP address:

```
ssh root@82.165.1.2
```

1. Type `yes` if it asks about a fingerprint.
2. Enter the initial password from the Cloud Panel. Nothing appears as you type a password; that's normal.
3. If it asks you to choose a new password, do so and keep it safe. If you're disconnected afterwards, run the same `ssh` command again with the new password.

When the prompt looks something like `root@localhost:~#`, you're on the server.

## 6. Install Earmark

Paste these three lines one at a time. Wait for each to finish and the `root@...#` prompt to come back before pasting the next, or the next line gets lost. In the second line, replace `your-username` with your GitHub username. (`sudo` means "run as administrator". You're already the administrator as root, so it simply runs.)

```
sudo apt-get update && sudo apt-get install -y git
sudo git clone https://github.com/your-username/earmark /opt/earmark
sudo bash /opt/earmark/deploy/setup.sh
```

The setup asks two questions:

- **Your app address:** your DuckDNS name, for example `yourname-earmark.duckdns.org`.
- **A passcode:** this is what you'll type to unlock the app. Use at least 10 characters, and don't reuse a password from elsewhere.

It then installs everything and downloads the voice model, which takes about 5 to 10 minutes. It finishes with `Done. Open https://...`.

## 7. Install it on your phone

1. Open your address in **Chrome** on your phone and enter your passcode.
2. Open Chrome's **⋮** menu and choose **Add to home screen**, then **Install**.
3. Open Earmark from your home screen once.

From now on, tap **Share** on any article in any app and pick **Earmark**. You can lock your phone straight away: the server does the work.

**How long it takes:** on VPS S+'s single core, each minute of audio took about 45 to 50 seconds to make in my tests, so a 10-minute article is ready in about 8 minutes. Several shared at once are processed one after another.

## 8. Get it in your podcast app (recommended for listening on the go)

1. Install **AntennaPod** from the Play Store.
2. In Earmark, tap **Feed** and then **Copy**.
3. In AntennaPod, go to **Add podcast → Add podcast by RSS address**, paste the address and subscribe.
4. When an episode is playing, open the player's **⋮** menu and choose **Transcript** to read along.

Treat the feed address like a password, because anyone who has it can listen to your library.

## 9. Voice on your own computer (optional)

A laptop or desktop voices articles several times faster than the server. On an Apple silicon Mac, a 10-minute article takes about 1 to 2 minutes instead of 8. While your computer is on and the helper is running, it takes waiting articles from the server, voices them and sends them back. When it's off or asleep, the server carries on by itself, and anything your computer was halfway through is picked up by the server after 3 minutes.

**On the server**, add a helper key. Connect as in step 5, then run:

```
echo "HELPER_KEY=$(openssl rand -hex 32)" | sudo tee -a /opt/earmark/.env
echo 'HELPER_NAME="your Mac"' | sudo tee -a /opt/earmark/.env
sudo systemctl restart earmark
```

The first line prints the key. Copy it. `HELPER_NAME` is what article pages show while it's working ("Voicing on your Mac").

**On your computer**, in a copy of the code (`git clone` your repository), with [uv](https://docs.astral.sh/uv/) installed:

```
uv venv --python 3.13 && uv pip install -r requirements.txt -r requirements-helper.txt
bash scripts/download_models.sh
```

Create a file called `.env.helper` in the same folder, using your own address and the key you copied:

```
EARMARK_SERVER=https://yourname.duckdns.org
HELPER_KEY=the-key-you-copied
```

Then start it, and leave it running:

```
.venv/bin/python scripts/helper.py
```

It says "Connected" and then shows each article as it voices it. Press Ctrl+C to stop. On a Mac, to have it start by itself whenever you log in, run `bash scripts/helper_login_item.sh` instead (and `bash scripts/helper_login_item.sh remove` to stop that). Its log is in `~/Library/Logs/earmark-helper.log`. The key only lets the helper take and return articles, not sign in, but keep it private anyway. To switch the helper off for good, delete the `HELPER_KEY` line on the server and restart.

## 10. Nicer voices from Speechify (optional)

Speechify's API has a free allowance (about 333,000 characters a month on its best model, roughly 30 to 40 average articles). Earmark uses it first and falls back to Lewis when it runs out, so there are never any charges. Each author gets a voice matched to their first name where Earmark can guess it, and keeps it. Bear in mind that the text of every article is sent to Speechify, and its terms apply.

1. Sign up at speechify.ai's API console and create an API key.
2. On the server, add it to the settings: `sudo nano /opt/earmark/.env`, add the line `SPEECHIFY_API_KEY=your-key`, save, then `sudo systemctl restart earmark`.
3. Open **Feed → Voices** and press **Check Speechify now**.

If Speechify stops accepting the key (for example it was removed or blocked) or stops answering, a warning appears at the top of every page and Lewis reads new articles until it works again. Earmark checks every few hours and clears the warning by itself. **Always Lewis** under Feed → Voices switches Speechify off.

---

## Looking after it

**Update to a newer version** (after you change the code on GitHub):

```
ssh root@YOUR-IP
sudo bash /opt/earmark/deploy/update.sh
```

**Change your passcode or address:** run `sudo bash /opt/earmark/deploy/setup.sh` again. Your library is kept.

**Back up your library:** everything lives in `/opt/earmark/data`. From your computer:

```
scp -r root@YOUR-IP:/opt/earmark/data ./earmark-backup
```

**Something isn't working:**

| Problem | Try |
|---|---|
| Browser says the site can't be reached | Check the DuckDNS IP matches the server IP. Wait 5 minutes after first setup for HTTPS. |
| "Couldn't find an article on that page" | Paywalled, video-heavy or script-built pages can't be read. Try the site's Reader view to see whether there's any text to extract. |
| "The site refused access" | That site blocks automated readers. Nothing to fix on your side. |
| Earmark isn't in the share menu | Make sure you installed it (step 7) and opened it once from the home screen. |
| App won't load at all | On the server run `sudo journalctl -u earmark -n 50` and look at the last lines. |
| Site unreachable even though the IP is right | In the IONOS Cloud Panel, check the server's **Firewall policy** allows incoming TCP 80 and 443 (step 3). |

**Make it faster:** Earmark voices one sentence per CPU core at a time, so more cores means faster audio. IONOS VPS M+ (4 vCores, 4GB) would cut a 10-minute article to about 2 to 3 minutes; it was £9 a month excluding VAT when this was written. Upgrading is done from the Cloud Panel.

**Backups:** VPS S+ doesn't include automatic backups. Copy `/opt/earmark/data` to your computer now and then (above). That folder is your whole library, including audio, text and notes.
