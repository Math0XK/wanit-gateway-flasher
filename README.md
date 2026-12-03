# Wanit Gateway Flasher

![Platform](https://img.shields.io/badge/platform-Windows-blue)
![License](https://img.shields.io/badge/license-GPL--3.0--or--later-green)

Utilitaire Windows pour flasher le firmware du **Wanit Gateway** (ESP32-C6) avec le module de flash USB vers Segger fourni par Wanit, à partir des binaires publiés sur [wanit-gateway-releases](https://github.com/Math0XK/wanit-gateway-releases/releases). Il s'adresse aux intégrateurs et au dépannage : aucune installation, aucune ligne de commande.

## Télécharger

**[⬇ Télécharger WanitGatewayFlasher.exe](https://github.com/Math0XK/wanit-gateway-flasher/releases/latest/download/WanitGatewayFlasher.exe)** (Windows 10 et 11, 64 bits)

Ce lien pointe toujours vers la dernière version. Guide d'installation imprimable : [Guide-Wanit-Gateway-Flasher.pdf](docs/Guide-Wanit-Gateway-Flasher.pdf).

## Utilisation

1. Lancez `WanitGatewayFlasher.exe`. Il n'y a rien à installer.
2. Branchez le module de flash sur le connecteur Segger du Wanit Gateway, puis sur un port USB du PC. Il est détecté et sélectionné automatiquement ; il passe seul la carte en mode flash, sans bouton à manipuler.
3. La dernière version du firmware est proposée par défaut. Vous pouvez choisir une version plus ancienne, ou un fichier `.bin` local.
4. Cliquez sur **Flasher**.

Après l'écriture, l'utilitaire relit la carte et confirme la version qui démarrera ; elle est rappelée sur l'écran de fin. L'appareil redémarre à la fin. S'il n'est pas encore provisionné, il apparaît en BLE sous le nom `Wanit SC`. Le Wi-Fi provisionné, l'UID, le nom et le token sont conservés, sauf si vous activez l'effacement complet.

### Avertissements de Windows : c'est normal

L'exécutable n'est pas signé avec un certificat de code payant. Windows et les navigateurs se méfient donc d'un programme qu'ils ne connaissent pas encore. Le fichier est publié directement sur GitHub, et son empreinte SHA-256 est affichée sur la page de chaque release. Pour vérifier un fichier téléchargé, comparez-la au résultat de cette commande PowerShell :

```powershell
Get-FileHash .\WanitGatewayFlasher.exe
```

- **Au téléchargement (Edge, Chrome)** : si le fichier est signalé comme « peu courant », ouvrez le menu **…** à côté du téléchargement, puis **Conserver** → **Afficher plus** → **Conserver quand même**.
- **Au premier lancement** (« Windows a protégé votre ordinateur ») : cliquez sur **Informations complémentaires**, vérifiez que le fichier s'appelle bien `WanitGatewayFlasher.exe`, puis **Exécuter quand même**.

Ces avertissements n'apparaissent qu'une fois : ensuite, l'utilitaire se met à jour lui-même.

### Vérifier la version installée (bouton « Lire la version installée sur l'appareil »)

Le bouton **Lire la version installée sur l'appareil**, sous le choix du port, lit la carte sans rien écrire et affiche, pour chaque emplacement de firmware, la version qu'il contient et celui qui démarre. Il est grisé tant qu'aucun appareil n'est détecté, et devient **Relire la version installée** après une lecture :

```
Installé sur l'appareil : v2.2.5 (app0)
app0 @0x10000 : v2.2.5 ← démarre
app1 @0x1F0000 : vide
```

La carte contient deux emplacements (`app0`, `app1`) : une mise à jour OTA écrit dans l'emplacement libre, puis la partition `otadata` (0xE000) désigne celui qui démarre. L'utilitaire refait le choix du bootloader ESP-IDF à partir de l'otadata et des en-têtes d'image. La version est lue dans la chaîne `fw_version` du firmware ; la version legacy est reconnue par l'empreinte de son ELF ; sinon « version inconnue » est affiché avec le début de cette empreinte.

### Ce que fait un flash par câble

L'image `-full.bin` couvre de 0x0 à la fin d'`app0` : bootloader, table de partitions, NVS, otadata et `app0`. Elle ne couvre pas `app1`.

**NVS conservée (v1.0.9).** Dans l'image, la partition NVS (0x9000, 20 Ko) ne contient que des 0xFF. Jusqu'à la v1.0.8, l'image était écrite d'un bloc : la NVS de l'appareil était donc effacée à chaque flash, et avec elle les réglages qui y sont stockés (Wi-Fi, UID, nom, token). Depuis la v1.0.9, une NVS vide dans l'image est sautée à l'écriture et celle de l'appareil reste intacte. Si une image fournit un contenu NVS, il est écrit et remplace celui de l'appareil (le journal le signale). Avec **Effacer toute la flash**, tout est effacé puis écrit, comme avant.

**Ancien firmware OTA.** Un firmware installé auparavant par OTA restait donc intact dans `app1` et pouvait redémarrer (otadata qui le désigne, rollback, repli du bootloader) alors que l'utilitaire affichait la version qu'il venait d'écrire. Depuis la v1.0.8, après l'écriture :

1. le premier secteur de chaque emplacement non couvert par l'image (`app1`) est effacé : l'ancien firmware ne peut plus démarrer ;
2. l'otadata est réécrite pour désigner l'emplacement flashé, avec l'état `VALID`, quelle que soit l'otadata contenue dans l'image ;
3. la carte est relue : si l'emplacement qui démarrerait n'est pas celui qui vient d'être écrit, ou n'a pas la version attendue, le flash est signalé en échec.

Conséquence : après un flash par câble, aucun retour automatique vers la version OTA précédente n'est possible.

### Options avancées (roue crantée)

| Option | Effet |
|---|---|
| Variante debug | Flashe `-full-debug.bin` (logs verbeux). Expose des informations sensibles sur l'UART : pas pour la production. |
| Version legacy (retour en arrière) | Installe l'ancien firmware Bluetooth seul, à la place d'une release GitHub (voir ci-dessous). Désactive le choix de version et la variante debug. |
| Effacer toute la flash | Efface toute la mémoire avant d'écrire : Wi-Fi, UID, nom et token sont perdus. |
| Vitesse de transfert | 921600 bauds par défaut. Baissez-la si le flash échoue en cours d'écriture (rallonge USB, hub). |

### Revenir à la version legacy (Bluetooth uniquement)

Pour un retour en arrière, activez **Version legacy (retour en arrière)** dans les options avancées (roue crantée) : l'utilitaire installe alors l'ancien firmware Bluetooth seul à la place de la version choisie. Cette version ne recevra plus de mise à jour : son binaire est **embarqué dans l'exécutable** (`wanit_flasher/assets/legacy/`), donc disponible hors ligne et sans publication de release.

- Elle n'a ni Wi-Fi, ni serveur HTTP, ni mise à jour OTA : une confirmation est demandée avant le flash.
- Elle s'installe par câble comme n'importe quelle version, et annonce le nom Bluetooth `Wanit SC`.
- Pour revenir à la version actuelle, reflashez-la par câble : une version legacy ne peut pas la recevoir par OTA.
- La zone de stockage (NVS) est au même emplacement que dans le firmware actuel et n'est pas effacée par le flash, sauf avec l'option d'effacement complet. Le Wi-Fi enregistré n'est toutefois conservé que si le firmware legacy relit les mêmes données (non vérifié).
- Le binaire est vérifié par son empreinte SHA-256 figée dans le code avant chaque flash.

### Sécurités intégrées

- Seules les releases contenant une image complète (`-full.bin`, v1.2.0 et suivantes) sont proposées.
- Chaque binaire téléchargé est vérifié par son empreinte SHA-256 provenant d'un manifeste signé, et non par l'empreinte publiée dans la même release GitHub.
- Les releases firmware et les mises à jour de l'application doivent inclure `release-manifest.json` et `release-manifest.sig`. Elles utilisent des clés de publication dédiées, différentes des clés OTA du Gateway.
- Un fichier local est contrôlé avant le flash : en-tête ESP, identifiant de puce, taille et table de partitions avec adresses et recouvrements vérifiés. Ces contrôles valident le format, pas l'origine ni l'innocuité du firmware ; utilisez uniquement un fichier provenant d'une source de confiance. Les images OTA (`-ota.bin`) sont refusées.
- Le flash s'arrête avant toute écriture si la puce détectée n'est pas un ESP32-C6.
- La NVS de l'appareil (Wi-Fi, UID, nom, token) n'est pas réécrite quand l'image la laisse vide.
- Après l'écriture, l'ancien emplacement OTA est neutralisé, l'otadata désigne l'emplacement flashé et la version qui démarrera est vérifiée (voir « Ce que fait un flash par câble »).

### Sans connexion Internet

- Les versions déjà flashées une fois restent en cache (`%LOCALAPPDATA%\WanitGatewayFlasher`) et sont proposées hors ligne.
- Sans cache, l'onglet **Fichier local** permet de flasher un `.bin` récupéré par ailleurs.

### Limite de requêtes GitHub

Sans authentification, l'API GitHub accepte 60 requêtes par heure et par adresse IP publique. Tous les PC qui sortent par la même box, le même proxy ou le même VPN se partagent ce quota. Quand il est épuisé, l'utilitaire affiche « Limite de requêtes GitHub atteinte… (réessayez après HH:MM) » et inscrit l'erreur dans le journal. La dernière liste de versions connue reste proposée, avec la mention « liste en cache (limite GitHub) », car les fichiers se téléchargent hors de l'API et restent accessibles.

Pour économiser ce quota, les appels à l'API sont conditionnels (ETag) : tant que rien n'a changé, GitHub répond 304, ce qui ne compte pas dans la limite.

### Mises à jour de l'utilitaire

Au démarrage, l'utilitaire vérifie s'il existe une version plus récente. Une bannière propose alors de se mettre à jour : un clic télécharge la nouvelle version, vérifie son empreinte, remplace l'exécutable et le relance. Rien ne se fait sans votre accord, et jamais pendant un flash.

### En cas d'échec

Le message d'erreur indique quoi faire. Le cas le plus courant : le connecteur du module est mal enfoncé ou à l'envers sur le connecteur Segger de la carte. Rebranchez-le et relancez. Si aucun port n'apparaît au premier branchement, laissez à Windows le temps d'installer le pilote FTDI, ou installez le pilote « VCP » depuis ftdichip.com. Le journal détaillé (bouton **Journal**, puis **Copier**) est utile pour le support.

## Développement

Prérequis : Python 3.13 ou plus récent.

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements.txt
```

```powershell
python -m wanit_flasher
```

L'application se lance comme un module (`python -m wanit_flasher`), pas via `python wanit_flasher\app.py`, qui utilise des imports relatifs. Si PowerShell refuse `Activate.ps1`, appelez directement `.\.venv\Scripts\python.exe -m wanit_flasher`.

### Tests

```powershell
python -m unittest discover -s tests -t .
```

Ils couvrent la lecture de la flash (`partitions.py` : table, otadata, choix du slot de démarrage), la validation d'une image et le plan d'écriture qui préserve la NVS (`flasher.py`), ainsi que le téléchargement vérifié et le manifeste signé (`github.py`), sur des images synthétiques et sans réseau ni matériel. Ils tournent sur GitHub Actions à chaque push et pull request (`.github/workflows/tests.yml`), et avant chaque construction de release.

### Simuler un appareil sans matériel

`tools/simulate_device.py` lance la vraie interface avec un ESP32-C6 virtuel, dans l'état d'un banc provisionné puis mis à jour par OTA : `app0` contient la dernière release, `app1` une copie dont la version est remplacée par `v2.0.0`, l'otadata désigne `app1` et la NVS contient des réglages fictifs. Le journal indique à chaque redémarrage si ces réglages ont survécu. Au premier redémarrage après un flash, le firmware simulé déclenche un rollback (pire cas). Seuls le port série et esptool sont simulés : l'image est la vraie release, téléchargée et vérifiée.

```powershell
python tools\simulate_device.py --auto
```

| Option | Effet |
|---|---|
| `--auto` | Enchaîne seul Lecture de la version → Flasher → Lecture. Sans cette option, l'interface se pilote à la main. |
| `--sans-correctif` | Désactive la neutralisation d'`app1`, la réécriture de l'otadata et la conservation de la NVS, pour reproduire l'ancien comportement. |
| `--sans-rollback` | Le firmware simulé ne déclenche pas de rollback. |
| `--captures DOSSIER` | Avec `--auto`, écrit les captures d'écran du guide (port COM5, échelle 1,3) et ajoute un cas d'erreur. |

Pour régénérer les captures du guide, puis le PDF :

```powershell
python tools\simulate_device.py --auto --sans-rollback --captures docs\guide\img
```

```powershell
python tools\build_guide.py
```

La capture `update.png` (bannière de mise à jour) n'est pas produite par le simulateur.

| Fichier | Rôle |
|---|---|
| `wanit_flasher/app.py` | Interface (CustomTkinter) |
| `wanit_flasher/flasher.py` | Validation des images, flash via l'API esptool (NVS conservée), neutralisation d'`app1`, otadata et vérification |
| `wanit_flasher/partitions.py` | Lecture de la table de partitions, de l'otadata et de la version de chaque emplacement |
| `wanit_flasher/github.py` | Releases GitHub, téléchargement vérifié, cache |
| `wanit_flasher/updater.py` | Auto-mise à jour de l'exécutable |
| `wanit_flasher/ports.py` | Détection des ports série |
| `wanit_flasher/theme.py` | Couleurs de la charte Wanit |
| `tools/make_assets.py` | Génère icône et logos depuis `assets/brand/wanit-logo.jpg` |
| `tools/build.py` | Construit `dist/WanitGatewayFlasher.exe` |
| `tools/build_guide.py` | Génère le guide PDF depuis `docs/guide/guide.html` |
| `tools/simulate_device.py` | Interface avec un ESP32-C6 simulé, et captures du guide |

### Construire l'exécutable

La CI installe les dépendances depuis `requirements-build.lock`, qui fige toutes les versions (y compris indirectes) avec leurs empreintes :

```bash
pip install --require-hashes --no-deps -r requirements-build.lock
```

```bash
python tools/build.py
```

Après toute modification de `requirements.txt` ou de `requirements-build.in`, régénérez le fichier verrouillé :

```bash
uv pip compile requirements-build.in --python-version 3.13 --python-platform x86_64-pc-windows-msvc --generate-hashes --no-header -o requirements-build.lock
```

### Publier une version

1. Incrémentez `__version__` dans `wanit_flasher/__init__.py` et committez.
2. Créez et poussez le tag correspondant :

```bash
git tag v1.0.1
```

```bash
git push origin v1.0.1
```

Le workflow GitHub Actions construit l'exe sans droit d'écriture, puis publie depuis un job distinct doté de `contents: write`. Configurez l'environnement GitHub `release` avec des approbateurs requis et protégez les tags `v*` contre les modifications et suppressions. Les utilisateurs se voient proposer la mise à jour à leur prochain lancement, et le lien de téléchargement pointe automatiquement vers la nouvelle version.

#### Signer et protéger une release

Les clés publiques sont committées dans le flasher : `app_release_public_key.pem` vérifie les mises à jour de l'application et `firmware_release_public_key.pem` vérifie les manifestes des releases firmware. La seconde est également copiée dans `wanit-gateway/release_manifest_public_key.pem` pour que le workflow vérifie la signature avant publication. Les clés privées de signature sont distinctes des clés OTA du Gateway et ne doivent jamais être committées.

Dans les paramètres GitHub de **wanit-gateway-flasher**, ouvrez **Settings → Environments → release** et ajoutez les secrets `APP_RELEASE_PRIVATE_KEY` (contenu PEM complet de `app_release_private_key.pem`) et `APP_RELEASE_KEY_PASSPHRASE` (phrase utilisée pour chiffrer cette clé). Dans **wanit-gateway**, créez également l'environnement `release` et ajoutez `RELEASE_MANIFEST_PRIVATE_KEY` (contenu PEM complet de `firmware_release_private_key.pem`) et `RELEASE_MANIFEST_KEY_PASSPHRASE`. Ajoutez un approbateur requis à chaque environnement. Le workflow firmware continue d'utiliser ses secrets de publication existants (`PUBLIC_REPO`, `PUBLIC_REPO_TOKEN`) et `OTA_PRIVATE_KEY` pour leur fonction respective.

Sur les deux dépôts qui publient, ouvrez **Settings → Rules → Rulesets** et créez une règle de tags `v*` qui interdit leur mise à jour et leur suppression. Après configuration, les workflows signent les manifestes dans GitHub Actions et publient la signature avec les fichiers de release. Si la clé privée et la clé publique ne correspondent pas, la vérification du workflow arrête la publication.

Si le build ne s'est pas lancé, ou pour reconstruire une release existante : onglet *Actions* → *Release* → *Run workflow*, en indiquant le tag (par exemple `v1.0.1`). Le tag doit déjà exister sur GitHub et correspondre à `__version__`.

### Guide PDF

Le guide `docs/Guide-Wanit-Gateway-Flasher.pdf` est généré à partir de `docs/guide/guide.html` (Windows, Microsoft Edge requis) :

```bash
python tools/build_guide.py
```

### Page de téléchargement

La page `docs/index.html` est servie par GitHub Pages (*Settings* → *Pages* → *Deploy from a branch* → `main`, dossier `/docs`). Elle n'a pas besoin d'être modifiée à chaque version : le bouton utilise le lien « dernière version » et le numéro de version est lu depuis l'API GitHub.

## Licence

Ce programme est distribué sous licence **GNU GPL v3 ou ultérieure** (voir [`LICENSE`](LICENSE)). Ce choix découle d'esptool (GPL v2 ou ultérieure), qui est intégré à l'exécutable. Les licences des autres composants sont listées dans [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

Le nom et le logo **Wanit** sont la propriété de Wanit et ne sont pas couverts par cette licence. Le firmware flashé est distribué séparément, selon les termes de [son propre dépôt](https://github.com/Math0XK/wanit-gateway-releases).
