# Village Carrom Queue

A mobile-friendly shared queue for one village carrom board.

## Current rules and features

- Anyone can register an unlimited number of teams.
- Each team contains two different player names.
- Every registration stores its exact timestamp and displays the full date and time in India Standard Time (IST), including seconds.
- The public waiting list shows a live elapsed waiting-time counter (HH:MM:SS) for each waiting team. It updates every second and continues correctly after refresh using the saved server timestamp.
- The first registration from a browser/device keeps normal first-come priority.
- Further registrations from the same browser/device are accepted, but are placed after normal first-time-device registrations in the waiting list.
- Device recognition uses a persistent browser cookie. It is a practical deterrent, not secure device identity: clearing cookies, private browsing, or switching browsers can bypass it. Phone OTP would be needed for stronger identity checks.
- The public queue shows the current match, waiting teams, highlighted player names, and registration times.
- The public page refreshes the queue every five seconds.
- The manager uses the PIN-protected `/admin` page to start, finish, skip, or remove teams.
- Match duration can be set to 15, 20, 25, or 30 minutes. The public page polls the server and advances an expired match on the next poll.
- A QR code is available from the public page. Once deployed, it points to the public HTTPS website and works on mobile data or any Wi-Fi network.

## Run locally on Windows

Open PowerShell in this folder (the folder containing `app.py` and `requirements.txt`):

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
$env:ADMIN_PIN="choose-a-private-pin"
$env:SECRET_KEY="replace-with-a-long-random-secret"
$env:BOARD_NAME="Village Carrom Queue"
python app.py
```

Open `http://127.0.0.1:5000`. Localhost is only for testing on that computer. Same-Wi-Fi phone testing is possible using the computer's LAN IP, but it will not work for phones on mobile data or another Wi-Fi network.

## Deploy online with GitHub + Render + PostgreSQL

### A. Upload this project to GitHub

1. Extract the ZIP.
2. Open the inner `carrom_queue` folder in VS Code. It must directly contain `app.py`, `requirements.txt`, `templates`, and `static`.
3. Create a new GitHub repository, for example `village-carrom-queue`.
4. In the VS Code terminal, run:

```powershell
git init
git add .
git commit -m "Initial Village Carrom Queue"
git branch -M main
git remote add origin https://github.com/YOUR-GITHUB-USERNAME/village-carrom-queue.git
git push -u origin main
```

Replace the remote URL with the URL of your own repository. Do not commit passwords, `.env` files, database URLs, or secret keys.

### B. Create PostgreSQL on Render

1. Sign in to Render and choose **New + → PostgreSQL**.
2. Give the database a name such as `village-carrom-db`.
3. Choose a region and remember it; use the same region for the web service.
4. Create the database.
5. From the database page, copy its **Internal Database URL** (use the External URL only if the app is hosted outside Render). Treat this URL as a password; do not share or commit it.

### C. Create the Flask web service

1. In Render choose **New + → Web Service**.
2. Connect GitHub and select `village-carrom-queue`.
3. Set:
   - Runtime: `Python 3`
   - Root Directory: leave blank (the repository root contains `app.py`)
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app`
4. Add these environment variables in the service's **Environment** tab:
   - `SECRET_KEY` = a long random secret value (keep private)
   - `ADMIN_PIN` = a private manager PIN (do not use 1234)
   - `BOARD_NAME` = your village/board name
   - `DATABASE_URL` = the PostgreSQL Internal Database URL copied above
5. Create the Web Service and wait for the deploy to finish. Check the deploy logs if it fails.

### D. Test and share the QR code

1. Open the Render service's public `https://....onrender.com` URL.
2. Register a test team and confirm it appears in the queue with an IST timestamp.
3. Open the same URL on a second phone using mobile data (turn Wi-Fi off) and confirm the same queue appears.
4. Click **Show QR code** / **Download QR image** on the site. Print that QR code and place it beside the carrom board. The code points to the deployed public website.
5. Open `/admin` on the website and sign in with your `ADMIN_PIN` to manage matches.

## Important hosting notes

- The database must be persistent PostgreSQL so all phones share the same queue and registrations survive web-service restarts.
- Render's free web services spin down after 15 minutes without traffic and can take about a minute to wake. Render's free PostgreSQL database expires after 30 days. For an ongoing village queue, choose a database plan with the required retention (or another persistent PostgreSQL provider) and review current pricing/limits before relying on it.
- Do not publish `SECRET_KEY`, `ADMIN_PIN`, or `DATABASE_URL`.
- The QR code only works for everyone after deployment to a public HTTPS URL. A localhost QR code is only for local testing.
