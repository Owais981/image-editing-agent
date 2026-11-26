# Image Editing Agent

Marketing posts ke liye: template (PNG/JPG/PDF/PPTX) import karein, photo aur text dein, post tayyar.

## Backend
    cd backend
    python -m venv venv
    .\venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python -m playwright install chromium
    python manage.py migrate
    python manage.py seed_templates
    python manage.py runserver 8010

## Frontend
    cd frontend
    npm install
    npm run dev

Fonts `backend/assets/fonts` mein hain (Poppins, Playfair, Allura).
