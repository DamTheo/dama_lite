# DAMA‑Lite • Console 0.3.6-duree.1

## Durée par acquisition

Chaque préparation propose 8 h par défaut. Les grands boutons − et + changent la durée d’une heure. La valeur minimale est 1 h et la limite de saisie est 9999 h. Le choix est enregistré dans SQLite pour chaque acquisition, plaques et kits compris. Le compte à rebours, le pourcentage et l’arrêt automatique utilisent cette valeur. Les acquisitions antérieures conservent 8 h après la migration additive. Une nouvelle préparation réinitialise le sélecteur.

`build_duration.py` vérifie les empreintes des fichiers 0.3.5-tactile.1 avant la construction du paquet APPLICATION signé. `test_duration.py` vérifie la migration, la persistance, les entrées invalides et les échéances. `kiosk-test.cjs --idle --category --review --duration` vérifie les quatre parcours et les valeurs envoyées au serveur.

## Utilisation tactile

Balayer horizontalement la grille, la liste ou la barre inférieure pour passer entre Caméras, Analyses et Historique. Balayer verticalement pour lire la suite d’une liste. Un geste commencé sur un bouton ne déclenche pas son action au relâchement. Le défilement natif au doigt reste disponible, ainsi que le glissement sur une dalle USB qui émule une souris.

Le type d’échantillon et les six composantes RVB et Lab se choisissent par appui ou par balayage horizontal. L’écran bloque la sélection de texte et le menu contextuel hors des champs éditables. Les curseurs et les poignées de cadrage conservent leurs gestes.

Les libellés de la grille correspondent au plan des puits. Le résumé affiche « ID provisoire » pendant le cycle. Si le rafraîchissement échoue ou si l’identifiant reçu diffère de celui demandé, la console masque les anciennes données et retente automatiquement la lecture. Cette version ne change aucun calcul ni aucune donnée enregistrée.

![Vue de démonstration de la console tactile à 800 × 480](images/tactile.png)

## Livraison de l’interface

La construction vérifie les empreintes des quatre ressources de la version 0.3.4-energie.1. L’archive contient exclusivement les ressources web. La signature et les données de l’appareil restent hors du dépôt. Les essais utilisent des données fictives et interceptent toutes les requêtes.

```sh
python3 build_touch.py chemin/energie/dist work
python3 test_touch_delivery.py
cp kiosk-test.cjs test-touch.cjs test-idle.cjs work/
(cd work && node kiosk-test.cjs --idle --category --review --touch && node test-idle.cjs)
```

Le planificateur vérifie le reçu d’installation de la version précédente, son empreinte et la disponibilité de l’appareil. Il exige la veille confirmée et l’absence de travaux, d’alerte et de transfert. Il répète ces contrôles après la qualification isolée. L’agent KYROS vérifie encore l’absence d’analyse sous verrou lors de la bascule. Seul le navigateur dédié peut être relancé en veille. Si les conditions changent, l’interface devient visible au prochain rechargement. Le fichier local `touch-update/result.json` distingue installation, attente de rechargement et intervention nécessaire. L’attente expire un jour après la fenêtre de la mise à jour précédente.

Le transport des paquets binaires de maintenance utilise l’option `--flux-paquet` de l’agent. Les demandes de statut continuent à utiliser du JSON seul.

## Version précédente 0.3.4-energie.1

## Gestion de la veille

Après 15 minutes sans interaction, le visage remplace la vue courante. Une consultation simple revient à la grille au réveil. Un formulaire, les réglages, un clavier ou une confirmation gardent leur état. Le premier appui réveille l’écran sans valider le contenu masqué.

Après 4 heures d’inactivité complète, le service demande l’arrêt de la chauffe par le même propriétaire que le bouton manuel. Le visage passe en veille profonde seulement après confirmation de l’état OFF. Le rétroéclairage diminue puis s’éteint après 30 secondes. Le premier contact demande la reprise avec la consigne habituelle. L’interface montre la transition puis l’état confirmé par le contrôleur.

Une acquisition, une réservation de test, une photo en attente ou en cours, une préparation, un transfert en attente, une alerte ou une perte de liaison empêchent l’arrêt automatique. Le délai complet repart après la fin de ces situations. La lecture de statut et les animations ne comptent pas comme activité utilisateur.

