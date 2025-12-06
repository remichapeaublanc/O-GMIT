# Icônes PWA O-GMIT Notes

Ce dossier doit contenir les icônes suivantes :

- `icon-72.png` - Badge notifications (72x72)
- `icon-192.png` - Icône standard (192x192)
- `icon-512.png` - Icône haute résolution (512x512)

## Génération

Utiliser un outil comme https://favicon.io ou ImageMagick pour générer toutes les tailles à partir d'une image source.

```bash
# Exemple avec ImageMagick
convert icon-source.png -resize 72x72 icon-72.png
convert icon-source.png -resize 192x192 icon-192.png
convert icon-source.png -resize 512x512 icon-512.png
```
