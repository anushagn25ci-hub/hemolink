# HEMOLINK
Every drop finds its way.

## Run on Windows
1. Extract the zip.
2. Double-click `start.bat` (needs Python 3.10+ and internet the first time).
3. The site opens at http://localhost:8000. Keep the black window open.

Node.js is NOT needed: the website is already built in `frontend/dist`.

Manual start:

    cd backend
    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r requirements.txt
    python -m uvicorn main:app --port 8000

After editing files in `frontend/src`:  `cd frontend`, `npm install`, `npm run build`.

## Demo logins
| Role | Mobile | Password |
|---|---|---|
| Requester (needs approval) | 9000000001 | demo@1234 |
| Trusted requester (instant alerts) | 9000000002 | demo@1234 |
| Donor O+ / B+ / A+ | 9800000001 / 2 / 3 | demo@1234 |
| Control room | (password only) | hemolink@123 |

## Demo script (3 minutes)
Use a normal window and two private windows so three people can be signed in.
1. **I need blood**: sign in as the requester, raise a Critical O+ request at Victoria Hospital.
2. **Control room**: approve it. Open *Live requests* to show why each donor was ranked.
3. **I am a donor**: sign in as 9800000001, tick the health check, accept. A 4-digit code appears.
4. Requester: enter the code, press *Blood received*.
5. Donor now shows the 90-day rest period, score and appreciation card.
6. Switch the language.

Delete `backend/hemolink.db` to reset the demo.

## Features
- Three dashboards: requester, donor, control room
- Donor blood-group proof upload, checked by the control room before any alert
- KNN search of nearest donors, then a response-likelihood model with reasons
- Search widens 5, 10, 25, 50 km on its own; rare groups search wide at once
- Requester can alert a chosen donor; contacts stay hidden until the donor accepts
- **Handover code**: proves the right donor reached the hospital
- **Alert sound and browser notification** for donors
- Live radar map, donor availability pulse, 90-day rest period, score and badges
- Compatibility explorer, WhatsApp share, directions, appreciation card, camps
- Duplicate detection, fake-request reports, audit log
- English, Kannada, Hindi, Tamil, Telugu
- ESP32 device endpoints: `POST /api/node/sos`, `POST /api/node/checkin`

## Limits (say these honestly in the review)
- Runs on your computer. Public access needs hosting.
- Alerts reach donors only while the website is open. No SMS or calls.
- Proof documents are checked by a person, not automatically.
- The response model is trained on simulated data. Donors, hospital positions and blood banks are samples.
- Passwords are hashed, but this is a prototype. Before public use: add HTTPS, change `ADMIN_PASSWORD` and `NODE_KEY`, remove demo accounts and demo buttons.
- Have native speakers check the translations.