La surveillance des sondes reste active pendant la veille. Le réveil réutilise le précontrôle de `HeatTestPanel.start`, sans modifier les seuils, l’hystérésis, le refroidissement, le contrôleur GPIO ou les protections indépendantes. Un refus est affiché et aucune reprise en boucle n’est effectuée. La commande manuelle OFF annule une reprise en attente. Un arrêt manuel reste respecté pendant l’utilisation, puis le cycle de veille habituel s’applique.

Le fichier local `energy-state.json` conserve uniquement l’intention de veille. Il est écrit atomiquement lors d’une transition. Au redémarrage, une veille mémorisée inhibe le démarrage du service de chauffe avant toute création du relais. Un fichier illisible inhibe également ce démarrage. Un appui ou la commande manuelle permet une nouvelle demande après les contrôles habituels. Le fichier ne contient aucune donnée d’analyse.

Le service possède le délai de 4 heures et la décision de chauffe. Le navigateur conserve seulement le délai de présentation de 15 minutes et transmet les interactions réelles. Sa présence est renouvelée toutes les 15 secondes. Une interruption de plus de 45 secondes invalide la période d’inactivité complète. Un rechargement du navigateur ne réactive jamais la chauffe à lui seul.

![Visage avant extinction du rétroéclairage, simulation 800 × 480](images/veille-4h.png)

## Construction et vérification

Le paquet APPLICATION signé met à jour les propriétaires existants. `energy.py` contient la coordination, appelée sous le verrou du service et celui de l’ordonnanceur. Les commandes matérielles restent dans `HeatTestPanel` et dans le service de chauffe existant. `build_energy.py` vérifie les empreintes des fichiers de la version 0.3.3-eco.1 puis produit les fichiers définitifs. Il n’est jamais exécuté dans le runtime. Les versions antérieures du constructeur restent disponibles dans l’historique Git.

```sh
python3 build_energy.py chemin/base-eco.1 work
python3 test_energy.py work chemin/base-eco.1
cp kiosk-test.cjs test-idle.cjs work/
(cd work && node test-idle.cjs && node kiosk-test.cjs --idle --review --category)
```

Les 19 tests passent sur Python 3.11 du Pi, avec capteurs, commandes et horloge simulés. Le test HTTP Linux est ignoré sur Windows. Les essais navigateur couvrent le retour au visage, la confirmation OFF, le premier contact, le rechargement en veille, les défauts, la commande manuelle et les écrans de saisie. Les cinq contrôles de l’agent KYROS valident le paquet, le blocage pendant une analyse simulée, le retour arrière, l’installation et la conservation des données.

Le 15 décembre 2026, cinq analyses réelles empêchaient l’activation immédiate. La commande différée utilise exclusivement l’agent KYROS installé. Elle revérifie l’identité, la signature, les fichiers de base et l’absence de travaux. L’agent effectue la sauvegarde, le contrôle final, le redémarrage et la validation avec retour arrière. Le premier démarrage de cette mise à jour est prévu en veille, chauffe OFF, conformément à la demande de l’opérateur. Le cycle thermique réel de réveil reste à vérifier après activation.

`deploy_energy.py` exécute une tentative de maintenance depuis un minuteur utilisateur temporaire. Il attend les analyses et transferts, refuse une autre version préparée et vérifie le nouveau statut après démarrage. Une erreur de transport est réessayée. Une incompatibilité ou l’échec du contrôle de démarrage arrête la tentative. La fenêtre est limitée à sept jours. Le minuteur se désactive à la fin et conserve son résultat dans le répertoire privé de déploiement. Aucune clé de signature ne quitte PC01.

Le constructeur produit aussi `job.json`. Après signature et qualification par KYROS, placer `release.zip`, `manifest.json`, `job.json` et `deploy_energy.py` dans le répertoire privé `~/.local/state/dama-lite/energy-update`. Les fichiers restent en mode 0600. Installer les deux unités `dml-energy-update.service` et `dml-energy-update.timer` dans `~/.config/systemd/user`, vérifier les unités avec `systemd-analyze --user verify`, puis exécuter `systemctl --user daemon-reload` et `systemctl --user enable --now dml-energy-update.timer`. Une première exécution avec `deploy_energy.py REPERTOIRE --check` vérifie le paquet et l’état sans l’installer.

