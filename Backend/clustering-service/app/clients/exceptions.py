
class ServiceDistantErreur(Exception):
    """Erreur de communication avec un autre microservice."""

    status_code = 500

    def __init__(self, service: str, message: str):
        self.service = service
        self.message = message
        super().__init__(f"[{service}] {message}")


class RessourceIntrouvable(ServiceDistantErreur):
    """Le profil demandé n'existe pas."""

    status_code = 404


class ServiceIndisponible(ServiceDistantErreur):
    """Le service distant est indisponible."""

    status_code = 503


class ReponseInvalide(ServiceDistantErreur):
    """La réponse du service distant est invalide."""

    status_code = 502
