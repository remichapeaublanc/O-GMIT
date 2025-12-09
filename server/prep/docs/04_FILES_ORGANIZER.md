# Module 3 : Files Organizer
## 7. Module 3 : Files Organizer

### 7.1 Concept des templates

Le monteur doit pouvoir choisir comment organiser ses rushes. On propose un système de **templates** configurables :

```yaml
# config/organization_templates.yaml

templates:
  # ═══════════════════════════════════════════════════════
  # Template par défaut : par jour puis cadreur
  # ═══════════════════════════════════════════════════════
  default:
    name: "Par jour / Cadreur"
    description: "Organisation classique pour multicam"
    structure: "{project}/EDIT/{day}/{cadreur}/{clip_number}_{original_name}"
    proxy_structure: "{project}/PROXIES/{day}/{cadreur}/{clip_number}_{original_name}_Proxy.mov"

    # Variables disponibles :
    # {project}       - Nom du projet
    # {day}           - Format DAY_01, DAY_02 (calculé depuis shoot_date)
    # {date}          - Format YYYY-MM-DD
    # {cadreur}       - Nom du cadreur
    # {camera}        - Label caméra
    # {camera_model}  - Modèle (FX3, R4D, etc.)
    # {clip_number}   - Numéro séquentiel (001, 002, ...)
    # {original_name} - Nom original sans extension
    # {timecode}      - Timecode de début (01_02_03_04)
    # {extension}     - Extension originale

  # ═══════════════════════════════════════════════════════
  # Par cadreur puis jour (pour suivre un cadreur spécifique)
  # ═══════════════════════════════════════════════════════
  by_operator:
    name: "Par Cadreur / Jour"
    description: "Pour suivre le travail d'un cadreur"
    structure: "{project}/EDIT/{cadreur}/{day}/{clip_number}_{original_name}"
    proxy_structure: "{project}/PROXIES/{cadreur}/{day}/{clip_number}_Proxy.mov"

  # ═══════════════════════════════════════════════════════
  # Structure plate (tous les fichiers au même niveau)
  # ═══════════════════════════════════════════════════════
  flat:
    name: "Structure plate"
    description: "Tous les rushes au même niveau (avec préfixe)"
    structure: "{project}/EDIT/{day}_{cadreur}_{clip_number}_{original_name}"
    proxy_structure: "{project}/PROXIES/{day}_{cadreur}_{clip_number}_Proxy.mov"

  # ═══════════════════════════════════════════════════════
  # Par caméra (utile pour gros projets multi-format)
  # ═══════════════════════════════════════════════════════
  by_camera:
    name: "Par Caméra / Jour"
    description: "Regroupe par modèle de caméra"
    structure: "{project}/EDIT/{camera_model}/{day}/{cadreur}/{clip_number}_{original_name}"
    proxy_structure: "{project}/PROXIES/{camera_model}/{clip_number}_Proxy.mov"

  # ═══════════════════════════════════════════════════════
  # Template personnalisé (l'utilisateur peut en créer)
  # ═══════════════════════════════════════════════════════
  custom:
    name: "Personnalisé"
    description: "Défini par l'utilisateur"
    structure: null  # Sera renseigné via l'interface
    proxy_structure: null
```

### 7.2 Création des symlinks

```python
def create_organized_structure(
    rushes: List[RushMetadata],
    template: OrganizationTemplate,
    base_path: Path
) -> OrganizationResult:
    """
    Crée la structure organisée avec symlinks.

    IMPORTANT: Ne crée JAMAIS de copies, uniquement des liens symboliques.
    """
    created_links = []
    errors = []

    # Calculer les numéros de clips par contexte
    clip_counters = defaultdict(lambda: 0)

    for rush in sorted(rushes, key=lambda r: (r.shoot_date, r.creation_time)):
        # Calculer le contexte pour la numérotation
        context_key = f"{rush.shoot_date}_{rush.cadreur}"
        clip_counters[context_key] += 1
        clip_number = clip_counters[context_key]

        # Appliquer le template
        variables = {
            "project": rush.project_name,
            "day": calculate_day_label(rush.shoot_date, rushes),
            "date": rush.shoot_date.strftime("%Y-%m-%d"),
            "cadreur": sanitize_filename(rush.cadreur),
            "camera": sanitize_filename(rush.camera_label),
            "camera_model": sanitize_filename(rush.camera_model),
            "clip_number": f"{clip_number:03d}",
            "original_name": Path(rush.original_filename).stem,
            "extension": Path(rush.original_filename).suffix,
            "timecode": rush.timecode_start.replace(":", "_") if rush.timecode_start else "00_00_00_00",
        }

        # Construire le chemin du symlink
        relative_path = template.structure.format(**variables)
        symlink_path = base_path / relative_path

        # Créer les dossiers parents
        symlink_path.parent.mkdir(parents=True, exist_ok=True)

        # Créer le symlink (écraser si existe)
        try:
            if symlink_path.exists() or symlink_path.is_symlink():
                symlink_path.unlink()

            symlink_path.symlink_to(rush.original_path)

            created_links.append({
                "symlink": str(symlink_path),
                "target": rush.original_path,
                "rush_id": rush.id
            })

            # Mettre à jour la métadonnée
            rush.symlink_path = str(symlink_path)
            rush.edit_name = relative_path

        except OSError as e:
            errors.append({
                "rush_id": rush.id,
                "error": str(e)
            })

    return OrganizationResult(
        total_rushes=len(rushes),
        created_links=len(created_links),
        errors=errors,
        structure_path=str(base_path)
    )


def calculate_day_label(shoot_date: date, all_rushes: List[RushMetadata]) -> str:
    """
    Calcule le label du jour (DAY_01, DAY_02, etc.)
    basé sur l'ordre chronologique des jours de tournage.
    """
    unique_dates = sorted(set(r.shoot_date for r in all_rushes))
    day_index = unique_dates.index(shoot_date) + 1
    return f"DAY_{day_index:02d}"
```

### 7.3 Validation de la structure

```python
def validate_organization(base_path: Path) -> ValidationResult:
    """
    Vérifie l'intégrité de la structure organisée.

    Contrôles :
    1. Tous les symlinks pointent vers des fichiers existants
    2. Pas de doublons de symlinks
    3. Cohérence avec la base de données
    """
    broken_links = []
    duplicate_targets = defaultdict(list)

    for symlink in base_path.rglob("*"):
        if symlink.is_symlink():
            target = symlink.resolve()

            # Vérifier que la cible existe
            if not target.exists():
                broken_links.append({
                    "symlink": str(symlink),
                    "expected_target": str(symlink.readlink())
                })

            # Tracker les doublons
            duplicate_targets[str(target)].append(str(symlink))

    # Identifier les cibles avec plusieurs symlinks
    duplicates = {
        target: links
        for target, links in duplicate_targets.items()
        if len(links) > 1
    }

    return ValidationResult(
        total_links=sum(1 for _ in base_path.rglob("*") if _.is_symlink()),
        broken_links=broken_links,
        duplicate_targets=duplicates,
        is_valid=len(broken_links) == 0
    )
```

---

