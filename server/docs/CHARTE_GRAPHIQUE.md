# Charte Graphique O-GMIT

**Version:** 2.1.0
**Date:** 2025-12-23

---

## Palette v2.1.0 (Active)

| Brique | Couleur | bg-dark | bg-card | border | accent | accent-hover |
|--------|---------|---------|---------|--------|--------|--------------|
| **B0 Hub** | Gris neutre | `#1F1F1F` | `#2E2E2E` | `#3A3A3A` | `#545454` | `#454545` |
| **B1 Dash** | Vert | `#1E1F1E` | `#1F2E24` | `#2A3A30` | `#1D542F` | `#174023` |
| **B1 PWA** | Magenta (partenaire) | - | - | - | `#E4309B` | - |
| **B2 Prep** | Jaune/Or | `#1F1F1E` | `#2E2D1F` | `#3A392A` | `#54511D` | `#423F17` |
| **B3 Dash** | Bleu | `#1E1E1F` | `#1F252E` | `#2A3039` | `#1C3253` | `#152740` |
| **B3 PWA** | Bleu vif | `#1E1E1F` | `#1F252E` | `#2A3039` | `#3B82F6` | `#2563EB` |
| **B4 Edit** | Violet | `#1F1E1F` | `#2B1F2E` | `#372A3A` | `#491D54` | `#3A1743` |

### Couleurs semantiques communes

```css
--success: #10b981;
--warning: #f59e0b;
--error: #ef4444;
--info: #3b82f6;
```

---

## Calcul des couleurs derivees

- **card-hover**: card + 5% luminosite
- **border**: card + 10% luminosite
- **accent-hover**: accent - 15% luminosite

---

## Implementation Tailwind (Dashboards)

```javascript
// tailwind.config.js
colors: {
  'ogmit': {
    'bg': '#...',
    'card': '#...',
    'card-hover': '#...',
    'border': '#...',
    'text': '#e2e8f0',
    'text-muted': '#9ca3af',
    'accent': '#...',
    'accent-hover': '#...',
    'success': '#10b981',
    'warning': '#f59e0b',
    'error': '#ef4444',
    'info': '#3b82f6',
  }
}
```

---

## Implementation CSS (PWA)

```css
:root {
    --primary: #...;          /* accent vif */
    --primary-dark: #...;     /* accent-hover */
    --bg-dark: #...;
    --bg-card: #...;
    --bg-input: #...;         /* = border */
    --text: #e2e8f0;
    --text-muted: #9ca3af;
    --success: #10b981;
    --warning: #f59e0b;
    --danger: #ef4444;
    --info: #3b82f6;
}
```

---

## Titres et Icones

| Brique | Icone | Titre |
|--------|-------|-------|
| **B0 Hub** | 🚀 | Hub Gestion O-GMIT |
| **B1 Dashboard** | 💾 | Backup Dashboard |
| **B1 PWA** | 📤 | Web Upload |
| **B2 Prep** | 🎬 | Preparation |
| **B3 Notes Dash** | 📝 | Notes Dashboard |
| **B3 Notes PWA** | 📝 | Notes |
| **B4 Edit** | 🎞️ | Edit Dashboard |

---

## Historique

| Date | Version | Changements |
|------|---------|-------------|
| 2025-12-23 | **2.1.0** | Inversion B2/B3 - B2 jaune/or, B3 bleu |
| 2025-12-23 | 2.0.0 | Nouvelle palette unifiee 5 briques |
| 2025-12-21 | 1.0.0 | Creation initiale |

---

## Archive v2.0.0

| Brique | accent | bg-card | bg-dark |
|--------|--------|---------|---------|
| B2 Prep | `#1C3253` (bleu) | `#1F252E` | `#1E1E1F` |
| B3 Notes | `#54511D` (jaune) | `#2E2D1F` | `#1F1F1E` |
| B3 PWA | `#C9BF32` (jaune vif) | `#2E2D1F` | `#1F1F1E` |
