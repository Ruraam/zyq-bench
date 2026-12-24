# Environnements

Ce fichier consigne les environnements **réellement observés/qualifiés**. Aucun environnement non observé n'est listé comme qualifié.

## Env-001 — Android/PRoot ARM64 (observé, non natif)

**Statut** : observé le 2026-12-24. **Pas** un Linux ARM64 natif. Contexte PRoot sous Android (omalauncher). Les résultats produits ici doivent être étiquetés `proot` (ou `proot-android-arm64`), jamais `native`.

| Champ | Valeur observée |
|---|---|
| Date (UTC) | 2026-12-24T16:04:16Z |
| Étiquette | `proot-android-arm64` |
| Arch | aarch64 |
| OS userspace | Debian GNU/Linux 13 (trixie) |
| Noyau | Linux 6.1.157-android14-11 #1 SMP PREEMPT Fri Jul  3 05:29:25 UTC 2026 aarch64 |
| CPU model | non exposé par `/proc/cpuinfo` dans ce contexte |
| Cœurs logiques (nproc) | 10 |
| RAM | 10Gi |
| Swap | 11Gi |
| CPU governor | `energy_aware` (non performance) |
| Contexte | PRoot / Android (omalauncher) |
| Limites connues | overhead syscall PRoot, thermal throttling Android possible, governor energy_aware, pas d'isolation perf native |

### Toolchains observés (Env-001)

| Outil | Version observée | Statut |
|---|---|---|
| gcc | gcc (Debian 14.2.0-19) 14.2.0 | disponible |
| clang | Debian clang version 19.1.7 (3+b1) | disponible |
| g++ | (non détecté au PATH lors du constat) | **à vérifier/installer** |
| rustc | rustc 1.85.1 (4eb161250 2025-03-15) (built from a source tarball) | disponible |
| go | non détecté | non testé |
| zig | non détecté | non testé |
| nim | non détecté | non testé |
| odin | non détecté | non testé |
| python3 | Python 3.13.5 | disponible (oracle/runner, pas benchmarké comme référence de perf) |

### Zyq (état observé, lecture seule)

| Champ | Valeur observée |
|---|---|
| Dépôt | `/root/Zyq` (non modifié) |
| Branche observée | `feat/lot2-ssa` |
| HEAD observé | `a5dd288` (fix(zyq): improve SSA type inference) |
| Référence demandée | `main@0883c4d` (Merge pull request #17 from Ruraam/docs/android-qualification) — commit présent dans le dépôt, mais HEAD observé différent |
| Binaire observé | `/root/Zyq/target/release/zyq` (présent) |
| Interface CLI observée | `zyq [--json] [--manifest <file>] -e <program> [args...]` / `zyq <file.zyq>` / `expand|check` |
| Note | L'état courant doit être revérifié avant toute comparaison. Aucune mesure Zyq n'a été produite dans ce LOT 0. |

## Env-002 — Linux x86-64 natif

**Statut** : non qualifié / non observé dans ce lot. Aucune mesure.

## Env-003 — Linux ARM64 natif

**Statut** : non qualifié / non observé dans ce lot. Aucune mesure. (Env-001 est PRoot/Android, pas natif.)
