# TODO - Actions O-GMIT v12.0.0

**Généré le :** 7 décembre 2025
**Basé sur :** Audits documentation et code du 7 décembre 2025

---

## Priorité 1 - URGENT (Bloquant)

### Documentation (~7h)

- [ ] **Archiver/rewrite** `TESTS_v10.17.5.md` - Réf. v10 obsolète (2h)
- [ ] **Rewrite complet** `ARCHITECTURE_FICHIERS.md` - Structure v10 obsolète (2h)
- [ ] **Mettre à jour** `ARCHITECTURE_GLOBALE_O-GMIT.md` - Ports 9000→9001, versions (1h)
- [ ] **Finir + valider** `ARCHITECTURE_LOGIQUE_AGENT_SERVEUR.md` - Draft incomplet (2h)

### Code Brique 2 - Prep (~8h)

- [ ] **Corriger** détection Sony FX3/FX30/FX6 (M4ROOT à la racine) (2h)
- [ ] **Ajouter** règle proxy_folders SUB/ pour SONY_ALPHA (2h)
- [ ] **Tester** worker FFmpeg end-to-end avec vrais fichiers (4h)

---

## Priorité 2 - IMPORTANT (Avant déploiement)

### Documentation (~11h)

- [ ] **Créer** `AUDIT_COMPLET_v12.md` couvrant toutes les briques (3h)
- [ ] **Créer** documents décisions `DÉCISIONS_BRIQUE_[2-4].md` (3h)
- [ ] **Mettre à jour** `GUIDE_BETA_TESTEURS.md` - Liens installer obsolètes (1h)
- [ ] **Créer** `MATRICE_TESTS_v12.md` - Scénarios de test complets (3h)
- [ ] **Archiver** `AUDIT_COMPLET_COHERENCE_v11.5.2_2025-12-04.md` (1h)

### Code Dashboards (~32h)

- [ ] **Développer** Dashboard Prep React minimal (liste tâches + statuts) (8h)
- [ ] **Développer** PWA Notes interface utilisateur (24h)

---

## Priorité 3 - AMÉLIORATION (Post-MVP)

### Documentation (~4h)

- [ ] **Mettre à jour** `ROADMAP_FONCTIONNALITES.md` - Header v11→v12 (1h)
- [ ] **Harmoniser** fichiers research incomplets (2h)
- [ ] **Valider** `AUDIT_DEPENDANCES_OFFLINE_2025-12-04.md` pour v12 (1h)

### Code (~36h)

- [ ] **Vérifier/compléter** Dashboard Edit (8h)
- [ ] **Ajouter** tests unitaires API (16h)
- [ ] **Implémenter** intégration B2→B4 automatique (8h)
- [ ] **Configurer** hardware acceleration QSV pour prod (8h)
- [ ] **Ajouter** authentification Hub (4h)

---

## Récapitulatif Effort

| Catégorie | Priorité 1 | Priorité 2 | Priorité 3 | Total |
|-----------|------------|------------|------------|-------|
| Documentation | 7h | 11h | 4h | **22h** |
| Code | 8h | 32h | 36h | **76h** |
| **Total** | **15h** | **43h** | **40h** | **98h** |

---

## Prochaines Actions Immédiates

1. **Corriger Sony FX** dans `filter_rules.py` (détection M4ROOT racine + SUB/)
2. **Tester worker** Prep avec les fichiers REMI déjà classifiés
3. **Archiver** `TESTS_v10.17.5.md` vers `docs/archive/`
4. **Mettre à jour** `ARCHITECTURE_GLOBALE_O-GMIT.md` (ports, versions)

---

## Notes

- Brique 1 (Backup) est en production stable - ne pas toucher sauf bug critique
- Priorité sur Brique 2 (Prep) car c'est le workflow suivant après backup
- Les dashboards B2/B3/B4 peuvent être développés en parallèle
- Tests automatisés à ajouter progressivement

---

*Document généré automatiquement - mise à jour recommandée après chaque sprint*
