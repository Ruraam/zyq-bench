# Workloads P01–P12

Définition normative des workloads. La source machine-lisible est `workloads/manifest.json`. Les sorties canoniques sont dans `workloads/expected/`. Les entrées sont générées par `scripts/generate_inputs.py` (graine/paramètres fixes).

## Règles communes

- Entrée : paramètre `n` en argument CLI (sauf P07/P08 qui lisent un fichier dont le chemin est passé en argument).
- Sortie : UTF-8 sur stdout, terminée par `\n`, identique octet-par-octet à l'expected.
- Erreur : exit code != 0 => `error`.
- Temps mesuré : exécution du programme complet (processus). Le build est hors mesure.
- Les implémentations doivent réaliser le même algorithme et produire la même sortie.

## P01 — Arithmétique entière (`int_arith`)

**Famille** : Arithmétique entière.  
**Entrée** : `n` (entier).  
**Algorithme** :
```
s = 0 (entier 64 bits signé)
pour i de 1 à n inclus:
  s = s + (i*31 + (i mod 97) - (i div 3))
sortie: s
```
**Sortie** : décimal signé + `\n`.  
**Tailles** : S=100000, M=1000000, L=5000000.  
**Équivalence** : même formule, même ordre, arithmétique entière 64 bits.

## P02 — Flottants (`float_math`)

**Famille** : Flottants.  
**Entrée** : `n`.  
**Algorithme** :
```
s = 0.0 (IEEE 754 double)
pour i de 1 à n inclus:
  x = i * 0.001
  s = s + sin(x)*cos(x*0.7) + sqrt(x+1.0)
sortie: format(s, "%.9f")
```
**Sortie** : flottant formaté à 9 décimales + `\n`.  
**Tailles** : S=100000, M=1000000, L=5000000.  
**Équivalence** : double IEEE 754, même ordre d'accumulation. La comparaison de sortie utilise la chaîne formatée canonique ; une implémentation qui produit la même chaîne est conforme. Si un langage ne peut pas reproduire le format à l'identique, le cas est `non-comparable` (à documenter).

## P03 — Matrices (`matrix_mul`)

**Famille** : Matrices.  
**Entrée** : `n` (dimension).  
**Algorithme** :
```
A[i][j] = (i*17 + j*31 + 7) mod 100 - 50   (entiers)
B[i][j] = (i*13 + j*29 + 3) mod 100 - 50
C = A * B par multiplication naïve O(n^3), triple boucle i,j,k
checksum = somme de tous les C[i][j] (entier 64 bits signé)
sortie: "{n} {checksum}"
```
**Sortie** : `n checksum\n`.  
**Tailles** : S=64, M=192, L=384.  
**Équivalence** : algorithme naïve O(n^3) obligatoire (pas de BLAS/Strassen). Même définition de A/B.

## P04 — Tri (`sort`)

**Famille** : Tri.  
**Entrée** : `n`.  
**Algorithme** :
```
générer n valeurs int64 par LCG (seed=123456789, uint64):
  x = (x * 6364136223846793005 + 1442695040888963407) mod 2^64
  v = (x mod 2000001) - 1000000
trier v[] par ordre croissant
checksum = somme des v[i] pour i=0,97,194,... (indices 0-based du tableau trié)
sortie: ligne1 = 10 premiers éléments séparés par espace
        ligne2 = 10 derniers éléments séparés par espace
        ligne3 = checksum
```
**Sortie** : 3 lignes.  
**Tailles** : S=10000, M=100000, L=500000.  
**Équivalence** : même séquence générée, même résultat trié. L'implémentation peut utiliser le tri standard du langage (documenté) ou un tri explicite ; la sortie doit être identique. La variante principale mesure le programme complet.

## P05 — Hash maps (`hashmap`)

**Famille** : Hash maps.  
**Entrée** : `n`.  
**Algorithme** :
```
kspace = max(10, n/2)
map = {}
hits = 0
pour i de 0 à n-1:
  key = "k" + str((i * 2654435761) mod kspace)
  op = i mod 3
  op==0: map[key] = i
  op==1: si key dans map: supprimer map[key] sinon map[key] = i
  op==2: si key dans map: hits += 1 (et lire la valeur)
svals = somme des valeurs dans l'ordre lexicographique des clés
sortie: "size={len(map)} hits={hits} sum={svals}"
```
**Sortie** : une ligne clé/valeur.  
**Tailles** : S=50000, M=200000, L=500000.  
**Équivalence** : même séquence d'opérations, table de hachage standard du langage. L'ordre lexicographique final pour la somme est obligatoire.

## P06 — Chaînes (`strings`)

**Famille** : Chaînes.  
**Entrée** : `n` (taille cible).  
**Algorithme** :
```
base = "lorem ipsum foo bar baz na na foo\nalpha beta gamma delta epsilon foo\n"
T = (base répétée) tronquée à n caractères
count_na = nombre d'occurrences non chevauchantes de "na" (balayage gauche->droite)
R = T avec toutes les occurrences "foo" remplacées par "bar" (gauche->droite, non chevauchantes)
count_e = nombre de 'e' dans R
count_bar = nombre d'occurrences de "bar" dans R
hash = 16 premiers hex chars de SHA-256(UTF-8(R))
sortie: "len={len(R)} count_na={count_na} count_e={count_e} count_bar={count_bar} hash={hash}"
```
**Sortie** : une ligne.  
**Tailles** : S=10000, M=100000, L=500000.  
**Équivalence** : chaînes UTF-8, mêmes opérations. La fonction SHA-256 peut utiliser la stdlib/outil du langage ; si indisponible, une implémentation SHA-256 équivalente doit être fournie dans l'implémentation (documentée).