Pour suspendre l’activation différée, arrêter `dml-energy-update.timer` et son service utilisateur. Une mise à jour déjà armée reste gérée par l’agent KYROS. Le retour arrière de l’application conserve les données et rétablit le comportement thermique de la version précédente.

### Rétroéclairage du kiosque

Le module Rust `dml-panel` est inchangé. Sur le Pi 4 équipé de l’écran DSI, il s’exécute dans la session Wayland. Il utilise la bibliothèque standard de Rust 1.63 et le protocole `zwlr_foreign_toplevel_manager_v1` de labwc. Il n’ouvre aucun port et ne reçoit aucune donnée de dossier.

Après deux marqueurs de veille successifs de la fenêtre Chromium active, il règle le rétroéclairage au maximum à 16 sur 255, puis à zéro après 30 secondes. Le tactile reste disponible. La disparition du marqueur, le changement de fenêtre ou dix secondes sans renouvellement restaure la luminosité précédente. Le service utilisateur restaure aussi cette valeur à l’arrêt et au démarrage. Un contrôle de fonctionnement par systemd couvre le blocage du module.

```sh
rustc --edition=2021 --test panel.rs -o panel-tests
./panel-tests
rustc --edition=2021 -C opt-level=s -C strip=symbols panel.rs -o dml-panel
```

La commande `systemctl --user disable --now dml-panel.service` désactive l’extinction du rétroéclairage. Elle conserve la gestion énergétique du service principal. L’écran noir ne suffit pas à établir l’état thermique réel.

## Première livraison de la console

Le 14 décembre 2026, l’agent KYROS a installé le paquet applicatif `0.3.0-console.1` puis le paquet d’interface `0.3.0-console.2` sur un Raspberry Pi 4. Le serveur a démarré, les huit caméras sont remontées dans KYROS Admin et le kiosque a chargé les deux ressources de la nouvelle interface. Cette livraison est une révision de maintenance. La qualification de 168 h reste ouverte.

| Accueil de l’instrument | Vue des caméras |
| --- | --- |
| ![Accueil sur le Pi](images/accueil.png) | ![Grille sur le Pi](images/cameras.png) |

Les deux captures proviennent de l’écran physique de 800 × 480. La grille a été capturée lors de la première installation. La seconde révision a modifié les animations de l’accueil.

## Correctifs de la version 0.3.1-categorie.2

L'interface conserve la hauteur de chaque ligne dans les listes défilantes. Le nom complet peut occuper plusieurs lignes, la catégorie garde sa place et le bouton de détail reste dans sa propre ligne de dossier. Après une perte de liaison, le bandeau signale que les données datent du dernier relevé. Les décomptes sont masqués jusqu'à la reprise.

La recette sur écran simulé de 800 × 480 présente 24 dossiers, dont 12 avec un nom de 110 caractères. Les 23 chevauchements et les 12 libellés de catégorie masqués constatés avant la correction ne se reproduisent plus. Le scénario vérifie aussi le défilement jusqu'au dernier bouton, l'historique et la reconnexion.

Pour le paquet d'interface seul, utiliser `python3 build_lists.py dist work` avec le répertoire `dist` de la version 0.3.1-categorie.1. Tester depuis `work` avec `node chemin/vers/kiosk-test.cjs --category --review`. Le serveur principal reste en marche lors du remplacement du paquet d'interface. Recharger le kiosque hors activité.

Deux correctifs de supervision ont un cycle d'installation distinct du paquet d'interface.

- Le service d'annonce KYROS attend la disponibilité de la couche graphique Wayland avant d'ouvrir sa fenêtre. Le complément systemd `notice-display.conf` appelle `wait-display.sh` installé sous le nom `dml-wait-display-v1.sh`. Le délai maximal est de 30 secondes. Si l'écran reste indisponible, la politique de reprise du service s'applique.
- Le relevé KYROS Admin utilise la version déclarée dans le manifeste local si le format de la version et de l'empreinte est valide. Il conserve la révision Git comme solution de repli. Il ne valide pas la signature du paquet, qui relève de l'agent de maintenance. Un défaut de synchronisation entraîne un avertissement au repos. Une file normale en cours de transfert ne suffit pas à le déclencher.

