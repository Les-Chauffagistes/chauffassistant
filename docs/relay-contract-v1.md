# Contrat de relais v1

Source de référence à la séparation : `ChauffAssistant@666459a`, `backend/chauffassistant/models/protocol.py`.
SHA-256 de cette source : `08b1dfaef6e61c81964e43b094e03a9dc89d5154142c7a9eb50ee742201a8756`.

Le serveur local et le cloud conservent chacun un snapshot du protocole et ses tests, pour se construire sans checkout ni package applicatif voisin. Ce petit contrat wire est indépendant du nom du package Python. Les évolutions doivent rester compatibles avec les agents v1 déjà installés ; toute modification de l’allowlist, des bornes ou des enveloppes doit être testée et reportée dans les deux dépôts. Les clients mobile et web utilisent HTTP, pas les imports Python internes.

Ne pas créer de dépendance Git du cloud vers le serveur local. Si le protocole devient plus important, le publier dans une bibliothèque commune versionnée après accord de ses mainteneurs.
