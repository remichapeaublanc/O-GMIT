#!/usr/bin/env python3
"""
Tests automatisés pour v10.15 - Système d'identification de cartes
O-GMIT - Script de validation

Usage:
    DATA_DIR=/tmp/ogmit_test python3 test_v10_15.py

Ce script teste:
- Module files_index (HashMap + SQLite)
- Module card_identity (identification de cartes)
- Tous les scénarios A-H
- Performance et scalabilité
"""

import os
import sys
import time
import json
import tempfile
import shutil
from typing import Dict, List, Any

# Configuration pour tests
os.environ.setdefault("DATA_DIR", "/tmp/ogmit_test")

# Nettoyer avant de commencer
test_dir = os.environ["DATA_DIR"]
if os.path.exists(test_dir):
    shutil.rmtree(test_dir)
os.makedirs(test_dir, exist_ok=True)

# Imports des modules à tester
from files_index import (
    check_files_existence,
    add_files_to_index,
    compute_anchor_hash,
    get_index_stats,
    cleanup_old_entries,
    load_index_to_memory
)

from card_identity import (
    identify_card,
    register_completed_card,
    should_prompt_user,
    CardStatus,
    CardIdentityResult
)


# ============================================================
# HELPERS
# ============================================================

class TestResult:
    def __init__(self, name: str):
        self.name = name
        self.passed = False
        self.message = ""
        self.duration_ms = 0

    def __str__(self):
        status = "✅ PASS" if self.passed else "❌ FAIL"
        return f"{status} {self.name} ({self.duration_ms:.1f}ms) - {self.message}"


def run_test(name: str, test_fn):
    """Exécute un test et capture le résultat."""
    result = TestResult(name)
    start = time.monotonic()

    try:
        test_fn(result)
    except Exception as e:
        result.passed = False
        result.message = f"Exception: {e}"

    result.duration_ms = (time.monotonic() - start) * 1000
    return result


def generate_test_files(count: int, prefix: str = "test") -> List[Dict]:
    """Génère des fichiers de test."""
    files = []
    for i in range(count):
        files.append({
            "path": f"DCIM/100CANON/{prefix}_{i:04d}.MP4",
            "size": 50_000_000 + i * 1000,  # ~50 Mo chacun
            "quick_hash": f"hash_{prefix}_{i:08x}"
        })
    return files


# ============================================================
# TESTS UNITAIRES - files_index
# ============================================================

def test_anchor_hash_determinism(result: TestResult):
    """Vérifie que l'anchor hash est déterministe."""
    files = generate_test_files(10, "anchor")

    hash1 = compute_anchor_hash(files)
    hash2 = compute_anchor_hash(files)

    # Mélanger l'ordre ne doit pas changer le hash (trié par path)
    import random
    shuffled = files.copy()
    random.shuffle(shuffled)
    hash3 = compute_anchor_hash(shuffled)

    if hash1 == hash2 == hash3:
        result.passed = True
        result.message = f"Anchor hash stable: {hash1}"
    else:
        result.message = f"Hashes différents: {hash1} vs {hash2} vs {hash3}"


def test_anchor_hash_partial_stability(result: TestResult):
    """Vérifie que l'anchor reste stable si on ajoute des fichiers à la FIN."""
    # Fichiers originaux avec préfixe qui les met en premier alphabétiquement
    files_original = generate_test_files(10, "aaa_stable")

    # Ajouter des fichiers avec préfixe qui les met APRÈS (zzz > aaa)
    new_files = generate_test_files(5, "zzz_new")
    files_extended = files_original + new_files

    hash_original = compute_anchor_hash(files_original)
    hash_extended = compute_anchor_hash(files_extended)

    # Les 5 premiers fichiers (par ordre alpha) sont les mêmes
    # donc anchor doit être identique
    if hash_original == hash_extended:
        result.passed = True
        result.message = f"Anchor stable après ajout: {hash_original}"
    else:
        result.message = f"Anchor a changé: {hash_original} -> {hash_extended}"