Pour reproduire le correctif de supervision, placer les deux modules d'origine dans un répertoire privé sous les noms `collector.before.ts` et `collector.before.mjs`. Exécuter `python3 collector.py work` puis `python3 test_collector.py work/probe.py`. Le script refuse les empreintes inconnues. Lors d'une mise à jour de KYROS Admin, vérifier que le code source contient toujours cette correction et que le relevé correspond à l'agent.

## Catégorie obligatoire depuis la version 0.3.1-categorie.1

Pour chaque nouveau dossier, choisir **Routine** ou **Recherche**. Le choix reste indépendant du format Plaque ou KIT. Il est réinitialisé au changement de page, de caméra, de format ou d'emplacement. Les dossiers existants restent sans catégorie. Aucun nom de dossier ne suffit à classer un enregistrement.

La requête `POST /api/tests` exige le champ `category` avec une des deux valeurs ci-dessous. Un client ancien qui omet ce champ reçoit le code HTTP 400 avant la création du dossier. Actualiser le client avant de recommencer.

| Choix | Champ API et colonne locale `category` | Champ JSON `categorie` | Champ JSON `destination` |
| --- | --- | --- | --- |
| Routine | `routine` | `routine` | `routine` |
| Recherche | `recherche` | `recherche` | `rd` |

Le fichier **categorie.json** se trouve directement dans le dossier du test, au même niveau que les photos. Le format UTF-8 version 1 ne contient aucune donnée nominative.

```json
{"schema_version":1,"categorie":"recherche","destination":"rd"}
```

Le champ technique `mode` n'indique jamais la catégorie. Le lecteur doit traiter une version inconnue, une incohérence ou une absence de fichier comme une catégorie à vérifier. La publication est asynchrone. Une nouvelle lecture peut être nécessaire après une coupure. Cette révision concerne le producteur du fichier.

SQLite enregistre la catégorie et son envoi dans une transaction unique. La ligne réservée à la séquence −5 utilise un chemin vide. Le service régénère le document depuis la base à chaque tentative. La numérotation des photos ignore les documents annexes. Une copie distante identique est acquittée, une copie différente est conservée et l'envoi reste en attente. Avant un retour à une version antérieure, contrôler que ces envois sont terminés et conserver la base à jour.

Pour reconstruire ce paquet, fournir les fichiers de la version console.2 sous `base/backend/dama_lite` et `base/ui/dist`. Le script vérifie les empreintes des neuf entrées et échoue si elles diffèrent. Employer un répertoire de sortie vide.

```sh
python3 build_category.py base work
```

Sur une copie isolée du serveur avec les modules du paquet, exécuter `python3 -m unittest test_category test_receipt`. Depuis le répertoire contenant la sortie `dist`, lancer `node chemin/vers/kiosk-test.cjs --category` avec Playwright Core et Chrome. Le scénario intercepte toutes les requêtes. Les essais ne font aucune acquisition.

## Utilisation

Un appui sur le visage d’accueil affiche la grille. Les onglets donnent accès aux analyses et à l’historique récent. Le bouton représentant un visage permet aussi de revenir à l’accueil.

La grille présente le nom et le temps écoulé de chaque dossier actif. Le point vert indique un emplacement disponible, le jaune une activité, le rose un chargement, le rouge un défaut et le gris un emplacement désactivé ou hors ligne. Les commandes et les écrans métier restent ceux de la version de référence.

## Périmètre et architecture

| Fonction | Avant | Livraison |
| --- | --- | --- |
| Accueil | Visage et caméras juxtaposés | Visage plein écran, grille tactile et onglets. Mouvements ponctuels sans animation permanente du grand conteneur. |
| Transfert | File SQLite et confirmation HTTP | Même file. Vérification du nom, du parent, de la taille, du contenu et de la version distante avant acquittement. |
| Reprise | Une nouvelle tentative pouvait réécrire le même fichier | Recherche de la copie, comparaison binaire, réutilisation si identique. Une photo différente reste en attente. Les révisions de rapports exigent la version distante attendue. |
| Démarrage | Un démarrage long pouvait laisser la page de secours à l’écran | Deux réponses valides consécutives du service local déclenchent le retour. Toute intervention sur la page de secours conserve le contrôle manuel. |
| Suivi | État ponctuel | Échantillon de disponibilité, mémoire du serveur, température CPU et identifiant d’exécution toutes les minutes. |

