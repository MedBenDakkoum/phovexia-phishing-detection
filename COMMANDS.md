# Commandes récurrentes

Fichier local, ignoré par Git. Une commande par bloc, une phrase par commande.

## Démo — ÉTAT ACTUEL : CASSÉ

> **Ne pas lancer `demo_setup` aujourd'hui.** `scans/management/commands/load_demo_samples.py` importe encore `_BASE_KEYS`, nom supprimé de `scans/services/inference_client.py` (remplacé par `_BASE_KEY_TO_FRIENDLY`). La commande échoue à l'import avant de créer quoi que ce soit.

Preuve de l'erreur, sans lancer la démo :

```
cd backend
.\phishing_env\Scripts\python.exe -c "import os,django; os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings'); django.setup(); import scans.management.commands.load_demo_samples"
```

Message réel obtenu : `ImportError: cannot import name '_BASE_KEYS' from 'scans.services.inference_client'`.

La même erreur casse la collecte de `scans/test_demo_samples.py` (le test importe aussi `_BASE_KEYS`).

### Ce qu'il faudra faire une fois le bug corrigé (ne pas exécuter maintenant)

La commande devra tourner dans le worker, pas dans `web` (le volume média est en lecture seule sur `web`).

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml --profile full exec -T worker python manage.py demo_setup
```

Elle ne doit s'exécuter que si `ALLOW_DEMO_SETUP` vaut vrai dans `backend/.env`.

Elle crée trois comptes avec le mot de passe `DEMO_PASSWORD` : `demo.admin@example.org` (admin), `demo.analyst@example.org` (analyste), `demo.user@example.org` (utilisateur).

Elle active aussi le modèle d'inférence, les marques protégées et 20 scans d'exemple, sans contacter les URL d'origine.

### Tester un échantillon de phishing (après correction seulement)

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml --profile full exec -T worker python manage.py demo_setup
```

Puis ouvrir `http://127.0.0.1:8080/app` avec `demo.user@example.org` et le mot de passe `DEMO_PASSWORD`.

L'historique doit afficher les 20 échantillons avec le libellé « Échantillon du jeu de test (Phish360) ».

### Flux blocklist (après correction seulement)

Un analyste ajoute un domaine depuis `/app/blocklist` avec une raison.

Le scan suivant de ce domaine doit répondre immédiatement `phishing`, score `1.0` et `detection_source=blocklist`, sans passer par le collecteur.

Le retrait d'une entrée exige une raison (BR-12) et écrit une entrée d'audit.

### Règle marque pour google.com (après correction seulement)

La page d'accueil officielle `https://google.com/` devient `legitimate` avec `detection_source=brand_policy` et le drapeau `OFFICIAL_BRAND_HOMEPAGE`, même si le modèle seul dit `phishing`.

Un lien profond sur le domaine officiel (par exemple `https://google.com/...`) n'est jamais rendu légitime automatiquement : si le modèle dit `phishing` ou `uncertain`, le scan part en revue.

## Vérifications de base

```
cd backend
.\phishing_env\Scripts\python.exe -m ruff check .
```

```
cd backend
$env:DB_ENGINE='sqlite'; .\phishing_env\Scripts\python.exe -m pytest -q --ignore=scans/test_demo_samples.py
```

```
cd frontend
npm run build
```

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml --profile full config --services
```

Ne jamais utiliser `docker compose down -v` : cela détruit les volumes de la base et des médias.

## n8n (automatisation des workflows)

Éditeur : `http://127.0.0.1:5678` — compte owner créé à la première ouverture, aucun basic-auth.

Image épinglée : `docker.n8n.io/n8nio/n8n:2.46.6` (profil `full`, réseau `automation_net` uniquement).