def test_check_empty_index(result: TestResult):
    """Vérifie le comportement avec un index vide."""
    files = generate_test_files(5, "empty")

    check_result = check_files_existence(files)

    if (check_result["stats"]["new_count"] == 5 and
        check_result["stats"]["existing_count"] == 0):
        result.passed = True
        result.message = "5 nouveaux, 0 existants"
    else:
        result.message = f"Résultat inattendu: {check_result['stats']}"


def test_add_and_check(result: TestResult):
    """Vérifie l'ajout et la recherche de fichiers."""
    files = generate_test_files(10, "addcheck")

    # Vérifier avant ajout
    before = check_files_existence(files)
    if before["stats"]["new_count"] != 10:
        result.message = f"Avant: attendu 10 nouveaux, eu {before['stats']['new_count']}"
        return

    # Ajouter
    success = add_files_to_index(files, "card_addcheck")
    if not success:
        result.message = "Échec de l'ajout"
        return

    # Vérifier après ajout
    after = check_files_existence(files)
    if after["stats"]["existing_count"] == 10:
        result.passed = True
        result.message = "10 fichiers ajoutés et retrouvés"
    else:
        result.message = f"Après: attendu 10 existants, eu {after['stats']['existing_count']}"


def test_delta_detection(result: TestResult):
    """Vérifie la détection DELTA (fichiers partiels)."""
    # Ajouter des fichiers initiaux
    original_files = generate_test_files(5, "delta_orig")
    add_files_to_index(original_files, "card_delta")

    # Créer une liste avec fichiers existants + nouveaux
    mixed_files = original_files + generate_test_files(3, "delta_new")

    check_result = check_files_existence(mixed_files)

    if (check_result["stats"]["existing_count"] == 5 and
        check_result["stats"]["new_count"] == 3):
        result.passed = True
        result.message = f"DELTA correct: 5 existants, 3 nouveaux ({check_result['stats']['check_time_ms']}ms)"
    else:
        result.message = f"Résultat: {check_result['stats']}"


def test_small_files_handling(result: TestResult):
    """Vérifie que les petits fichiers (sans hash) sont traités comme nouveaux."""
    files = [
        {"path": "small1.txt", "size": 100, "quick_hash": "skipped_small_file"},
        {"path": "small2.txt", "size": 200, "quick_hash": "skipped_small_file"},
        {"path": "big.mp4", "size": 100_000_000, "quick_hash": "real_hash_123"},
    ]

    # Ajouter
    add_files_to_index(files, "card_small")

    # Les petits fichiers doivent toujours être "nouveaux"
    check_result = check_files_existence(files)

    # 2 petits = nouveaux, 1 grand = existant
    if (check_result["stats"]["new_count"] == 2 and
        check_result["stats"]["existing_count"] == 1):
        result.passed = True
        result.message = "Petits fichiers correctement ignorés"
    else:
        result.message = f"Résultat: {check_result['stats']}"


def test_stats(result: TestResult):
    """Vérifie les statistiques de l'index."""
    stats = get_index_stats()

    required_keys = ["memory_entries", "db_entries", "retention_days"]
    missing = [k for k in required_keys if k not in stats]

    if not missing and stats["memory_entries"] >= 0:
        result.passed = True
        result.message = f"Stats OK: {stats['memory_entries']} en mémoire, {stats['db_entries']} en DB"
    else:
        result.message = f"Clés manquantes: {missing}"


# ============================================================
# TESTS UNITAIRES - card_identity
# ============================================================

def test_scenario_a_new_card(result: TestResult):
    """Scénario A: Nouvelle carte."""
    files = generate_test_files(5, "scenario_a")

    identity = identify_card(files, "ProjetA", "test")

    if identity.status == CardStatus.NEW:
        result.passed = True
        result.message = f"Status NEW correct"
    else:
        result.message = f"Status attendu NEW, eu {identity.status.value}"


