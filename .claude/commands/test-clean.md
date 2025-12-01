# Test Clean - Nettoyage complet pour tests

Nettoie le serveur O-GMIT pour des tests propres (supprime toutes les donnees et redémarre les services).

## Actions à effectuer

1. **Supprimer les données de test** sur le NAS :
   ```bash
   ssh nas-ogmit "rm -rf /volume1/O-GMIT_Data/*"
   ```

2. **Vider les données serveur** (tasks.json, SQLite, etc.) :
   ```bash
   ssh nas-ogmit "rm -f /volume1/O-GMIT_Server/data/tasks.json /volume1/O-GMIT_Server/data/tasks_archive.json /volume1/O-GMIT_Server/data/files_index.db /volume1/O-GMIT_Server/data/cards_registry.json /volume1/O-GMIT_Server/data/api.log"
   ```

3. **Redémarrer les containers Docker** :
   ```bash
   ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server ogmit-ui-server ogmit-pwa-server"
   ```

4. **Vérifier que les services sont OK** :
   ```bash
   ssh nas-ogmit "sudo /usr/local/bin/docker ps --format 'table {{.Names}}\t{{.Status}}'"
   ```

5. **Confirmer le nettoyage** en vérifiant :
   - tasks.json est vide ou inexistant
   - O-GMIT_Data est vide
   - API répond sur http://192.168.1.200:9000/api/health

## Note

Après le nettoyage, l'agent macOS doit être redémarré manuellement par l'utilisateur pour réinitialiser son état.
