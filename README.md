# LostinSchools — Collège Catts Pressoir

> **Plateforme numérique de gestion des objets perdus et trouvés pour le Collège Catts Pressoir.**

---

## Le problème résolu

Auparavant, lorsqu'un élève perdait un objet au collège (gourde, uniforme, calculatrice, lunettes, trousse…), l'objet était rangé dans un dépôt physique et l'élève devait s'y rendre pour chercher manuellement sans savoir si son bien s'y trouvait ni où il avait été retrouvé.

**LostinSchools** remplace ce fonctionnement par une plateforme web claire, rapide et accessible depuis n'importe quel téléphone ou ordinateur :
1. **L'administration** photographie chaque objet trouvé, indique la zone exacte sur le plan du collège et précise le point de conservation (*Dépôt principal*, *Secrétariat*, *Vie Scolaire*…).
2. **Les élèves et parents** parcourent le catalogue en ligne, filtrent par catégorie ou zone, puis soumettent une **réquisition** avec un justificatif.
3. Un **code de retrait unique (`CCP-XXXX`)** est généré, le message apparaît instantanément dans l'espace d'administration et une notification est transmise vers **`hadassavolcimus@gmail.com`**.

---

## Fonctionnalités principales

### Côté Élèves & Parents
- **Catalogue filtrable (`/`)** : recherche par mots-clés, filtres par catégorie, zone du collège et statut (*Disponible au dépôt*, *Réquisitionné*, *Restitué*), avec chargement progressif.
- **Fiche détaillée (`/objet/{id}`)** : photo de l'objet, lieu de conservation, repère précis sur le **plan schématique du Collège Catts Pressoir** et formulaire de réquisition.
- **Signalement direct par e-mail** : lien rapide vers `hadassavolcimus@gmail.com` si l'objet recherché n'est pas encore publié.

### Côté Administration (`/admin` & `/admin/ajouter`)
- **Accès sécurisé par code PIN** (jeton signé HMAC avec expiration).
- **Publication réservée à l'admin (`/admin/ajouter`)** : prise/import de photo avec **compression automatique dans le navigateur**, choix de l'emplacement en un clic sur la carte du campus, lieu de dépôt et **détail secret de vérification** (masqué au public).
- **Gestion des réquisitions (`/admin`)** : consultation en direct des messages des demandeurs, comparaison avec le détail secret, validation ou refus de retrait, et confirmation de remise.
- **Mises à jour en temps réel** via Server-Sent Events (`/api/events`).

---

## Architecture technique

| Couche | Technologies |
| :--- | :--- |
| **Backend** | Python · FastAPI · Uvicorn · Pydantic |
| **Frontend** | HTML5 · CSS3 · JavaScript modulaire · PWA (`manifest.json`) |
| **Base de données** | PostgreSQL avec pool de connexions (`DATABASE_URL`) ou SQLite en mode WAL en local |
| **Stockage photos** | Supabase Storage CDN (`SUPABASE_*`) ou stockage local (`app/static/uploads/`) |
| **E-mails** | SMTP Gmail en arrière-plan (`CATTS_SMTP_*`) avec repli `mailto:` pré-rempli |
| **Déploiement & CI** | Docker · Render (`render.yaml`) · Procfile · GitHub Actions |

### Structure du projet

```text
plat_formne/
├── app/
│   ├── config.py           # Chargement .env et configuration
│   ├── database.py         # Couche PostgreSQL (poolée) / SQLite (WAL) et schéma
│   ├── events.py           # Diffuseur temps réel SSE (/api/events)
│   ├── mailer.py           # Notifications e-mail SMTP et lien mailto
│   ├── main.py             # API REST FastAPI et routes multi-pages
│   ├── schemas.py          # Validation Pydantic
│   ├── storage.py          # Upload/suppression photos (Supabase Storage ou local)
│   └── static/
│       ├── index.html      # Catalogue public (/)
│       ├── item.html       # Fiche objet & réquisition (/objet/{id})
│       ├── admin.html      # Espace administrateur (/admin)
│       ├── admin_add.html  # Ajout d'objet avec photo (/admin/ajouter)
│       ├── common.js       # Utilitaires partagés, carte campus, SSE
│       ├── catalog.js      # Logique du catalogue et pagination
│       ├── item.js         # Logique fiche objet et réquisition
│       ├── admin.js        # Gestion des réquisitions et inventaire
│       ├── admin_add.js    # Compression photo, carte interactive et publication
│       ├── styles.css      # Feuille de style responsive mobile-first
│       └── manifest.json   # Manifeste PWA
├── tests/
│   └── test_app.py         # Tests unitaires et fonctionnels
├── .github/workflows/ci.yml
├── Dockerfile
├── Procfile
├── render.yaml
├── requirements.txt
└── run.ps1
```

---

## Démarrage rapide en local

### 1. Installer les dépendances

```powershell
cd plat_formne
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configurer l'environnement (optionnel en local)

Copiez `.env.example` en `.env` pour personnaliser le PIN administrateur, connecter PostgreSQL, activer Supabase Storage ou configurer l'envoi automatique d'e-mails Gmail :

```powershell
Copy-Item .env.example .env
```

Variables disponibles :

| Variable | Rôle | Défaut |
| :--- | :--- | :--- |
| `CATTS_ADMIN_PIN` | Code PIN d'accès à `/admin` et `/admin/ajouter` | `catts2026` |
| `CATTS_SESSION_SECRET` | Clé secrète de signature des sessions admin | Clé générée par processus |
| `CATTS_NOTIFY_EMAIL` | Adresse de réception des réquisitions | `hadassavolcimus@gmail.com` |
| `DATABASE_URL` | URL PostgreSQL (ex. Supabase / Neon). Vide = SQLite WAL local | — |
| `SUPABASE_URL` | URL du projet Supabase pour le stockage photo | — |
| `SUPABASE_SERVICE_KEY` | Clé service Supabase Storage | — |
| `SUPABASE_STORAGE_BUCKET` | Nom du bucket Supabase Storage | `lostinschools` |
| `CATTS_SMTP_HOST` / `PORT` | Serveur SMTP pour l'envoi automatique | `smtp.gmail.com` / `465` |
| `CATTS_SMTP_USER` / `PASSWORD` | Compte Gmail et mot de passe d'application (16 caractères) | — |

### 3. Lancer le serveur

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Ou sous Windows avec le script fourni :

```powershell
.\run.ps1
```

Accédez ensuite à **`http://127.0.0.1:8000`**.

---

## Déploiement (GitHub & Hébergement)

### Publier sur GitHub

```powershell
git add .
git commit -m "Initial commit - LostinSchools"
git remote add origin https://github.com/<votre-utilisateur>/lostinschools.git
git push -u origin main
```

### Déployer sur Render / Docker

- **Render** : importez le dépôt GitHub, `render.yaml` configure automatiquement le build, la commande de démarrage et le healthcheck `/health`. Renseignez les variables d'environnement dans le tableau de bord Render.
- **Docker** :
  ```bash
  docker build -t lostinschools .
  docker run -p 8000:8000 --env-file .env lostinschools
  ```

---

## Tests

```powershell
python -m unittest discover -s tests -v
```

Les tests sont également exécutés automatiquement à chaque `push` ou `pull_request` via [ci.yml](.github/workflows/ci.yml).
