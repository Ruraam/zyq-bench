# Reproduction

## Principe

Un résultat n'est reproductible que si l'environnement, les versions d'outils, les entrées et la commande sont identiques. Les résultats sont étiquetés par environnement (`native`, `android-termux`, `proot`, `qemu`).

## Prérequis communs

- Python 3 (pour génération/validation des workloads)
- Git
- Outils de mesure système (`/usr/bin/time` si disponible)
- Les compilateurs/interpréteurs des langages à tester (un langage absent => `missing-tool`)

## Génération des entrées (obligatoire avant exécution)

```sh
python3 scripts/generate_inputs.py
python3 scripts/validate_workloads.py
```

## Linux ARM64 (natif)

1. Utiliser une machine ARM64 Linux native (pas PRoot, pas émulation).
2. Installer les toolchains nécessaires (exemples Debian/Ubuntu) :
   ```sh
   sudo apt-get update
   sudo apt-get install -y build-essential clang python3 time
   # Rust: rustup (version consignée)
   # Zig/Go/Nim/Odin: versions exactes consignées dans l'environnement
   ```
3. Enregistrer l'environnement :
   ```sh
   uname -a
   lscpu
   free -h
   cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || true
   ```
4. Construire les implémentations (LOT 1/2/3) puis lancer le runner :
   ```sh
   python3 bench/run.py --env native-arm64 --sizes S M L --repetitions 7
   ```
5. Les résultats bruts sont écrits dans `results/`.

## Linux x86-64 (natif)

Même procédure sur une machine x86-64 Linux native. Ne pas mélanger avec ARM64.

```sh
uname -a
lscpu
python3 bench/run.py --env native-x86_64 --sizes S M L --repetitions 7
```

## Android / Termux / PRoot

Les mesures sous Android/Termux/PRoot sont **valides comme mesures PRoot**, pas comme mesures Linux natives.

- Étiqueter l'environnement `proot` ou `android-termux`.
- Documenter : version Android, noyau, modèle device, PRoot/proot-distro, contraintes CPU/thermie.
- Ne pas comparer directement aux résultats natifs sans le signaler.

Exemple d'étiquette :

```sh
python3 bench/run.py --env proot-android-arm64 --sizes S M --repetitions 7
```

## Émulation (QEMU / autre)

Les mesures sous émulation sont **valides comme mesures émulation** uniquement.

- Étiqueter `qemu-x86_64`, `qemu-aarch64`, etc.
- Documenter la version de QEMU, le mode (user/system), les options CPU.
- Ne jamais comparer directement à du natif.

## Zyq

Zyq est intégré par interface CLI publique uniquement.

```sh
# Exemple (chemin à adapter)
/path/to/zyq -e '<program>'
/path/to/zyq program.zyq
```

Consigner :
- commit SHA du dépôt Zyq ;
- chemin du binaire ;
- `zyq` version/commit si exposé, sinon hash du binaire ;
- commande exacte.

## Vérification minimale (LOT 0)

```sh
python3 scripts/generate_inputs.py
python3 scripts/validate_workloads.py
python3 -m unittest discover -s tests -p 'test_*.py'
```

## Politique

- Un cas qui échoue à la validation de sortie n'est pas publié comme résultat de performance.
- Les résultats bruts JSON ne sont pas réécrits.
- Toute comparaison inter-environnements doit porter l'étiquette des deux environnements.
