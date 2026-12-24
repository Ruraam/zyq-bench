# SPEC — Zyq Performance Benchmark

## 1. Statut

Document de cadrage du projet `zyq-bench`. Le présent dépôt est **indépendant** du dépôt Zyq.

Référence Zyq citée par la commande de travail : `main@0883c4d` (311 tests, D1–D6 clôturés). **Cette référence doit être revérifiée avant toute comparaison** ; l'état réellement observé est consigné dans `docs/ENVIRONMENTS.md` / les rapports de lot.

## 2. Objectif

Mesurer, de façon reproductible, les performances d'exécution de Zyq face à C, C++, Rust, Zig, Go, Nim et Odin, sur Linux x86-64 et Linux ARM64, sur des workloads déterministes et algorithmiquement équivalents.

## 3. Contraintes absolues

1. Ne modifier aucun fichier du dépôt Zyq.
2. Respecter intégralement les interfaces Zyq v0.1 gelées.
3. Ne pas ajouter de fonctionnalités au langage pour faciliter les benchmarks.
4. Ne pas modifier le compilateur, le runtime ou la bibliothèque standard Zyq.
5. Ne pas compromettre l'objectif de self-hosting.
6. Ne pas introduire de Rust permanent dans l'architecture cible du compilateur Zyq.
7. Ne jamais présenter des résultats théoriques comme des mesures réelles.
8. Ne pas mélanger les résultats natifs, PRoot et émulation.

## 4. Ce qui est mesuré (et ce qui ne l'est pas)

Mesuré (quand le lot correspondant est exécuté) :
- temps mur (wall-clock) ;
- temps CPU (user+sys) ;
- pic RSS ;
- code de sortie / succès ;
- correction de la sortie (comparaison à la sortie canonique) ;
- pour Zyq : démarrage du processus, exécution à froid, exécution répétée à chaud, traitement des données, consommation mémoire (séparément).

Non mesuré / non revendiqué :
- performances d'un compilateur Zyq natif tant qu'il n'existe pas et n'est pas qualifié ;
- comparaisons directes entre environnements différents (natif vs PRoot vs émulation) sans signalement explicite des limites ;
- "score" global masquant les différences par workload.

## 5. Workloads

12 familles P01–P12 (voir `docs/WORKLOADS.md`) :

| ID | Famille |
|---|---|
| P01 | Arithmétique entière |
| P02 | Flottants |
| P03 | Matrices |
| P04 | Tri |
| P05 | Hash maps |
| P06 | Chaînes |
| P07 | JSON |
| P08 | Fichiers |
| P09 | Streams paresseux |
| P10 | Récursion |
| P11 | Transformations de tableaux |
| P12 | Agrégations |

Chaque workload possède : une définition algorithmique fixe, des entrées déterministes, une sortie canonique, plusieurs tailles, et une règle d'équivalence.

## 6. Langages de référence

C (GCC), C (Clang), C++, Rust, Zig, Go, Nim, Odin. Un langage absent sur une machine est **non testé** (statut explicite), jamais un résultat nul/0.

## 7. Environnements

Qualification prévue : Linux x86-64, Linux ARM64. Les environnements réellement qualifiés sont listés avec preuves dans `docs/ENVIRONMENTS.md`. Les résultats sont étiquetés `native`, `android-termux`, `proot`, ou `qemu` (émulation) — jamais fusionnés.

## 8. Livrables

Dépôt indépendant complet, README, SPEC, protocole expérimental, runner opérationnel, implémentations, tests automatisés, exemples de résultats explicitement identifiés comme tels, rapports générés, guide de reproduction x86-64/ARM64.

## 9. Politique de vérité

- Aucun lot n'est déclaré terminé sur la seule base de fichiers créés.
- Un résultat non mesuré n'est pas inventé.
- Un benchmark dont les résultats ne passent pas les contrôles n'est pas qualifié.
- Les résultats bruts sont conservés.
