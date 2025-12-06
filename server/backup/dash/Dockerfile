# O-GMIT Dashboard React - Dockerfile
# Utilise le build pré-compilé (dist/)

FROM nginx:alpine

# Copier la config nginx personnalisée
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copier les fichiers buildés (pré-compilés localement)
COPY dist/ /usr/share/nginx/html/

# Fixer les permissions (problème avec copie depuis SMB)
RUN chmod -R 755 /usr/share/nginx/html/

# Exposer le port
EXPOSE 80

# Démarrer nginx
CMD ["nginx", "-g", "daemon off;"]
