# Protocole expérimental — zyq-bench (LOT 0)

Version : 0.1-draft  
Date : 2026-12-24  
Statut : défini pour validation (LOT 0). Aucune mesure publiée avant exécution vérifiée.

## 1. Objet

Ce protocole définit comment les benchmarks Zyq sont exécutés, mesurés, validés et rapportés. Il vise la **reproductibilité** et l'**honnêteté des mesures**.

## 2. Principes

1. **Déterminisme** : mêmes entrées => même sortie canonique.
2. **Équivalence algorithmique** : les implémentations réalisent le même travail observable.
3. **Séparation des environnements** : natif, Android/Termux, PRoot, émulation ne sont jamais fusionnés.
4. **Mesure réelle uniquement** : aucun résultat théorique présenté comme mesure.
5. **Échec explicite** : un langage absent, un build échoué, un timeout ou une sortie invalide est rapporté comme tel.
6. **Traçabilité** : chaque résultat brut conserve la commande, les versions, l'environnement, l'horodatage et le hash d'entrée/sortie.

## 3. Unité expérimentale

Une **exécution** (run) est identifiée par le tuple :

```
(workload_id, size_id, language, implementation_id, runtime_variant, env_id, repetition_index)
```

Un **cas** est l'ensemble des répétitions d'un même tuple hors `repetition_index`.

Champs obligatoires d'un enregistrement :
- `workload` (P01..P12), `size` (S/M/L/...)
- `language` (`c-gcc`, `c-clang`, `cpp`, `rust`, `zig`, `go`, `nim`, `odin`, `zyq`)
- `runtime` (ex. `native-binary`, `zyq-cli-e`, `zyq-cli-file`, `zyq-g0`...)
- `env` (identifiant d'environnement qualifié)
- `command` (argv exact)
- `input_sha256`, `expected_sha256`, `stdout_sha256`
- `exit_code`
- `wall_ms`, `cpu_user_ms`, `cpu_sys_ms`, `max_rss_kb`
- `status` (`ok`, `mismatch`, `error`, `timeout`, `missing-tool`, `skipped`, `build-failed`)
- `timestamp_utc`

## 4. Workloads et équivalence

### 4.1 Définition

Les workloads P01–P12 sont définis dans `docs/WORKLOADS.md` et `workloads/manifest.json`. Chaque définition fixe :
- l'algorithme (étapes obligatoires) ;
- le format d'entrée ;
- le format de sortie canonique ;
- les tailles ;
- les tolérances numériques (le cas échéant).

### 4.2 Règles d'équivalence algorithmique

Une implémentation est acceptée si :
- elle lit la même entrée logique ;
- elle applique le même algorithme (même complexité asymptotique, mêmes étapes sémantiques) ;
- elle produit la sortie canonique attendue ;
- elle n'utilise pas une primitive qui supprime le travail mesuré (ex. appeler un sort libc caché pour P04 est interdit sauf si l'implémentation C de référence le fait aussi — la référence P04 impose un tri implémenté explicitement ou un tri standard documenté identiquement pour tous ; voir règle par workload) ;
- elle est idiomatique pour le langage **sans changer l'algorithme**.

Règles par famille :
- **P01 Arithmétique entière** : boucle/itération équivalente, entiers 64 bits signés, overflow non attendu par les entrées choisies.
- **P02 Flottants** : IEEE 754 double, accumulation dans le même ordre; sortie arrondie au format canonique défini (tolérance absolue `1e-9` pour la comparaison, sortie formatée fixe).
- **P03 Matrices** : multiplication naïve O(n^3) pour la taille de référence (pas de BLAS) ; entrées entières/float fixées ; somme de contrôle de la matrice résultat.
- **P04 Tri** : tri d'entiers 64 bits ; l'algorithme de référence est un quicksort/tri standard de la stdlib **documenté par langage**, mais le résultat comparé est la sortie triée (même donnée). La variante "tri implémenté" peut être ajoutée séparément ; elle ne remplace pas la variante stdlib. La comparaison principale P04 mesure le programme complet sur la même entrée/sortie.
- **P05 Hash maps** : insertions + lookups + suppressions selon le scénario fixé ; table/hash standard du langage ; sortie = checksum déterministe des opérations.
- **P06 Chaînes** : opérations UTF-8 définies sur la même entrée bytes/UTF-8 ; sortie canonique en UTF-8.
- **P07 JSON** : parse de l'entrée JSON fixée + extraction/agrégation définie ; sortie canonique JSON compacte.
- **P08 Fichiers** : lecture du fichier d'entrée fixé, transformation définie, écriture/sortie du résultat ; le fichier d'entrée est généré et hashé.
- **P09 Streams paresseux** : pipeline paresseux/itérateur équivalent ; ne pas matérialiser l'ensemble complet quand la définition l'interdit ; sortie = résultat réduit.
- **P10 Récursion** : fonction récursive définie (profondeur bornée par entrée) ; entrée choisie pour ne pas dépasser les limites raisonnables de pile des implémentations de référence.
- **P11 Transformations de tableaux** : map/filter/transform en plusieurs passes définies ; même entrée, même sortie.
- **P12 Agrégations** : réductions (sum/min/max/count/grouped sum) définies sur la même entrée.

