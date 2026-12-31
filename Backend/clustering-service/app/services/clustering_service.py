"""Moteur de clustering K-Means réel, reproductible et indépendant des appels réseau.

Utilise uniquement les champs réels de ProfileResponse :
  - gpa (numérique, 0..20)
  - completionRate (numérique, 0..100)
  - status (catégoriel ordinal : EMPTY=0, IN_PROGRESS=1, COMPLETE=2)

Étapes :
  1. Validation et déduplication des profils entrants.
  2. Imputation des valeurs manquantes (médiane pour le numérique, valeur par défaut pour status).
  3. Normalisation (StandardScaler) et pondération exacte par sqrt(poids).
  4. K-Means scikit-learn avec random_state fixé (reproductible).
  5. Répartition équilibrée et hétérogène par draft en serpentin.
  6. Calcul des métriques réelles (silhouette, équilibre, écart-type GPA, diversité)
     et comparaison avec une répartition aléatoire reproductible.
  7. Génération d'explications lisibles pour chaque étudiant.
"""
from dataclasses import dataclass
import math
import random
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from app.exceptions import RequeteInvalide
from app.schemas.profile import ProfileResponseDTO

STATUS_ORDINAL: Dict[str, float] = {
    "EMPTY": 0.0,
    "IN_PROGRESS": 1.0,
    "COMPLETE": 2.0,
}
ORDINAL_TO_STATUS: Dict[int, str] = {
    0: "EMPTY",
    1: "IN_PROGRESS",
    2: "COMPLETE",
}

# Correspondance des noms de critères acceptés (insensible à la casse) -> nom canonique
SUPPORTED_CRITERIA_ALIASES: Dict[str, str] = {
    "gpa": "gpa",
    "completionrate": "completionRate",
    "completion_rate": "completionRate",
    "status": "status",
}
DEFAULT_WEIGHTS: Dict[str, float] = {
    "gpa": 1.0,
    "completionRate": 1.0,
    "status": 0.5,
}
MODEL_VERSION = "kmeans-stratified-v1"


@dataclass(frozen=True)
class CritereConfig:
    """Critère de pondération transmis au moteur (découplé de SQLAlchemy)."""

    nom_critere: str
    poids: float = 1.0
    type_critere: str = "NUMERIQUE"


@dataclass
class ClusterResult:
    numero_cluster: int
    description: str
    centre_profil: Dict[str, object]
    nombre_etudiants: int


@dataclass
class AffectationResult:
    student_id: str
    numero_cluster: int
    numero_groupe: int
    distance_centre: float
    explication: str
    gpa: float


@dataclass
class QualiteResult:
    nom_indicateur: str
    valeur: float
    methode: str  # "ML" | "ALEATOIRE"
    numero_groupe: Optional[int] = None


@dataclass
class ClusteringResult:
    version_modele: str
    clusters: List[ClusterResult]
    affectations: List[AffectationResult]
    qualites: List[QualiteResult]
    nombre_groupes: int


@dataclass(frozen=True)
class GroupeResume:
    """Un groupe proposé, avec ses propres indicateurs."""

    nom: str
    etudiant_ids: List[str]
    ecart_type_gpa: float
    indice_diversite: float


def resumer_groupes(resultat: "ClusteringResult") -> List[GroupeResume]:
    """Résume chaque groupe : membres, écart-type des GPA et diversité des profils types."""
    resumes: List[GroupeResume] = []
    for numero in range(1, resultat.nombre_groupes + 1):
        membres = [a for a in resultat.affectations if a.numero_groupe == numero]
        if not membres:
            continue
        clusters = {a.numero_cluster for a in membres}
        resumes.append(
            GroupeResume(
                nom=f"Groupe {numero}",
                etudiant_ids=[a.student_id for a in membres],
                ecart_type_gpa=round(float(np.std([a.gpa for a in membres])), 4),
                indice_diversite=round(len(clusters) / min(len(resultat.clusters), len(membres)), 4),
            )
        )
    return resumes


