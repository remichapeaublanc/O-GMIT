# Roadmap des Fonctionnalités O-GMIT

**Date de création**: 28 novembre 2025
**Version actuelle**: v10.17.0-beta

Ce document liste les fonctionnalités à développer ou améliorer, classées par priorité.

---

## À Faire

### F01 - Mise à jour dynamique cadreur/caméra
**Priorité**: Haute
**Composants**: Dashboard, API, Agent

**Description**: Si l'utilisateur change le cadreur ou la caméra pendant un transfert, mettre à jour la tâche actuelle au lieu de créer une nouvelle tâche.

**Détails techniques**:
- Ajouter endpoint `PUT /api/jobs/{job_id}/metadata`
- Permettre modification de `cadreur`, `camera`, `shoot_date`
- Mettre à jour le nom du dossier destination si pas encore commencé
- Si transfert en cours, garder l'ancien nom mais logger le changement

---

### F02 - Affichage vitesses optimisé
**Priorité**: Moyenne
**Composants**: Dashboard, PWA

**Description**: Afficher le total des transferts en Mo/s et les vitesses individuelles en Mb/s, avec un nombre de décimales adapté à la vitesse détectée.

**Règles proposées**:
| Vitesse | Affichage |
|---------|-----------|
| < 1 Mo/s | `0.XX Mo/s` (2 décimales) |
| 1-10 Mo/s | `X.X Mo/s` (1 décimale) |
| 10-100 Mo/s | `XX Mo/s` (0 décimale) |
| > 100 Mo/s | `XXX Mo/s` (0 décimale) |

**Conversion**: 1 Mo/s = 8 Mb/s

---

### F03 - Interface multilangue
**Priorité**: Basse (post-beta)
**Composants**: PWA, Dashboard

**Description**: Rendre l'interface, les logs et les messages d'erreur disponibles en plusieurs langues via un fichier de langue.

**Structure proposée**:
```
config/
  i18n/
    fr.yaml
    en.yaml
```

**Langues prévues**:
- Français (défaut)
- Anglais

---

### F04 - Double interface officiels/invités
**Priorité**: Moyenne
**Composants**: PWA, API, tokens.yaml

**Description**: Proposer deux interfaces distinctes :
- **Officiels** (cadreurs équipe) : accès complet avec token personnel
- **Invités** : interface simplifiée avec token générique ou mot de passe journalier

**Options d'implémentation**:
1. Token invité activable dans `tokens.yaml` (déjà partiellement implémenté)
2. Mot de passe journalier généré automatiquement
3. QR code à scanner pour accès invité

**Différences UI invité**:
- Pas de choix de projet (forcé)
- Pas de choix de date (aujourd'hui)
- Liste cadreurs/caméras réduite
- Pas d'historique

---

### F05 - Amélioration ETA
**Priorité**: Haute
**Composants**: Agent (worker.py), PWA

**Description**: Améliorer l'estimation du temps restant pour qu'elle soit plus rapide à apparaître, même si moins précise au début.

**Problèmes actuels**:
- ETA "Calcul..." pendant les 10 premiers échantillons (WARMUP_SAMPLES)
- Peut prendre 5-10 secondes avant d'afficher une estimation

**Solutions proposées**:
1. **ETA optimiste rapide**: Dès le 3ème échantillon, afficher une estimation basée sur la vitesse moyenne instantanée
2. **ETA à deux phases**:
   - Phase 1 (0-10 samples): ETA basée sur vitesse moyenne simple
   - Phase 2 (10+ samples): ETA avec lissage et pessimisme (actuel)
3. **Indicateur de confiance**: Afficher `~XX min` (approximatif) puis `XX min` (précis)

**Constantes à ajuster** (`constants.yaml`):
```yaml
eta:
  warmup_samples: 3      # Réduire de 10 à 3
  initial_pessimism: 1.2 # Plus pessimiste au début
  smoothing_alpha: 0.1   # Plus réactif
```

---

### F06 - Meilleure gestion des erreurs
**Priorité**: Haute
**Composants**: PWA, Dashboard, Agent

**Description**: Améliorer les messages d'erreur pour qu'ils soient plus explicites et proposent des actions.

**Exemples à améliorer**:

| Erreur actuelle | Erreur améliorée |
|-----------------|------------------|
| "Erreur réseau" | "Connexion perdue avec le serveur. Nouvelle tentative dans 5s..." |
| "Échec transfert" | "Le transfert a échoué : carte éjectée. Réinsérez la carte pour reprendre." |
| "Erreur 500" | "Le serveur a rencontré un problème. Contactez l'administrateur si le problème persiste." |

**Actions proposées**:
- Bouton "Réessayer" quand applicable
- Lien vers documentation/aide
- Code erreur pour le support (ex: `ERR-NET-001`)

---

### F07 - Vérification reprise/réparation rsync
**Priorité**: Haute
**Composants**: Agent (worker.py)

**Description**: Vérifier et améliorer le mécanisme de reprise et réparation des cartes via rsync.

**Points à vérifier**:
1. Mode `--inplace --size-only` fonctionne correctement en reprise
2. Les fichiers partiels sont bien détectés et complétés
3. Le hash de vérification est recalculé après reprise
4. Le statut RESUME_AVAILABLE → RUNNING → VERIFIED_OK fonctionne

**Tests à effectuer**:
- [ ] Interrompre un transfert à 50%, reprendre
- [ ] Éjecter la carte pendant transfert, réinsérer, reprendre
- [ ] Simuler une corruption réseau, vérifier intégrité finale

---

## Terminé

### F01 - Mise à jour dynamique cadreur/caméra ✅
**Implémenté**: v10.17 (29 novembre 2025)

**Fonctionnalités livrées**:
- Endpoint `PATCH /api/jobs/{job_id}/metadata` pour modifier cadreur, caméra, date
- Endpoint `POST /api/jobs/{job_id}/metadata/preview` pour prévisualiser les changements
- Déplacement physique des fichiers sur le NAS avec logique d'incrément (jamais d'écrasement)
- Dialog de modification dans le Dashboard (bouton ✏️ sur les tâches réussies)
- Log d'activité centralisé (`activity_log.json`) pour tracer toutes les modifications
- Permission `can_edit_metadata` pour contrôler l'accès

---

### F08 - Statistiques NAS en temps réel ✅
**Implémenté**: v10.17 (29 novembre 2025)

**Fonctionnalités livrées**:
- Endpoint `GET /api/system/stats` pour récupérer les stats système
- Affichage dans le sidebar du Dashboard :
  - Stockage : pourcentage utilisé + espace disponible avec barre de progression colorée
  - Réseau : débit réception (⬇️) et émission (⬆️) en temps réel
  - Mode debug : ping latence, load CPU, RAM utilisée
- Stats portables (fonctionnent sur tout NAS avec Docker)

---

## Notes

### Priorités
- **Haute**: À implémenter avant la fin du beta test
- **Moyenne**: À implémenter pour la release stable
- **Basse**: Nice-to-have, post-release

### Versioning
Quand une fonctionnalité est implémentée, créer un commit avec le préfixe correspondant :
- `F01:` pour la fonctionnalité 01
- Exemple: `F01: Ajout mise à jour dynamique cadreur/caméra`

---

*Document créé le 28/11/2025*
*🤖 Generated with [Claude Code](https://claude.com/claude-code)*