## P07 — JSON (`json`)

**Famille** : JSON.  
**Entrée** : chemin vers `workloads/inputs/p07_<size>.json` (liste de records).  
**Format record** : `{"id":i,"name":"user<i>","score":(i*37)%100,"tags":["t<i%5>","g<i%3>"],"active":i%2==0}`.  
**Algorithme** :
```
parser le JSON
filtrer active == true
compter, sommer score, grouper somme score par premier tag (tX)
sortie: JSON compact canonique {"active_count":...,"total_score":...,"by_tag":{"t0":...,...}} (clés by_tag triées)
```
**Sortie** : JSON compact + `\n`.  
**Tailles** : S=1000, M=10000, L=50000 records.  
**Équivalence** : même sémantique de parse/filtre/agrégation. L'ordre des clés JSON en sortie suit la définition canonique (by_tag trié par clé).

## P08 — Fichiers (`files`)

**Famille** : Fichiers.  
**Entrée** : chemin vers `workloads/inputs/p08_<size>.txt`.  
**Format ligne** : `id=<i>;value=<v>;flag=<true|false>;name=item-<i>`.  
**Algorithme** :
```
lire le fichier ligne par ligne
count = nombre de lignes non vides
true_count = lignes où flag==true
sum_true = somme des value où flag==true
name7 = nombre de lignes dont name contient "7"
sortie: "lines={count} true={true_count} sum_true={sum_true} name7={name7}"
```
**Sortie** : une ligne.  
**Tailles** : S=10000, M=100000, L=500000 lignes.  
**Équivalence** : même parsing, même résultat. La lecture peut être bufferisée.

## P09 — Streams paresseux (`lazy_stream`)

**Famille** : Streams paresseux.  
**Entrée** : `n`.  
**Algorithme** :
```
considérer le flux des entiers i de 1 à n
filtrer i mod 3 == 0
mapper vers i*i
réduire: count et sum
sortie: "count={count} sum={sum}"
```
**Sortie** : une ligne.  
**Tailles** : S=100000, M=1000000, L=5000000.  
**Équivalence** : pipeline paresseux/itérateur quand le langage le supporte. Si le langage ne supporte pas le lazy, utiliser un itérateur/générateur équivalent ; ne pas matérialiser un tableau source `1..n` séparé sauf si inévitable (à documenter). La sortie est identique.

## P10 — Récursion (`recursion`)

**Famille** : Récursion.  
**Entrée** : `n`.  
**Algorithme** :
```
fib(0)=0; fib(1)=1; fib(n)=fib(n-1)+fib(n-2)  (récursion naïve, sans mémoïsation)
sortie: "fib({n})={fib(n)}"
```
**Sortie** : une ligne.  
**Tailles** : S=30, M=35, L=39.  
**Équivalence** : récursion naïve volontaire (pas de mémoïsation, pas de formule fermée). La profondeur de pile doit suffire (n <= 39).

## P11 — Transformations de tableaux (`array_transform`)

**Famille** : Transformations de tableaux.  
**Entrée** : `n`.  
**Algorithme** :
```
pour i de 0 à n-1:
  a = (i*1103515245 + 12345) mod 1000000   (entier 32/64)
  v = a*3 + 7
  si v mod 2 == 0:
    v2 = v div 2
    count += 1; sum += v2
sortie: "count={count} sum={sum}"
```
**Sortie** : une ligne.  
**Tailles** : S=100000, M=1000000, L=5000000.  
**Équivalence** : même séquence logique (map/filter/map/reduce). Les implémentations peuvent être exprimées en style fonctionnel ou boucle équivalente selon le langage.

## P12 — Agrégations (`aggregation`)

**Famille** : Agrégations.  
**Entrée** : `n`.  
**Algorithme** :
```
K=100 catégories
cats_sum[K]=0, cats_count[K]=0
gcount=0, gsum=0, gmin=None, gmax=None
pour i de 0 à n-1:
  cat = i mod K
  amount = ((i*7919 + 17) mod 10000) - 5000
  mettre à jour gcount, gsum, gmin, gmax, cats_sum[cat], cats_count[cat]
cat_checksum = somme pour c=0..K-1 de ((c+1)*cats_sum[c] + cats_count[c])
sortie: "count={gcount} sum={gsum} min={gmin} max={gmax} cat_checksum={cat_checksum}"
```
**Sortie** : une ligne.  
**Tailles** : S=100000, M=1000000, L=5000000.  
**Équivalence** : mêmes formules, mêmes agrégations. L'ordre de calcul des catégories est déterministe.

## Validation

- `python3 scripts/generate_inputs.py` régénère entrées et sorties canoniques.
- `python3 scripts/validate_workloads.py` vérifie manifest + hashes + présence des fichiers.
- `python3 scripts/validate_workloads.py --check-output P01 S out.txt` compare une sortie candidate.