`receipt.rs` compare le flux local à une relecture distante par blocs de 64 Kio. Le processus Rust ne reçoit aucun identifiant réseau. Le serveur Python existant possède toujours le jeton et la file. Il ne valide le transfert qu’après la comparaison et la vérification de la version distante. Une erreur laisse le fichier local dans la file. La relecture représente un téléchargement supplémentaire de la taille de chaque fichier vérifié. Aucun gain de débit réseau n’est revendiqué.

`observe.rs` fonctionne avec un minuteur utilisateur et ne commande aucun service. Un changement d’exécution, une réponse de santé invalide, une horloge qui recule ou un intervalle supérieur à 150 secondes rompent la continuité. Le journal est local, sans nom de dossier ni information patient, avec rotation à 4 Mio. Ce suivi échantillonné ne détecte pas nécessairement une indisponibilité très brève entre deux relevés.

Le cœur applicatif, les pilotes, le planificateur et les écrans métier restent ceux de l’installation d’origine. Ce dépôt décrit le changement de maintenance. La révision Git historique de la machine diffère du paquet déployé. L’agent de maintenance et son empreinte donnent la version effective. Le registre de supervision peut encore afficher le numéro Git historique.

## Mesures au repos

Mesures sur le même Pi, sans activité ni transfert. Une fenêtre initiale de 30 s, puis trois fenêtres de 30 s par révision après stabilisation. La colonne finale indique la médiane des trois mesures. Les temps HTTP correspondent à 25 appels locaux par chemin et par fenêtre. Ils n’incluent pas le rendu tactile.

| Indicateur | Version initiale | Console 1 | Console 2 |
| --- | ---: | ---: | ---: |
| CPU global | 13,9 % | 14,1 % | 6,1 % |
| CPU Chromium, équivalent d’un cœur | 39,08 % | 37,81 % | 8,98 % |
| Somme RSS Chromium | 1 293,5 Mio | 1 249,3 Mio | 1 247,5 Mio |
| Somme RSS Python | 511,8 Mio | 384,9 Mio | 385,0 Mio |
| Médiane HTTP accueil | 2,919 ms | 2,927 ms | 2,728 ms |
| Médiane HTTP état | 5,175 ms | 5,289 ms | 4,764 ms |
| 95e centile HTTP état | 8,185 ms | 8,763 ms | 5,583 ms |

Les trois charges globales finales sont 6,1 %, 5,4 % et 6,3 %. Les mesures des processus somment la RSS et comptent certaines pages partagées plusieurs fois. L’installation initiale tournait depuis dix jours. La nouvelle avait redémarré récemment. On ne peut pas attribuer la différence de mémoire à Rust. Le principal changement entre les deux consoles concerne la fréquence des animations. Le premier démarrage avec copie de la version de secours a demandé environ 83 s jusqu’à l’état actif du service. Ce chiffre inclut l’installation et ne représente pas un démarrage ordinaire.

Les relevés bruts anonymes sont dans [mesures.json](mesures.json). `bench.py before` et `bench.py after` utilisent le même protocole. Les relevés sur la page de secours et pendant le chargement sont exclus.

## Vérifications

| Environnement | Résultat et limites |
| --- | --- |
| Pi 4 | 4 tests Rust de comparaison et 1 de continuité. 8 tests du transport avec serveur simulé et 11 tests de non-régression existants. |
| SharePoint réel | Un PNG de contrôle de 68 octets a été envoyé et relu. Deuxième envoi reconnu, un seul objet. Sur le paquet retenu, 2,42 s puis 1,78 s. Dossier temporaire retiré. |
| KYROS Admin | Agent signé, identité et état vérifiés sur le réseau de maintenance. Supervision à nouveau actualisée après redémarrage. Déploiement direct par l’agent, sans création d’une commande dans le portail. |
| KYROS clinique | 7 tests de liaison sur la copie locale du client et 8 sur la copie Admin. Relais local disponible. Le serveur distant était injoignable. Aucune validation clinique de bout en bout. |
| Mise à jour | Pour chacun des deux paquets, contrôles du paquet, blocage, restauration, installation et conservation des données réussis dans la recette isolée de l’agent. Installation réelle réussie. |
| Indisponibilité | Le garde installé a différé la demande avec trois tâches fictives, dont une longue, puis avec la file non vide. Une seule demande simulée après libération. Aucune attente réelle de 24 h. |
| Écran | Essais tactiles simulés, 8 × 3 dossiers fictifs, historique, alarmes, temporisation et rechargement. Retour du secours, ouverture de la grille et retour automatique observés sur le Pi. Cinq scénarios de reprise simulés. |

