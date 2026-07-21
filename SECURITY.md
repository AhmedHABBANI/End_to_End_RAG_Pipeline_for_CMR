# Sécurité

Ce projet est un prototype local. Les serveurs administrateur, utilisateur,
Qdrant et llama.cpp doivent rester liés à `127.0.0.1` tant qu'une couche
d'authentification et un déploiement durci ne sont pas disponibles.

Ne publiez jamais :

- de token Hugging Face ou GitHub ;
- de fichier `.env` réel ;
- de poids de modèles ;
- de corpus interne ou contenant des données personnelles ;
- de journaux susceptibles de contenir des chemins ou informations sensibles.

Pour signaler une vulnérabilité, utilisez un signalement privé GitHub auprès du
mainteneur plutôt qu'une issue publique.
