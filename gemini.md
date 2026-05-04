# Journal de bord — Simulateur Modbus TCP/IP

## v1.2.0 — 2026-05-04

### Corrections de bugs
- **Crash "ExcCodes not iterable"** : `getValues()` de pymodbus retournait un objet `ExcCodes` (erreur out-of-bounds) au lieu d'une liste quand la GUI demandait un registre hors plage. Toutes les méthodes `get_*` passent désormais par `_safe_read()`, qui intercepte l'erreur et retourne une liste de zéros de la taille attendue.
- **Allocation datastore insuffisante** : Le bloc `ModbusSequentialDataBlock` était alloué avec `quantity+1` slots. La lecture 32 bits (lookahead d'un mot) sur la dernière adresse configurée sortait des limites. L'allocation passe à `quantity+2` pour absorber ce cas.

### Fichiers modifiés
- `modbus_server.py` : Ajout de `_safe_read()`. `_create_context()` alloue `quantity+2` slots. Toutes les méthodes `get_*` utilisent `_safe_read()`.
- `gui.py` : Version incrémentée à `v1.2.0`.

---

## v1.1.0 — 2026-05-04

### Nouveautés
- **Configuration du serveur (GUI)** : Ajout d'un panneau "Configuration du serveur" dans l'interface graphique avec trois nouveaux champs :
  - *ID Esclave (Unit ID)* : identifiant Modbus de l'esclave (1..247). Le serveur pymodbus répond uniquement aux requêtes adressées à cet ID (`single=False`).
  - *Adresse début* : première adresse Modbus du datastore.
  - *Quantité* : nombre d'adresses à initialiser et à afficher (ex: 100 → adresses 0..99).
- **Plage d'adresses dynamique** : Les 4 tableaux (Coils, Discrete Inputs, Input Registers, Holding Registers) sont reconstruits à chaque démarrage du serveur selon la plage configurée. Plus de valeur fixe de 64 adresses.
- **Versioning** : Ajout de la constante `APP_VERSION = 'v1.1.0'` dans `gui.py`. La version est affichée dans la barre de titre de la fenêtre et dans la barre réseau.
- **Validation des entrées** : Les champs de configuration sont validés avant le démarrage (Unit ID 1..247, Quantité 1..65535).

### Fichiers modifiés
- `modbus_server.py` : `start()` accepte maintenant `unit_id`, `start_address`, `quantity`. Le contexte Modbus utilise `single=False` avec un dict `{unit_id: device}`. Propriété `_device` pour accéder au datastore.
- `gui.py` : Ajout de `APP_VERSION`, du panneau de configuration, de `_rebuild_tabs()`, adaptation de `BooleanTable` et `RegisterTable` pour les adresses dynamiques.

---

## v1.0.0 — 2026-05-04

### État initial
Première version fonctionnelle du simulateur Modbus TCP/IP.

- Serveur pymodbus 3.12.1 passif dans un thread asyncio dédié.
- Interface PyQt5 avec 4 onglets : Coils, Discrete Inputs, Input Registers, Holding Registers.
- Rafraîchissement temps réel (QTimer 500 ms).
- Support des types : Int16, UInt16, Int32 (DINT), UInt32, Float32 sur 1 ou 2 registres.
- Sélecteur d'endianness global : BIG (ABCD), LITTLE (DCBA), BYTE_SWAP (BADC), WORD_SWAP (CDAB).
- Expansion bit-à-bit d'un registre via clic droit → BitDialog.
- Zone de logs serveur.
- Stop serveur non-bloquant (thread dédié + QTimer.singleShot).
- 26 tests automatisés (pytest).

### Fichiers créés
- `main.py`, `modbus_server.py`, `gui.py`, `data_manager.py`
- `tests/test_data_manager.py`, `tests/test_modbus_server.py`
