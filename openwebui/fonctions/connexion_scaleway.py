"""
title: Connexion Scaleway
description: Transmet les demandes aux modèles Scaleway par la connexion d'Open WebUI et
  remplace les erreurs du fournisseur (clé refusée, quota, panne) par un message clair en
  français.
version: 1.0.0
"""

# Fonction « pipe » d'Open WebUI (research.md R14, contracts/configuration-openwebui.md).
# Les assistants sont construits sur les modèles « connexion_scaleway.<modèle> » ; la pipe
# rappelle la connexion Scaleway d'Open WebUI (même clé, même traitement des images et du flux)
# et ne fait que traduire ses erreurs, qu'Open WebUI affiche sinon telles quelles, en anglais
# (cas limite de la spec : « un message clair s'affiche »). Aucun appel réseau propre, aucune
# clé lue ici. La fonction pure message_erreur est testée hors d'Open WebUI
# (tests/test_connexion_scaleway.py).

import json

try:  # Open WebUI fournit pydantic ; les tests tournent sans.
    from pydantic import BaseModel
except ImportError:  # pragma: no cover

    class BaseModel:
        pass


MODELES = ("mistral-medium-3.5-128b", "mistral-small-3.2-24b-instruct-2506")

ATTENTE = "Patientez une minute, puis relancez votre demande"
FORMATEUR = "si le problème persiste, prévenez le formateur"
REFERENCE = "les réponses de référence du jeu d'exemple restent consultables"


class ErreurModele(Exception):
    """Erreur du fournisseur, reformulée pour un participant."""


def _detail(contenu):
    """Message d'erreur du fournisseur (JSON OpenAI ou texte brut), pour le formateur."""
    if isinstance(contenu, (bytes, bytearray)):
        contenu = contenu.decode("utf-8", "replace")
    if isinstance(contenu, str):
        try:
            contenu = json.loads(contenu)
        except ValueError:
            return contenu.strip()[:200]
    if isinstance(contenu, dict):
        erreur = contenu.get("error", contenu)
        if isinstance(erreur, dict):
            return str(erreur.get("message") or erreur.get("detail") or "")[:200]
        return str(erreur)[:200]
    return str(contenu or "")[:200]


def message_erreur(code, contenu=None):
    """Message en français selon le code HTTP du fournisseur (None : pas de réponse)."""
    detail = _detail(contenu)
    suffixe = f" (détail pour le formateur : HTTP {code}, {detail})" if detail else ""
    if code in (401, 403):
        texte = (
            "Le modèle est inaccessible : la clé d'accès Scaleway est refusée (clé invalide, "
            f"ou expirée après la fin de la session). Prévenez le formateur ; {REFERENCE}."
        )
    elif code == 429:
        texte = (
            "Le quota du modèle est atteint (trop de demandes en même temps). "
            f"{ATTENTE} ; {FORMATEUR}."
        )
    elif code is None or code >= 500:
        texte = (
            "Le service de modèles de Scaleway ne répond pas pour le moment. "
            f"{ATTENTE} ; {FORMATEUR}, qui peut proposer l'Assistant de secours."
        )
    elif code == 413:
        texte = (
            "La demande est trop volumineuse pour le modèle (document ou image trop lourd). "
            "Réduisez le document ou découpez la demande."
        )
    else:
        texte = f"Le modèle a refusé la demande ; {FORMATEUR}."
    return texte + suffixe


def _modele_scaleway(identifiant):
    """« connexion_scaleway.mistral-… » -> « mistral-… »."""
    return identifiant.split(".", 1)[1] if "." in identifiant else identifiant


class Pipe:
    class Valves(BaseModel):
        pass

    def __init__(self):
        self.type = "manifold"
        self.valves = self.Valves()

    def pipes(self):
        return [{"id": m, "name": m} for m in MODELES]

    async def pipe(self, body, __user__, __request__):
        # Imports d'Open WebUI v0.13.5 (image figée par empreinte) : seulement à l'exécution.
        from fastapi import HTTPException
        from open_webui.models.users import UserModel
        from open_webui.routers import openai

        demande = dict(body, model=_modele_scaleway(body.get("model", "")))
        utilisateur = UserModel(**{k: v for k, v in __user__.items() if k != "valves"})
        try:
            if demande["model"] not in (
                getattr(__request__.app.state, "OPENAI_MODELS", None) or {}
            ):
                await openai.get_all_models(__request__, user=utilisateur)
            reponse = await openai.generate_chat_completion(__request__, demande, utilisateur)
        except HTTPException as erreur:
            raise ErreurModele(message_erreur(erreur.status_code, erreur.detail)) from None
        except OSError as erreur:  # réseau (aiohttp.ClientError hérite d'OSError pour la plupart)
            raise ErreurModele(message_erreur(None, str(erreur))) from None
        code = getattr(reponse, "status_code", 200)
        if code >= 400:
            raise ErreurModele(message_erreur(code, getattr(reponse, "body", b"")))
        if isinstance(reponse, dict) and "error" in reponse:
            raise ErreurModele(message_erreur(None, reponse))
        return reponse