Aucun essai de charge avec 24 dossiers physiques, aucune acquisition en laboratoire et aucune comparaison de résultats biologiques pendant cette livraison. Le nombre d’IND, la couverture et les performances diagnostiques ne sont pas établis. Les seuils, la durée d’incubation, les protections thermiques et le contenu des rapports sont inchangés.

## Compilation et installation

Le projet historique sur la branche principale ne suffit pas à reconstruire l’installation. Le répertoire privé de travail doit contenir le dossier `ui/dist` et le fichier `backend/dama_lite/sharepoint.py` de la version **0.2.0-rapports.3**. Les deux assembleurs refusent une autre empreinte du code d’entrée. L’adaptation du fichier JavaScript compilé est limitée à cette version. Il faut retrouver la source complète correspondante avant de changer de base. Le dépôt ne contient aucun paquet de production, jeton, secret ou fichier de mesures patient.

Le Pi utilisait Debian 12 arm64, rustc 1.63.0, édition 2021 sans dépendance Cargo, Python 3.11.2, requests 2.28.1 et psutil 5.9.4. Le poste de construction utilisait Node 24.17.0, Python 3.12 et playwright-core 1.66.0 avec Chrome. Les versions indiquées décrivent les essais.

Depuis ce répertoire, compiler et vérifier les exécutables sur la cible ARM64.

```sh
rustc --edition 2021 --test receipt.rs -o receipt-test
./receipt-test
rustc --edition 2021 --test observe.rs -o observe-test
./observe-test
rustc --edition 2021 -C opt-level=2 -C strip=symbols receipt.rs -o dml-receipt-v1
rustc --edition 2021 -C opt-level=2 -C strip=symbols observe.rs -o dml-observe
sha256sum dml-receipt-v1
```

Conserver une sauvegarde privée et vérifiée des deux bases SQLite, de l’application, des configurations, des données en attente, des unités et des programmes de maintenance. Installer l’exécutable de vérification avant d’activer le paquet qui référence son empreinte. Les deux exécutables sont hors du format de distribution applicatif actuel. Ne pas remplacer un exécutable déjà référencé par un autre paquet en service.

```sh
install -d -m 700 ~/.local/lib/dama-lite ~/.local/state/dama-lite
install -m 755 dml-receipt-v1 dml-observe ~/.local/lib/dama-lite/
mkdir -p ~/.config/systemd/user
install -m 644 dml-observe.service dml-observe.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now dml-observe.timer
~/.local/lib/dama-lite/dml-observe report ~/.local/state/dama-lite/availability.csv
```

Construire avec une copie de la référence et l’empreinte réelle de l’exécutable ARM64. Les essais du navigateur utilisent des réponses locales simulées. Les fichiers d’entrée et les archives de travail restent privés.

```sh
node assemble.mjs work/ui/dist work/dist
python3 assemble.py work "$RECEIPT_SHA256"
python3 assemble.py work "$RECEIPT_SHA256" --ui-only
cp kiosk-test.cjs work/
(cd work && npm install --ignore-scripts --no-audit --no-fund playwright-core@1.66.0 && node kiosk-test.cjs)
```

`release.zip` contient les modifications Python et l’interface courante. `console.zip` ne contient que l’interface et suppose la présence du transport déjà installé. Le paquet applicatif initial a été construit avec l’animation de la révision 1. Une reconstruction combinée avec l’interface finale doit recevoir un nouveau numéro de version et sa propre qualification.

