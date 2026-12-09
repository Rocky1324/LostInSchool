# LostinSchools — Collège Catts Pressoir

Plateforme web **mobile-first (PWA)** multi-pages et temps réel pour gérer les objets perdus et trouvés du Collège Catts Pressoir.

## Fonctionnalités

- **Catalogue public (`/`)** : recherche instantanée, filtres par catégorie/zone/statut, pagination et actualisation en direct (SSE `/api/events`).
- **Fiche objet & Réquisition (`/objet/{id}`)** : photo, carte interactive du collège, réquisition en ligne générant un code de retrait (`CCP-XXXX`) avec enregistrement dans l'Espace Admin et notification vers `hadassavolcimus@gmail.com`.
- **Espace Admin (`/admin` et `/admin/ajouter`)** : protégé par code PIN ; seul l'administrateur publie les photos d'objets retrouvés, consulte les messages de réquisition et valide la remise.
- **Production-ready** : PostgreSQL poolé (`DATABASE_URL`), stockage cloud CDN optionnel (Supabase Storage), compression d'images sur mobile, Docker, Render Blueprint et GitHub Actions CI.

---

## Lancement en local

```powershell
cd C:\Users\khysh\Downloads\projects\plat_formne
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Ou via le script fourni :

```powershell
.\plat_formne\run.ps1
```

Puis ouvrez `http://127.0.0.1:8000`.

---

## Publier sur GitHub

Créez un dépôt vide sur GitHub (ex. `lostinschools`), puis exécutez dans `plat_formne` :

```powershell
git add .
git commit -m "Initial commit - LostinSchools"
git branch -M main
git remote add origin https://github.com/<votre-utilisateur>/lostinschools.git
git push -u origin main
```

---

## Déployer depuis GitHub (ex. Render + Supabase)

1. Connectez votre dépôt GitHub sur **Render** (le fichier `render.yaml` et le `Procfile` sont déjà prêts) ou utilisez le `Dockerfile`.
2. Configurez les variables d'environnement sur votre hébergeur (voir `.env.example`) :
   - `CATTS_ADMIN_PIN` : code PIN administrateur (changez la valeur par défaut avant la mise en ligne)
   - `CATTS_SESSION_SECRET` : clé secrète aléatoire pour les sessions admin
   - `DATABASE_URL` : URL PostgreSQL (ex. Supabase / Neon)
   - `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_STORAGE_BUCKET` : stockage cloud des photos
   - `CATTS_NOTIFY_EMAIL` : `hadassavolcimus@gmail.com`
   - `CATTS_SMTP_USER` & `CATTS_SMTP_PASSWORD` : mot de passe d'application Gmail pour l'envoi automatique d'e-mails

---

## Tests automatisés

```powershell
python -m unittest discover -s tests -v
```