Toute dérogation à l'équivalence doit être documentée et le cas marqué `non-comparable`.

### 4.3 Validation des workloads (LOT 0)

Avant tout benchmark de performance :
- les sorties canoniques sont définies dans `workloads/expected/` ;
- `scripts/validate_workloads.py` vérifie la présence, le format et la cohérence des manifest/expected ;
- quand une implémentation de référence existe, sa sortie est comparée octet-par-octet (ou selon tolérance numérique déclarée) à l'expected ;
- une divergence de sortie invalide le cas (`mismatch`) : aucune mesure de temps n'est publiée comme valide pour ce cas.

## 5. Entrées et tailles

- Entrées déterministes, versionnées ou générées par `scripts/generate_inputs.py` à partir d'une graine fixe documentée.
- Les entrées générées ne sont pas modifiées après gel du workload sans changement de version du workload.
- Chaque workload définit au moins 3 tailles (`S`, `M`, `L`) sauf impossibilité justifiée (ex. récursion bornée). Les tailles visent des durées mesurables (>10 ms) sans rendre le cas impraticable.
- Les paramètres (N, seed, dimensions) sont dans `workloads/manifest.json`.

## 6. Mesures

### 6.1 Métriques

| Métrique | Source | Obligatoire |
|---|---|---|
| Wall-clock | horloge monotone du runner | oui |
| CPU user | `getrusage`/`/usr/bin/time` | oui |
| CPU sys | `getrusage`/`/usr/bin/time` | oui |
| Max RSS | `getrusage`/`/usr/bin/time -v` | oui |
| Exit code | waitpid | oui |
| Stdout hash | SHA-256 | oui |
| Stderr | capturé (tronqué si gros) | oui |

Le runner préfère une mesure interne (`/usr/bin/time -v` ou équivalent portable) et enregistre la méthode.

### 6.2 Procédure d'exécution

Pour chaque cas :
1. **Préparation** : build préalable (hors mesure) pour langages compilés ; vérification de l'outil.
2. **Vérification de correction** : 1 exécution dont la sortie est comparée à l'expected. Si mismatch => cas `mismatch`, pas de campagne de performance.
3. **Warmup** (optionnel, déclaré) : N warmups non comptés, utiles pour runtimes/JIT ; pour binaires natifs AOT, warmup = 0 par défaut.
4. **Mesures** : N répétitions (défaut 7, minimum 5). Chaque répétition est un processus séparé.
5. **Refroidissement** : pause courte fixe optionnelle (documentée) entre répétitions si nécessaire.

### 6.3 Zyq — mesures spécifiques

Zyq est intégré par CLI publique uniquement. On distingue :

- **Démarrage/processus** : `zyq -e '0'` (ou programme minimal équivalent) mesuré séparément, N répétitions.
- **Exécution à froid** : première exécution d'un workload après démarrage de processus neuf (chaque répétition = nouveau processus).
- **Exécution répétée à chaud** : seulement si un mode CLI public permet de répéter sans redémarrer le processus ; sinon marqué `not-applicable` (pas simulé).
- **Traitement des données** : temps du cas workload complet (processus neuf) ; le coût de démarrage est reporté à part, pas soustrait arbitrairement sauf dans un rapport dérivé explicitement étiqueté.
- **Mémoire** : pic RSS du processus.

Aucun mode interne/non public n'est utilisé.

### 6.4 Build

- Les builds sont faits avant la mesure, avec flags documentés.
- Flags par défaut (référence) : optimisation niveau release/`-O2` ou équivalent idiomatique ; notés par langage.
- Les flags exacts, versions compilateur et options sont enregistrés dans le JSON.
- Le temps de compilation n'est pas confondu avec le temps d'exécution.

## 7. Statistiques

