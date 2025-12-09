# Documentation Globale O-GMIT

Cette documentation concerne le **projet O-GMIT dans son ensemble** et n'est pas spécifique à une brique particulière.

## Structure

```
docs/                           # Documentation GLOBALE (ce dossier)
├── architecture/               # Architecture globale du projet
├── audits/                     # Audits multi-briques
├── guides/                     # Guides utilisateur généraux
├── planning/                   # Roadmap et planification
└── research/                   # Recherches transversales

backup/docs/                    # Documentation B1 BACKUP
prep/docs/                      # Documentation B2 PREP
notes/docs/                     # Documentation B3 NOTES
edit/docs/                      # Documentation B4 EDIT
```

## Documents Principaux

### Guides de Travail
- `GUIDE_TRAVAIL_CLAUDE.md` - **Guide pour travailler avec Claude Code**
- `WORKFLOW_DEVELOPPEMENT.md` - Workflow Mac/NAS/Git
- `NOMENCLATURE.md` - Nomenclature v12 (ports, containers, conventions)

### Architecture Globale
- `architecture/ARCHITECTURE_GLOBALE_O-GMIT.md` - Vision et architecture 5 briques
- `architecture/ARCHITECTURE_FICHIERS.md` - Structure des fichiers
- `architecture/ARCHITECTURE_COMMUNICATION_ET_CHARGE.md` - Communication inter-briques

### Audits et Synthèses
- `AUDIT_DEPENDANCES_BRIQUES_2025-12-08.md` - Dépendances entre briques
- `SYNTHESE_PRIORITES_AUDIT_2025-12-08.md` - Synthèse des priorités

### Guides Utilisateur
- `guides/GUIDE_BETA_TESTEURS.md` - Guide pour les beta testeurs
- `guides/GUIDE_TAILSCALE.md` - Configuration Tailscale VPN
- `guides/GUIDE_REFACTORING.md` - Guide de refactoring

### Planning
- `planning/ROADMAP_FONCTIONNALITES.md` - Roadmap fonctionnalités
- `planning/PLAN_TRAVAIL_BRIQUES_2_3_4.md` - Plan de travail briques futures

## Documentation par Brique

| Brique | Dossier | Description |
|--------|---------|-------------|
| B1 Backup | `backup/docs/` | Ingest cartes mémoire |
| B2 Prep | `prep/docs/` | Proxies et organisation |
| B3 Notes | `notes/docs/` | PWA notes terrain |
| B4 Edit | `edit/docs/` | Assistant monteur |

## Voir aussi

- [CLAUDE.md global](../CLAUDE.md) - Contexte global pour Claude Code
- Chaque brique a son propre `CLAUDE.md` dans son dossier racine
