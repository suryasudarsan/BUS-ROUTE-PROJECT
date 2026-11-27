SMART BUS ALERT – GOJAN COLLEGE

1. Install Python 3.10 or newer.
2. Open CMD in this folder.
3. Create and activate a virtual environment:
   py -m venv venv
   venv\Scripts\activate
4. Install packages:
   pip install -r requirements.txt
5. Create your environment file:
   copy .env.example .env
   Open .env and replace SECRET_KEY with a long random value.
6. Run:
   py app.py
7. Open http://127.0.0.1:5000

FIRST LOGIN
Username: admin
Password: Admin@123
Create your faculty/student accounts from Admin Dashboard. Change/remove the starter admin password before real deployment.

WHATSAPP SETUP
- Create a Meta developer app and add the WhatsApp product.
- Complete the WhatsApp Business setup and obtain a permanent/system-user access token and Phone Number ID.
- Put WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_API_VERSION in .env.
- Restart Flask.
- Use international format for student phone numbers, digits only (India example: 91XXXXXXXXXX).
- Test recipients must be opted in and added as permitted test recipients while using the test number.
- For business-initiated messages outside the 24-hour customer-service window, use an approved WhatsApp message template. This starter code sends text messages and does not implement template messages or delivery webhooks.
- The API response means Meta accepted the message request; it does not prove the message reached or was read by the student.
- Official Cloud API sends individual messages. It does not automatically post to existing WhatsApp groups.
- Faculty alert history also has an OPEN WHATSAPP link. It opens WhatsApp Web directly with the saved alert details pre-filled; scan the QR code once in the same normal browser profile, keep Stay logged in enabled, then choose the required contact/group and press Send. The app cannot bypass WhatsApp login or preserve a session if browser cookies are cleared. This sharing link does not require Cloud API credentials.
- Faculty can optionally choose an alternative bus when publishing an alert. Existing databases are upgraded automatically when the app starts.

IMPORTANT
This is a learning/demo starter. Before real college deployment, add a secure admin password-change/reset flow, HTTPS, production secret management, audit logs, rate limiting, WhatsApp opt-in records and webhooks. Do not expose the Flask development server publicly. Keep .env private and never upload it to GitHub.

LIVE BUS GPS TRACKING
1. Admin must first create a bus route.
2. Admin -> Create account -> choose Driver -> assign that driver's bus route.
3. Driver signs in on a GPS-enabled phone using the project HTTPS website.
4. Driver taps START MAPPING and allows location access. The browser sends GPS updates every 5 seconds.
5. Driver taps STOP to stop sharing. Admin, Faculty and Student dashboards show active buses on the map and refresh every 5 seconds.

IMPORTANT GPS REQUIREMENTS
- Browser GPS works on HTTPS websites (or localhost for development). For phones on mobile data, deploy the Flask app behind HTTPS.
- Driver must allow location permission, keep the browser open, and avoid battery restrictions while tracking.
- GPS accuracy and updates depend on phone signal, browser and device settings.
- The map uses Leaflet and OpenStreetMap tiles, so internet access is needed to load the map.
- Only signed-in Admin, Faculty and Student accounts can view the live bus map. Only the assigned Driver account can send that bus's location.