Démarrer ou recréer n8n avec `web` et `worker` (nécessaire pour qu'ils rejoignent `automation_net`) :

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml --profile full up -d --no-deps web worker n8n
```

Suivre les logs :

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml logs -f --tail=100 n8n
```

Vérifier la santé de n8n depuis le conteneur :

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml exec -T n8n node -e "fetch('http://127.0.0.1:5678/healthz').then(r=>console.log(r.status))"
```

Exporter un workflow depuis l'éditeur vers `n8n/workflows/` (JSON), puis vérifier :

```
Get-ChildItem ..\n8n\workflows
```

Sauvegarder le volume `n8n_data` sans le supprimer :

```
cd backend
docker run --rm -v backend_n8n_data:/data -v "${PWD}:/backup" alpine tar czf /backup/n8n_data_backup.tar.gz -C /data .
```

Restaurer cette sauvegarde :

```
cd backend
docker run --rm -v backend_n8n_data:/data -v "${PWD}:/backup" alpine tar xzf /backup/n8n_data_backup.tar.gz -C /data
```

Isolement vérifié : n8n joint `web:8000` ; `db`, `redis`, `inference` et `collector` sont injoignables depuis n8n ; n8n est injoignable depuis `collector` et `inference`. Ne jamais lancer `docker compose down -v`.

Événements sortants vers n8n (image reconstruite car le code est copié dedans) :

```
cd backend
docker compose build web
docker compose up -d --force-recreate worker
docker compose exec -T worker python manage.py send_test_event test.event
docker compose logs --since 2m worker | Select-String 'integration\.'
docker compose exec -T worker python manage.py shell -c "from audit.models import AuditLog; print(AuditLog.objects.filter(action='integration.delivery_failed').values_list('metadata', flat=True).last())"
```

## Mailpit (boîte mail locale, profil `full`)

Image épinglée : `axllent/mailpit:v1.33.0` (dernière stable, publiée le 31/10/2026). Réseau `automation_net` uniquement (avec `n8n`, `web`, `worker`) ; le SMTP `1025` n'est jamais publié, seule l'UI/API écoute sur `127.0.0.1:8025`.

Démarrer Mailpit et recréer `web` + `worker` (ils lisent `.env` à leur création ; aucun volume supprimé) :

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml --profile full up -d --no-deps mailpit web worker
```

Activer l'envoi vers Mailpit dans `.env` (le défaut reste le backend console) :

```
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=mailpit
EMAIL_PORT=1025
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
EMAIL_USE_TLS=False
```

Ouvrir la boîte :

```
Start-Process http://127.0.0.1:8025
```

Lister les messages via l'API v1 :

```
Invoke-RestMethod http://127.0.0.1:8025/api/v1/messages | ConvertTo-Json -Depth 6
```

Vider la boîte (tous les messages) :

```
Invoke-RestMethod -Method Delete http://127.0.0.1:8025/api/v1/messages
```

Envoyer un mail de test depuis le worker (utilise la config email du backend) :

```
cd backend
docker compose exec -T worker python manage.py shell -c "from django.core.mail import send_mail; send_mail('Test Mailpit', 'Message de test', 'noreply@phishing-detector.local', ['test@example.org'])"
```

Isolement vérifié : `n8n` joint `mailpit:1025` (SMTP, sans TLS ni auth) ; `db`, `redis`, `inference` et `collector` ne résolvent pas `mailpit` (DNS_FAIL / TCP_BLOCKED). Ne jamais lancer `docker compose down -v`.

## DAST (OWASP ZAP baseline)

Scan passif de l'application en cours d'execution (stack Docker deja lancee), rapports dans `docs/evidence/dast_zap_baseline.*` :

```
cd backend
.\deploy\security\zap-baseline.ps1
```

Equivalent Linux/CI :

```
cd backend
sh deploy/security/zap-baseline.sh
```

Codes de sortie ZAP : `0` = aucun probleme, `2` = avertissements seulement, `1` = echec a corriger.

## Déploiement depuis Docker Hub

Renseigner `DOCKERHUB_USERNAME` (et éventuellement `IMAGE_TAG`) dans `backend/.env` avant toute commande de cette section.

Télécharger les quatre images publiées (backend, collector, inference, frontend) sans rien construire :

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml -f docker-compose.release.yml --profile full pull
```

Démarrer la pile depuis les images téléchargées (liste explicite, pour ne pas lancer les suites de test CI) :

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml -f docker-compose.release.yml --profile full up -d db redis migrate web worker beat nginx inference collector
```

Lancer le smoke test de déploiement contre l'entrée publique nginx :

```
cd ..
python .\deploy\smoke_test.py http://127.0.0.1:8080
```

Mettre à jour vers un nouveau tag (télécharger les images du tag) :

```
cd backend
$env:IMAGE_TAG='v1.2.3'; docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml -f docker-compose.release.yml --profile full pull
```

Recréer les services applicatifs avec le nouveau tag :

```
cd backend
$env:IMAGE_TAG='v1.2.3'; docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml -f docker-compose.release.yml --profile full up -d db redis migrate web worker beat nginx inference collector
```

Arrêter la pile sans supprimer les volumes (ne jamais utiliser `down -v`) :

```
cd backend
docker compose -f docker-compose.yml -f ..\collector\docker-compose.collector.yml -f docker-compose.release.yml --profile full stop
```

En CI sans bundle de modèle, accepter explicitement le modèle mock :

```
cd ..
$env:SMOKE_EXPECT_MOCK='1'; python .\deploy\smoke_test.py http://127.0.0.1:8080
```