def choisir_nombre_groupes(
    n_etudiants: int,
    nombre_groupes: Optional[int],
    taille_min: Optional[int],
    taille_max: Optional[int],
) -> Optional[int]:
    """Respecte les tailles du projet. None = le moteur choisit lui-même (aucune contrainte)."""
    if taille_min is None and taille_max is None:
        return nombre_groupes

    def convient(k: int) -> bool:
        plus_petit, plus_grand = n_etudiants // k, -(-n_etudiants // k)
        return plus_petit >= (taille_min or 1) and plus_grand <= (taille_max or n_etudiants)

    candidats = [nombre_groupes] if nombre_groupes is not None else range(1, n_etudiants + 1)
    for k in candidats:
        if convient(k):
            return k
    demande = f"{nombre_groupes} groupe(s)" if nombre_groupes is not None else "des groupes"
    raise RequeteInvalide(
        f"Impossible de former {demande} avec {n_etudiants} étudiants "
        f"en respectant tailleMin={taille_min} et tailleMax={taille_max}."
    )


def _normaliser_poids(criteres: Optional[Sequence[CritereConfig]]) -> Dict[str, float]:
    """Valide et transforme la liste de critères en poids par attribut réel."""
    if not criteres:
        return dict(DEFAULT_WEIGHTS)

    poids: Dict[str, float] = {}
    inconnus: List[str] = []
    for c in criteres:
        key = SUPPORTED_CRITERIA_ALIASES.get(c.nom_critere.strip().lower())
        if key is None:
            inconnus.append(c.nom_critere)
            continue
        if c.poids <= 0:
            raise RequeteInvalide(f"Le poids du critère '{c.nom_critere}' doit être > 0.")
        poids[key] = float(c.poids)

    if inconnus:
        supported = ", ".join(DEFAULT_WEIGHTS.keys())
        raise RequeteInvalide(
            f"Critère(s) non supporté(s) : {', '.join(inconnus)}. "
            f"Champs disponibles dans ProfileResponse : {supported}."
        )
    if not poids:
        return dict(DEFAULT_WEIGHTS)
    return poids


def _valider_profils(profils: Sequence[ProfileResponseDTO]) -> List[ProfileResponseDTO]:
    """Vérifie la validité et l'unicité des profils reçus."""
    if len(profils) < 2:
        raise RequeteInvalide(
            "Au moins 2 profils étudiants réels sont nécessaires pour exécuter le clustering."
        )

    vus = set()
    propres: List[ProfileResponseDTO] = []
    for p in profils:
        sid = p.student_id.strip()
        if not sid:
            raise RequeteInvalide("Un profil contient un studentId vide.")
        if sid in vus:
            raise RequeteInvalide(f"Profil en doublon détecté pour studentId='{sid}'.")
        vus.add(sid)
        propres.append(p)
    return propres


def _determiner_nombre_groupes(
    n_etudiants: int,
    nombre_groupes: Optional[int],
    taille_groupe: Optional[int],
) -> int:
    """Calcule et valide le nombre de groupes à créer."""
    if nombre_groupes is not None:
        if nombre_groupes < 1:
            raise RequeteInvalide("Le nombre de groupes doit être >= 1.")
        if nombre_groupes > n_etudiants:
            raise RequeteInvalide(
                f"Impossible de créer {nombre_groupes} groupes avec seulement {n_etudiants} étudiants."
            )
        return nombre_groupes

    taille = taille_groupe if taille_groupe is not None else 4
    if taille < 1:
        raise RequeteInvalide("La taille de groupe doit être >= 1.")
    return max(1, min(n_etudiants, round(n_etudiants / taille)))