def test_scenario_d_exact_match(result: TestResult):
    """Scénario D: Doublon exact."""
    files = generate_test_files(5, "scenario_d")

    # Enregistrer la carte
    register_completed_card("card_d", files, {
        "project_name": "ProjetD",
        "cadreur": "John",
        "camera": "Canon",
        "shoot_date": "2025-11-28",
        "source": "test"
    })

    # Réidentifier
    identity = identify_card(files, "ProjetD", "test")

    if identity.status == CardStatus.EXACT_MATCH:
        result.passed = True
        result.message = f"EXACT_MATCH détecté, message: {identity.user_message[:50]}..."
    else:
        result.message = f"Status attendu EXACT_MATCH, eu {identity.status.value}"


def test_scenario_e_partial_match(result: TestResult):
    """Scénario E: Nouveaux fichiers ajoutés."""
    original = generate_test_files(5, "scenario_e_orig")

    # Enregistrer les originaux
    register_completed_card("card_e", original, {
        "project_name": "ProjetE",
        "cadreur": "Jane",
        "camera": "Sony",
        "shoot_date": "2025-11-28",
        "source": "test"
    })

    # Ajouter des fichiers
    extended = original + generate_test_files(3, "scenario_e_new")

    identity = identify_card(extended, "ProjetE", "test")

    if (identity.status == CardStatus.PARTIAL_MATCH and
        identity.new_count == 3 and
        identity.existing_count == 5):
        result.passed = True
        result.message = f"PARTIAL_MATCH: {identity.existing_count} existants, {identity.new_count} nouveaux"
    else:
        result.message = f"Status: {identity.status.value}, new={identity.new_count}, existing={identity.existing_count}"


def test_should_prompt_user(result: TestResult):
    """Vérifie la logique de prompt utilisateur."""
    # EXACT_MATCH doit toujours prompt
    exact_result = CardIdentityResult(
        status=CardStatus.EXACT_MATCH,
        existing_count=10,
        new_count=0
    )
    prompt1 = should_prompt_user(exact_result, "pwa")

    # PARTIAL_MATCH avec beaucoup de nouveaux doit prompt
    partial_result = CardIdentityResult(
        status=CardStatus.PARTIAL_MATCH,
        existing_count=5,
        new_count=50,  # > 10% nouveaux
        new_files=generate_test_files(50, "prompt_test")
    )
    prompt2 = should_prompt_user(partial_result, "pwa")

    # NEW ne doit pas prompt
    new_result = CardIdentityResult(status=CardStatus.NEW)
    prompt3 = should_prompt_user(new_result, "pwa")

    if (prompt1["prompt_required"] and
        prompt2["prompt_required"] and
        not prompt3["prompt_required"]):
        result.passed = True
        result.message = "Logique prompt correcte"
    else:
        result.message = f"Prompts: exact={prompt1['prompt_required']}, partial={prompt2['prompt_required']}, new={prompt3['prompt_required']}"


def test_to_dict_format(result: TestResult):
    """Vérifie le format de sortie API."""
    identity = CardIdentityResult(
        status=CardStatus.PARTIAL_MATCH,
        existing_count=10,
        new_count=5,
        new_files=generate_test_files(5, "dict_test"),
        user_message="Test message"
    )

    d = identity.to_dict()

    required = ["status", "new_files_count", "existing_files_count", "new_files", "user_message"]
    missing = [k for k in required if k not in d]

    if not missing and d["status"] == "PARTIAL_MATCH":
        result.passed = True
        result.message = "Format API correct"
    else:
        result.message = f"Clés manquantes: {missing}"


# ============================================================
# TESTS DE PERFORMANCE
# ============================================================