Pour la page de secours, placer des copies de `dama-lite-recovery.py` et `dama-lite-recovery.html` dans `work`. Exécuter `python3 recovery.py work`, puis `node test-recovery.cjs work/ready.html`. Installer les deux fichiers générés sous leurs noms d’origine dans `/usr/local/libexec` avec propriétaire root et mode 0644. Redémarrer uniquement `dama-lite-recovery.service` et vérifier les routes locales de disponibilité. Restaurer les deux fichiers précédents en cas d’échec.

Lancer `test_receipt.py` avec le répertoire backend candidat dans PYTHONPATH. Sur un instrument équipé de l’agent KYROS, `python3 test_maintenance.py` teste le garde sur une base temporaire en remplaçant les commandes système par un enregistreur.

Signer sur le poste de distribution habilité. Le dernier argument est réservé à un paquet applicatif.

```sh
node manifest.mjs work/release.zip "$VERSION" "$KEY_ID" "$KEY_FILE" "$BASE_VERSION"
node manifest.mjs work/console.zip "$UI_VERSION" "$KEY_ID" "$KEY_FILE"
```

Vérifier l’identité de l’instrument, la version de base et l’absence de commande concurrente. Utiliser la qualification de l’agent KYROS, puis la distribution signée après les cinq contrôles réussis. Une installation applicative nécessite un redémarrage autorisé par le garde local. Après une perte de liaison pendant le redémarrage, relire la version, l’empreinte, la file et l’état du service avant toute nouvelle demande. Pour un paquet d’interface, recharger le kiosque hors intervention après contrôle de la nouvelle version. Une signature seule ne vaut pas validation.

## Restauration

L’agent conserve l’ancienne interface et une copie de bascule pour l’application. Un échec du contrôle au démarrage doit ramener la version précédente. Cette voie a été éprouvée en recette isolée. Après validation, privilégier la redistribution signée des fichiers antérieurs sous un nouveau numéro, en conservant la base et la file actuelles. La restauration d’une ancienne base risque de perdre les enregistrements intervenus depuis sa sauvegarde. Réserver la restauration intégrale au cas de reprise contrôlée, hors activité, après rapprochement des écritures récentes. Le secours et les exécutables de maintenance possèdent une sauvegarde distincte du paquet applicatif.

## Historique

- **0.3.4-energie.1** - Arrêt de chauffe après 4 h, réveil par la commande existante, maintien de la veille après redémarrage et priorité aux acquisitions. Paquet `53bb74fc866d3e61ed3ebfeffa80bc0ec5a2ec3643ea51a9b859c3a2319b6ad9`, activation différée pendant les analyses.
- **0.3.3-eco.1** - Visage de veille sans texte, extinction du rétroéclairage DSI et restauration au réveil. Empreinte du paquet d’interface `aedda8f0d3c3a107044f2618aea52db6ff31429b017bc015dfc16302b388cc91`.
- **0.3.2-veille.2** - Affichage unifié des états, relevés contradictoires et reprise après déconnexion. Empreinte du paquet d’interface `4f31de171aee3e395505f01522d9914c2dbd453fbd7080d0c073f469767f27c9`.
- **0.3.2-veille.1** - Retour au visage après 15 minutes, veille visuelle après 4 heures et réveil en un appui. Empreinte du paquet d’interface `feaa45bd1a408c1e7e3c82cb2c3b1ad2a221b58b896c112de363b96a4bc28e3c`.
- **0.3.1-categorie.2** - Listes défilantes et indication de perte de connexion. Empreinte du paquet d'interface `db24d51deb41e23fe83cfeb66bf83794e238fa6baae9f0eed83d5d981eae9f77`.
- **0.3.1-categorie.1** - Choix obligatoire par dossier, déclaration JSON et reprise des envois. Empreinte du paquet applicatif `1ca1db4d86c8e3ed41532f189746ca5d220d56b5663b4d53e60605ae117aa324`.
- **0.3.0-console.1** — Accueil, navigation, contrôle Rust des transferts et reprise. Empreinte du paquet installé `af9ff3a84f9c0f68ae481f2b300d913301aadd65965bd39fb31a874160803f62`.
- **0.3.0-console.2** — Animation ponctuelle et clignement synchronisé. Empreinte du paquet d’interface installé `b0e4651e34cbd3fe5b6732fe67983c73f9fe36725db69bbc1dd49c9e543f0489`.
