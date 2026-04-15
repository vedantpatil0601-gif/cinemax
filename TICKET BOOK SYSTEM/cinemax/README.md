# 🍿 Cinemax Full-Stack Booking System

An enterprise-grade cinema ticket booking application structured identically to platforms like **BookMyShow**. Constructed utilizing mathematical natively-controlled Python **Doubly Linked-Lists** structurally manipulating high concurrency seating scaling, secured strict **JWT Session Tokens**, automated **SMTP Mail Dispatching**, and physically integrated **Stripe Elements API portals** seamlessly wrapping the backend infrastructures.

## 🚀 Running On Any Device / External IDEs

If you just brought this payload to a completely brand new device locally, strictly follow the steps defined below ensuring all dependent architectures spawn successfully!

### Step 1: Initialize Virtual Environment
You naturally want to construct a uniquely separated bubble strictly isolating dependencies on new devices.

**Windows Users:**
```powershell
cd "c:\project\TICKET BOOK SYSTEM\cinemax\backend"
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

**Mac/Linux Users:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Step 2: Live APIs OR Simulation Mode (Optional)
This ecosystem defaults automatically to extremely robust mock simulations bypassing actual credit card requirements alongside physically dropping beautifully formulated mock HTTP receipt `.html` outputs dynamically tracking directly inside `/frontend/emails/`. 

To push the App dynamically live routing through actual internets, open `backend/config.py` and insert your actual Developer `STRIPE_SECRET_KEY` and Google Server Mail Integrations explicitly overriding the bypass string architectures!

---

### Step 3: Igniting Backend
```powershell
cd "c:\project\TICKET BOOK SYSTEM\cinemax\backend"
uvicorn app:app --reload
```
*Wait until it outputs "Application Startup Complete" meaning the SQLite Database instantiated dynamically mapping and seeding movies!*

### Step 4: Igniting Frontend Portals
Open a securely separate entirely *new terminal shell*, and launch the Client components locally mapping to port 3000!

```powershell
cd "c:\project\TICKET BOOK SYSTEM\cinemax\frontend"
python -m http.server 3000
```

Simply hit up exactly `http://localhost:3000` via your standard Chrome/Edge browser to deploy into the cinematic interface! 
*(To jump dynamically into administrator dashboards manipulating the architectures hit `http://localhost:3000/admin.html`!)*
