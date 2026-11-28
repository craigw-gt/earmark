# Setting up Earmark

This takes about 45 minutes the first time. You need a computer for steps 5 and 6. Everything else works from your phone.

**What you'll end up with:** a private web app at an address like `https://yourname.duckdns.org`. You can share articles to it from Android, and it makes audio in a British male voice with the text attached. Everything also turns up in a private podcast feed.

**Running cost:** the server only. OVHcloud's VPS-1 was £3.97 a month including VAT when this was written (2 vCores, 4GB RAM, 40GB storage, an IPv4 address and a daily backup included). The web address is free.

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

1. Go to [ovhcloud.com/en-gb/vps](https://www.ovhcloud.com/en-gb/vps/) and choose **VPS-1** from the 2027 range.
2. Choose these options when ordering:
   - **Location:** a UK data centre (London), if offered. Anywhere in Europe also works.
   - **Operating system:** **Ubuntu 26.04** (24.04 also works).
   - **Billing:** monthly, so you're not tied in.
   - Skip any paid extras. Backups are already included.
3. New OVHcloud accounts are sometimes asked for ID or a payment check before the server is created. That's normal and can take a few hours.
4. When it's ready, OVHcloud emails you a **delivery email**. It contains the server's **IP address** (four numbers, such as `51.89.1.2`), the username **ubuntu**, and a secure link to a **temporary password**. Open the link and copy the password somewhere safe.

## 4. Point your address at the server

Back on DuckDNS, paste the IP address into the **current ip** box next to your subdomain and click **update ip**.

## 5. Connect to the server

On a **Mac**, open the Terminal app. On **Windows**, open PowerShell. Then type this, using your own IP address:

```
ssh ubuntu@51.89.1.2
```

1. Type `yes` if it asks about a fingerprint.
2. Enter the temporary password from the delivery email. Nothing appears as you type a password; that's normal.
3. OVHcloud makes you **choose a new password** straight away: enter the temporary one again, then your new one twice. Make it long and keep it safe.
4. You'll be **disconnected**. That's expected. Run the same `ssh` command again and log in with your new password.

When the prompt looks something like `ubuntu@vps-...:~$`, you're on the server.

## 6. Install Earmark

Paste these three lines one at a time, using your own GitHub address in the second one. `sudo` runs a command as the administrator, and it may ask for your server password the first time:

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

**How long it takes:** on VPS-1's two cores, each minute of audio took about 26 seconds to make in my tests on two cores (your server's speed may differ a little), so a 10-minute article is ready in about 5 minutes. Several shared at once are processed one after another.

## 8. Get it in your podcast app (recommended for listening on the go)

1. Install **AntennaPod** from the Play Store.
2. In Earmark, tap **Feed** and then **Copy**.
3. In AntennaPod, go to **Add podcast → Add podcast by RSS address**, paste the address and subscribe.
4. When an episode is playing, open the player's **⋮** menu and choose **Transcript** to read along.

Treat the feed address like a password, because anyone who has it can listen to your library.

---

## Looking after it

**Update to a newer version** (after you change the code on GitHub):

```
ssh ubuntu@YOUR-IP
sudo bash /opt/earmark/deploy/update.sh
```

**Change your passcode or address:** run `sudo bash /opt/earmark/deploy/setup.sh` again. Your library is kept.

**Back up your library:** everything lives in `/opt/earmark/data`. From your computer:

```
scp -r ubuntu@YOUR-IP:/opt/earmark/data ./earmark-backup
```

**Something isn't working:**

| Problem | Try |
|---|---|
| Browser says the site can't be reached | Check the DuckDNS IP matches the server IP. Wait 5 minutes after first setup for HTTPS. |
| "Couldn't find an article on that page" | Paywalled, video-heavy or script-built pages can't be read. Try the site's Reader view to see whether there's any text to extract. |
| "The site refused access" | That site blocks automated readers. Nothing to fix on your side. |
| Earmark isn't in the share menu | Make sure you installed it (step 7) and opened it once from the home screen. |
| App won't load at all | On the server run `sudo journalctl -u earmark -n 50` and look at the last lines. |
| Site unreachable even though the IP is right | In the OVHcloud control panel, check the server's **Network firewall** isn't switched on and blocking ports 80 and 443. It's off by default. |

**Make it faster:** Earmark voices one sentence per CPU core at a time, so more cores means faster audio. OVHcloud's VPS-2 (4 vCores, 8GB) was £7.21 a month excluding VAT when this was written, OVHcloud says the 2027 range upgrades in one click from the control panel; check that applies in your server's location before relying on it.

**Backups:** OVHcloud keeps an automatic daily backup of the whole server, which you can restore from its control panel. Copying `/opt/earmark/data` to your computer now and then (above) is still worth doing.