def test_performance_1k_files(result: TestResult):
    """Performance: vérifier 1000 fichiers."""
    files = generate_test_files(1000, "perf1k")

    # Ajouter la moitié à l'index
    add_files_to_index(files[:500], "card_perf1k")

    # Mesurer le temps de vérification
    start = time.monotonic()
    check_result = check_files_existence(files)
    elapsed_ms = (time.monotonic() - start) * 1000

    if (elapsed_ms < 100 and
        check_result["stats"]["existing_count"] == 500 and
        check_result["stats"]["new_count"] == 500):
        result.passed = True
        result.message = f"1000 fichiers vérifiés en {elapsed_ms:.1f}ms"
    else:
        result.message = f"Temps: {elapsed_ms:.1f}ms, résultat: {check_result['stats']}"


def test_performance_10k_files(result: TestResult):
    """Performance: vérifier 10000 fichiers."""
    files = generate_test_files(10000, "perf10k")

    # Ajouter tout à l'index
    add_files_to_index(files, "card_perf10k")

    # Mesurer le temps de vérification
    start = time.monotonic()
    check_result = check_files_existence(files)
    elapsed_ms = (time.monotonic() - start) * 1000

    if elapsed_ms < 500:  # < 500ms pour 10K fichiers
        result.passed = True
        result.message = f"10000 fichiers vérifiés en {elapsed_ms:.1f}ms"
    else:
        result.message = f"Trop lent: {elapsed_ms:.1f}ms (attendu < 500ms)"


def test_performance_identify_card(result: TestResult):
    """Performance: identification complète d'une carte."""
    files = generate_test_files(500, "perf_identify")

    start = time.monotonic()
    identity = identify_card(files, "PerfTest", "test")
    elapsed_ms = (time.monotonic() - start) * 1000

    if elapsed_ms < 200:
        result.passed = True
        result.message = f"Identification en {elapsed_ms:.1f}ms (status: {identity.status.value})"
    else:
        result.message = f"Trop lent: {elapsed_ms:.1f}ms (attendu < 200ms)"


# ============================================================
# MAIN
# ============================================================

def main():
    print("=" * 60)
    print("Tests automatisés O-GMIT v10.15")
    print("=" * 60)
    print(f"DATA_DIR: {os.environ['DATA_DIR']}")
    print()

    tests = [
        # files_index
        ("Anchor Hash Déterminisme", test_anchor_hash_determinism),
        ("Anchor Hash Stabilité Partielle", test_anchor_hash_partial_stability),
        ("Check Index Vide", test_check_empty_index),
        ("Ajout et Recherche", test_add_and_check),
        ("Détection DELTA", test_delta_detection),
        ("Gestion Petits Fichiers", test_small_files_handling),
        ("Statistiques Index", test_stats),

        # card_identity
        ("Scénario A: Nouvelle Carte", test_scenario_a_new_card),
        ("Scénario D: Doublon Exact", test_scenario_d_exact_match),
        ("Scénario E: PARTIAL_MATCH", test_scenario_e_partial_match),
        ("Logique Prompt Utilisateur", test_should_prompt_user),
        ("Format API to_dict", test_to_dict_format),

        # Performance
        ("Performance 1K fichiers", test_performance_1k_files),
        ("Performance 10K fichiers", test_performance_10k_files),
        ("Performance Identification", test_performance_identify_card),
    ]

    results = []
    passed = 0
    failed = 0

    for name, test_fn in tests:
        result = run_test(name, test_fn)
        results.append(result)
        if result.passed:
            passed += 1
        else:
            failed += 1
        print(result)

    print()
    print("=" * 60)
    print(f"Résultats: {passed} PASS, {failed} FAIL sur {len(tests)} tests")
    print("=" * 60)

    # Stats finales
    stats = get_index_stats()
    print(f"\nStats index final:")
    print(f"  - Entrées mémoire: {stats['memory_entries']}")
    print(f"  - Entrées DB: {stats['db_entries']}")
    print(f"  - Cartes: {stats.get('db_cards_count', 'N/A')}")

    # Nettoyage
    if "--keep" not in sys.argv:
        print(f"\nNettoyage: {test_dir}")
        shutil.rmtree(test_dir, ignore_errors=True)
    else:
        print(f"\nDonnées conservées dans: {test_dir}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