Pour chaque cas avec >= 5 mesures valides :
- `n`
- `min`, `max`
- `mean`
- `median` (statistique principale)
- `stdev` (échantillon, n-1)
- `cv` = stdev/mean (coefficient de variation)

Règles :
- La médiane est la valeur de comparaison principale.
- Un CV > 10% sur wall-clock déclenche un avertissement `high-variance` (le résultat reste publié mais signalé).
- Un CV > 25% marque le cas `unstable` (non qualifié pour conclusion).
- Les outliers ne sont pas supprimés silencieusement ; un filtre robuste (IQR) peut être rapporté **en plus**, jamais à la place des données brutes.

## 8. Reproductibilité

Chaque rapport/campagne enregistre :
- date/heure UTC ;
- hostname (anonymisable) ;
- OS, noyau, arch (`uname -a`) ;
- CPU (modèle, cœurs), RAM ;
- gouverneur CPU / fréquence (si disponible) ;
- environnement : `native` / `android-termux` / `proot` / `qemu` ;
- versions des compilateurs/interpréteurs (`--version`) ;
- commit du dépôt `zyq-bench` ;
- commit SHA de Zyq utilisé (et binaire/chemin) ;
- commande exacte ;
- hash des entrées.

Conditions recommandées :
- machine au repos, pas de charge lourde concurrente ;
- gouverneur performance si accessible (sinon documenter) ;
- pas de swap actif si possible (sinon documenter) ;
- même build, mêmes entrées.

## 9. Politique d'acceptation / exclusion

### 9.1 Accepté (`ok`)

- exit code 0 ;
- sortie conforme à l'expected (hash/égalité, ou tolérance numérique déclarée) ;
- métriques complètes ;
- environnement documenté.

### 9.2 Exclu / non qualifié

- `mismatch` : sortie incorrecte.
- `error` : exit code non nul.
- `timeout` : dépassement du délai (délai déclaré par taille).
- `oom` : tué par mémoire.
- `missing-tool` : langage/outil absent.
- `build-failed` : compilation échouée.
- `unstable` : variance excessive (CV > 25%) ou environnement non maîtrisé.
- `non-comparable` : équivalence algorithmique non respectée.

Un cas exclu est visible dans le rapport, avec raison. Il n'entre pas dans les classements.

### 9.3 Comparaisons inter-architectures

Autorisées seulement comme **comparaisons séparées** avec avertissement. Jamais de moyenne fusionnant x86-64 et ARM64, ni natif et PRoot/émulation.

## 10. Formats

### 10.1 Résultat brut (JSON)

Un fichier JSON par campagne dans `results/` (jamais réécrit ; un nouveau run = nouveau fichier). Schéma :

```json
{
  "schema": "zyq-bench-result-v1",
  "run_id": "...",
  "timestamp_utc": "...",
  "git_commit": "...",
  "env": { "...": "..." },
  "toolchains": { "...": "..." },
  "cases": [
    {
      "workload": "P01",
      "size": "M",
      "language": "c-gcc",
      "status": "ok",
      "metrics": { "wall_ms": [ ... ], "cpu_user_ms": [ ... ], "cpu_sys_ms": [ ... ], "max_rss_kb": [ ... ] },
      "stats": { "median_wall_ms": 0.0, "mean_wall_ms": 0.0, "stdev_wall_ms": 0.0, "cv_wall": 0.0 },
      "output_sha256": "...",
      "expected_sha256": "..."
    }
  ]
}
```

### 10.2 Sortie canonique

- Texte UTF-8, newline finale `\n`.
- JSON canonique : compact, clés dans l'ordre produit par la définition (ou ordre canonique déclaré).
- Flottants : format fixé par workload (ex. `%.9f` ou valeur entière/scaled) pour éviter les différences de printf.

## 11. Limites connues (à maintenir)

- Zyq v0.1 est interprété ; la comparaison avec des binaires AOT mesure des catégories d'exécution différentes. C'est une mesure valide si étiquetée, pas une comparaison "à armes égales" sans contexte.
- PRoot/Android peut ajouter du bruit et des contraintes (syscalls, scheduling, thermal throttling) ; les résultats doivent être étiquetés `proot`.
- L'absence d'outils (g++, go, zig, nim, odin) est un état normal ; cas marqués `missing-tool`.
- Les performances dépendent du CPU governor, de la thermie et de la charge.

## 12. Évolution

Toute modification du protocole qui affecte la comparabilité incrémente la version du schéma/protocole et est consignée dans le commit.
