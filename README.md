# zyq-bench

Suite de benchmarks indépendante pour mesurer les performances d'exécution de **Zyq** face à des implémentations de référence en C, C++, Rust, Zig, Go, Nim et Odin.

> Statut : **LOT 0 (protocole) en cours de définition / validation**. Aucun résultat de performance n'est publié comme mesure définitive tant que les lots correspondants ne sont pas exécutés et vérifiés.

## Objectif

Fournir des mesures **reproductibles, vérifiables et comparables** (dans le même environnement) sur des workloads déterministes, en séparant strictement :

- résultats natifs ;
- résultats Android/Termux ;
- résultats PRoot ;
- résultats sous émulation.

Les résultats théoriques ne sont jamais présentés comme des mesures réelles.

## Portée

- Zyq intégré **uniquement** par son interface CLI publique (`zyq`).
- Référence de stabilité Zyq à documenter explicitement par commit SHA (référence indiquée : `main@0883c4d`, 311 tests, D1–D6 clôturés — à revérifier avant toute comparaison).
- Architectures cibles de qualification : Linux x86-64 et Linux ARM64.
- 12 familles de workloads (P01–P12) : arithmétique entière, flottants, matrices, tri, hash maps, chaînes, JSON, fichiers, streams paresseux, récursion, transformations de tableaux, agrégations.

## Contraintes de projet

- Dépôt indépendant du dépôt Zyq.
- Aucune modification du dépôt Zyq, du compilateur, du runtime ni de la bibliothèque standard Zyq.
- Aucun ajout de fonctionnalité au langage pour faciliter les benchmarks.
- Interfaces Zyq v0.1 gelées respectées.
- Pas de Rust permanent dans l'architecture cible du compilateur Zyq (ce dépôt de benchmark n'en introduit pas dans Zyq).
- Pas de mélange natif / PRoot / émulation.
- Un langage non disponible est marqué **non testé**, jamais comme résultat nul.

## Structure

```
.
├── README.md
├── SPEC.md
├── docs/
│   ├── PROTOCOL.md            # méthodologie expérimentale (LOT 0)
│   ├── WORKLOADS.md           # définition des workloads P01–P12
│   ├── REPRODUCIBILITY.md     # reproduction x86-64 / ARM64
│   └── ENVIRONMENTS.md        # environnements qualifiés (constatés)
├── workloads/
│   ├── manifest.json          # définition machine-lisible
│   ├── inputs/                # entrées déterministes (générées)
│   └── expected/              # sorties canoniques attendues
├── bench/                     # runner (LOT 1)
├── implementations/           # implémentations par langage (LOT 2/3/4)
├── scripts/                   # génération/validation utilitaires
├── tests/                     # tests du harness
├── results/                   # résultats bruts JSON (jamais réécrits)
└── reports/                   # rapports générés (LOT 6)
```

## Lots

| Lot | Objet | Statut |
|---|---|---|
| 0 | Protocole, workloads, règles d'équivalence, politique d'acceptation | En cours |
| 1 | Runner, mesures, export JSON | À faire |
| 2 | Implémentations des 12 workloads | À faire |
| 3 | Références C/C++/Rust/Zig/Go/Nim/Odin | À faire |
| 4 | Intégration Zyq (CLI publique) + adaptateurs G0/G1/G2 | À faire |
| 5 | Qualification multi-architecture | À faire |
| 6 | Rapports et graphiques | À faire |
| 7 | Validation finale | À faire |

## Utilisation (LOT 0)

Valider la définition des workloads (sorties canoniques cohérentes) :

```sh
python3 scripts/validate_workloads.py
```

Générer les entrées déterministes :

```sh
python3 scripts/generate_inputs.py
```

## Licence

MIT (voir `LICENSE`).
