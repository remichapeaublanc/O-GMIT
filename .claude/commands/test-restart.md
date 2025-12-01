# Test Restart - Redémarrage des services (sans effacer l'historique)

Redémarre les services Docker O-GMIT pour appliquer des modifications de code, sans effacer les données existantes.

## Actions à effectuer

1. **Redémarrer les containers Docker** :
   ```bash
   ssh nas-ogmit "sudo /usr/local/bin/docker restart ogmit-api-server ogmit-ui-server ogmit-pwa-server"
   ```

2. **Vérifier que les services sont démarrés** :
   ```bash
   ssh nas-ogmit "sudo /usr/local/bin/docker ps --format 'table {{.Names}}\t{{.Status}}'"
   ```

3. **Vérifier les logs pour erreurs** :
   ```bash
   ssh nas-ogmit "sudo /usr/local/bin/docker logs ogmit-api-server --tail 20"
   ```

4. **Tester l'API** :
   ```bash
   curl -s http://192.168.1.200:9000/api/health
   ```

## Note

Les données (tasks.json, files_index.db, fichiers transférés) sont préservées.