def _imputer_matrice(
    profils: Sequence[ProfileResponseDTO],
    colonnes: Sequence[str],
) -> Tuple[np.ndarray, List[float]]:
    """Construit la matrice brute imputée (médiane) et renvoie aussi la liste des GPA imputés."""
    raw_gpa = np.array(
        [np.nan if p.gpa is None else float(p.gpa) for p in profils], dtype=float
    )
    gpa_median = float(np.nanmedian(raw_gpa)) if not np.all(np.isnan(raw_gpa)) else 0.0
    gpas = np.where(np.isnan(raw_gpa), gpa_median, raw_gpa)

    raw_comp = np.array(
        [
            np.nan if p.completion_rate is None else float(p.completion_rate)
            for p in profils
        ],
        dtype=float,
    )
    comp_median = (
        float(np.nanmedian(raw_comp)) if not np.all(np.isnan(raw_comp)) else 0.0
    )
    comps = np.where(np.isnan(raw_comp), comp_median, raw_comp)

    raw_status = np.array(
        [
            STATUS_ORDINAL.get(p.status.strip().upper(), np.nan)
            if p.status is not None
            else np.nan
            for p in profils
        ],
        dtype=float,
    )
    status_default = (
        float(np.nanmedian(raw_status)) if not np.all(np.isnan(raw_status)) else 0.0
    )
    statuses = np.where(np.isnan(raw_status), status_default, raw_status)

    data_map = {
        "gpa": gpas,
        "completionRate": comps,
        "status": statuses,
    }
    matrix = np.column_stack([data_map[col] for col in colonnes])
    return matrix, gpas.tolist()


def _calculer_equilibre(tailles: Sequence[int]) -> float:
    """Indice d'équilibre dans [0, 1] : 1.0 si tous les groupes ont la même taille."""
    if not tailles or max(tailles) == 0:
        return 0.0
    return round(1.0 - (max(tailles) - min(tailles)) / max(tailles), 4)


def _calculer_ecart_type_gpa(
    groupes_gpas: Dict[int, List[float]],
) -> float:
    """Écart-type des moyennes de GPA entre les groupes non vides."""
    moyennes = [sum(vals) / len(vals) for vals in groupes_gpas.values() if vals]
    if len(moyennes) <= 1:
        return 0.0
    mean = sum(moyennes) / len(moyennes)
    variance = sum((m - mean) ** 2 for m in moyennes) / len(moyennes)
    return round(math.sqrt(variance), 4)


def _calculer_diversite_clusters(
    groupes_clusters: Dict[int, List[Optional[int]]],
    nb_clusters_total: int,
) -> float:
    """Moyenne par groupe du ratio de clusters distincts représentés (0 à 1)."""
    if not groupes_clusters or nb_clusters_total <= 0:
        return 0.0
    ratios: List[float] = []
    for cluster_ids in groupes_clusters.values():
        connus = [cid for cid in cluster_ids if cid is not None]
        if not connus:
            continue
        denom = min(nb_clusters_total, len(connus))
        ratios.append(len(set(connus)) / denom)
    if not ratios:
        return 0.0
    return round(sum(ratios) / len(ratios), 4)


def _repartir_serpentin(
    items_par_cluster: Dict[int, List[Tuple[str, float, float]]],
    nb_groupes: int,
) -> List[Tuple[str, int, int, float, float]]:
    """Répartition stratifiée équilibrée et hétérogène entre les groupes.

    Pour chaque étudiant d'un cluster, on choisit le groupe qui minimise :
      1. le nombre de membres déjà présents dans ce groupe issus du même cluster (hétérogénéité max),
      2. l'effectif total du groupe (équilibre max : écart <= 1),
      3. un départage alterné en serpentin (évite de favoriser le groupe 1).

    Retourne une liste de tuples : (student_id, numero_cluster, numero_groupe, distance, gpa).
    """
    tailles = {g: 0 for g in range(1, nb_groupes + 1)}
    comptes_cluster: Dict[Tuple[int, int], int] = {}
    affectations: List[Tuple[str, int, int, float, float]] = []
    position = 0

    for cluster_idx in sorted(items_par_cluster.keys()):
        membres = sorted(
            items_par_cluster[cluster_idx],
            key=lambda item: (item[1], item[0]),  # distance croissante, puis student_id
        )
        for sid, dist, gpa in membres:
            inverser = (position // nb_groupes) % 2 == 1
            numero_groupe = min(
                range(1, nb_groupes + 1),
                key=lambda g: (
                    comptes_cluster.get((g, cluster_idx), 0),
                    tailles[g],
                    -g if inverser else g,
                ),
            )
            tailles[numero_groupe] += 1
            comptes_cluster[(numero_groupe, cluster_idx)] = (
                comptes_cluster.get((numero_groupe, cluster_idx), 0) + 1
            )
            affectations.append((sid, cluster_idx, numero_groupe, dist, gpa))
            position += 1
    return affectations


def calculer_metriques_partition(
    affectations: Sequence[Tuple[int, Optional[int], float]],
    nb_clusters_total: int,
    methode: str,
) -> List[QualiteResult]:
    """Calcule les indicateurs de qualité à partir d'une partition.

    Chaque élément de `affectations` est un tuple (numero_groupe, cluster_id, gpa_ou_estime).
    """
    groupes_gpas: Dict[int, List[float]] = {}
    groupes_clusters: Dict[int, List[Optional[int]]] = {}
    for num_groupe, cluster_id, gpa in affectations:
        groupes_gpas.setdefault(num_groupe, []).append(gpa)
        groupes_clusters.setdefault(num_groupe, []).append(cluster_id)

    tailles = [len(v) for v in groupes_gpas.values()]
    return [
        QualiteResult(
            nom_indicateur="equilibre_tailles",
            valeur=_calculer_equilibre(tailles),
            methode=methode,
        ),
        QualiteResult(
            nom_indicateur="ecart_type_gpa_groupes",
            valeur=_calculer_ecart_type_gpa(groupes_gpas),
            methode=methode,
        ),
        QualiteResult(
            nom_indicateur="diversite_clusters_moyenne",
            valeur=_calculer_diversite_clusters(groupes_clusters, nb_clusters_total),
            methode=methode,
        ),
    ]


def _construire_description_cluster(
    numero_cluster: int,
    centre: Dict[str, object],
    effectif: int,
) -> str:
    """Construit une description claire en français d'un profil type."""
    parties: List[str] = []
    if "gpa" in centre:
        parties.append(f"GPA moy. {centre['gpa']}/20")
    if "completionRate" in centre:
        parties.append(f"complétion moy. {centre['completionRate']}%")
    if "status" in centre:
        parties.append(f"statut dominant {centre['status']}")
    detail = ", ".join(parties) if parties else "profil homogène"
    return f"Profil type {numero_cluster} ({effectif} ét.) : {detail}"


def _ajuster_kmeans(
    matrice_ponderee: np.ndarray,
    n_etudiants: int,
    nb_clusters_max: int,
    graine_aleatoire: int,
) -> Tuple[int, int, np.ndarray, np.ndarray]:
    """Ajuste K-Means avec random_state fixé (gère aussi le cas des profils identiques)."""
    points_uniques = np.unique(np.round(matrice_ponderee, decimals=8), axis=0)
    n_uniques = len(points_uniques)
    if n_uniques <= 1:
        return 1, n_uniques, np.zeros(n_etudiants, dtype=int), np.zeros(n_etudiants, dtype=float)

    k = max(2, min(nb_clusters_max, n_uniques, n_etudiants))
    modele = KMeans(n_clusters=k, random_state=graine_aleatoire, n_init=10)
    labels = modele.fit_predict(matrice_ponderee)
    distances = np.linalg.norm(matrice_ponderee - modele.cluster_centers_[labels], axis=1)
    return k, n_uniques, labels, distances


def _construire_clusters(
    propres: Sequence[ProfileResponseDTO],
    matrice_brute: np.ndarray,
    colonnes: Sequence[str],
    gpas_imputes: Sequence[float],
    labels: np.ndarray,
    distances: np.ndarray,
    k: int,
) -> Tuple[List[ClusterResult], Dict[int, List[Tuple[str, float, float]]]]:
    """Construit les centroïdes en échelle d'origine et regroupe les étudiants par cluster."""
    clusters: List[ClusterResult] = []
    items_par_cluster: Dict[int, List[Tuple[str, float, float]]] = {}
    for c_idx in range(k):
        indices = np.where(labels == c_idx)[0]
        centre: Dict[str, object] = {}
        for j, col in enumerate(colonnes):
            moy = float(np.mean(matrice_brute[indices, j]))
            if col == "status":
                centre[col] = ORDINAL_TO_STATUS[max(0, min(2, int(round(moy))))]
            elif col == "completionRate":
                centre[col] = round(moy, 1)
            else:
                centre[col] = round(moy, 2)

        effectif = int(len(indices))
        clusters.append(
            ClusterResult(
                numero_cluster=c_idx,
                description=_construire_description_cluster(c_idx, centre, effectif),
                centre_profil=centre,
                nombre_etudiants=effectif,
            )
        )
        items_par_cluster[c_idx] = [
            (propres[i].student_id, round(float(distances[i]), 4), float(gpas_imputes[i]))
            for i in indices
        ]
    return clusters, items_par_cluster


def executer_clustering(
    profils: Sequence[ProfileResponseDTO],
    nombre_groupes: Optional[int] = None,
    taille_groupe: Optional[int] = None,
    graine_aleatoire: int = 42,
    criteres: Optional[Sequence[CritereConfig]] = None,
    nb_clusters_max: int = 3,
) -> ClusteringResult:
    """Exécute le pipeline complet K-Means + répartition stratifiée sur de vrais profils."""
    propres = _valider_profils(profils)
    poids = _normaliser_poids(criteres)
    colonnes = list(poids.keys())
    n_etudiants = len(propres)
    nb_groupes = _determiner_nombre_groupes(n_etudiants, nombre_groupes, taille_groupe)

    # 1. Imputation + normalisation + pondération exacte par sqrt(poids)
    matrice_brute, gpas_imputes = _imputer_matrice(propres, colonnes)
    matrice_norm = StandardScaler().fit_transform(matrice_brute)
    vecteur_poids = np.array([math.sqrt(poids[col]) for col in colonnes], dtype=float)
    matrice_ponderee = matrice_norm * vecteur_poids

    # 2. K-Means reproductible et construction des centroïdes réels
    k, n_uniques, labels, distances = _ajuster_kmeans(
        matrice_ponderee, n_etudiants, nb_clusters_max, graine_aleatoire
    )
    clusters, items_par_cluster = _construire_clusters(
        propres, matrice_brute, colonnes, gpas_imputes, labels, distances, k
    )

    # 3. Répartition équilibrée et hétérogène
    raw_assignments = _repartir_serpentin(items_par_cluster, nb_groupes)
    affectations: List[AffectationResult] = [
        AffectationResult(
            student_id=sid,
            numero_cluster=c_idx,
            numero_groupe=g_num,
            distance_centre=dist,
            gpa=gpa,
            explication=(
                f"Affecté au cluster {c_idx} (distance au centroïde : {dist:.3f}), "
                f"puis placé dans le groupe {g_num} pour équilibrer la taille et "
                f"diversifier les profils."
            ),
        )
        for sid, c_idx, g_num, dist, gpa in raw_assignments
    ]

    # 4. Indicateurs de qualité réels (ML + comparaison aléatoire reproductible)
    qualites: List[QualiteResult] = []
    if 2 <= k < n_etudiants and n_uniques >= 2:
        sil = float(silhouette_score(matrice_ponderee, labels))
        qualites.append(
            QualiteResult(nom_indicateur="silhouette", valeur=round(sil, 4), methode="ML")
        )

    qualites.extend(
        calculer_metriques_partition(
            [(a.numero_groupe, a.numero_cluster, a.gpa) for a in affectations],
            nb_clusters_total=k,
            methode="ML",
        )
    )

    rng = random.Random(graine_aleatoire)
    melange = list(affectations)
    rng.shuffle(melange)
    partition_aleatoire = [
        ((idx % nb_groupes) + 1, a.numero_cluster, a.gpa)
        for idx, a in enumerate(melange)
    ]
    qualites.extend(
        calculer_metriques_partition(
            partition_aleatoire, nb_clusters_total=k, methode="ALEATOIRE"
        )
    )

    return ClusteringResult(
        version_modele=MODEL_VERSION,
        clusters=clusters,
        affectations=affectations,
        qualites=qualites,
        nombre_groupes=nb_groupes,
    )
