"""Correspondance des étapes GHL -> pipelines Frappe, pour l'import des opportunités et le miroir. Sans Frappe.
Règle du propriétaire (2026-11-29) : la structure Frappe fait foi ; en cas de doute on NE DEVINE PAS : l'étape reste
non résolue (None) et le rapport d'import la liste. Les noms d'étapes GHL viennent de get-pipelines (2026-11-29)."""
import re
import unicodedata

from tordjman_crm import pipelines

# Identifiants des pipelines GHL (lus dans le compte le 2026-11-29).
PIPELINE_IDS = {
	"6ER6E51zLltXKpNOXbal": "bdr",
	"zGoR8UxFSEwo6NxxT91g": "suivi_eleves",
	"oMNzmdgsypBIZ8hf1QHY": "webinaire",
	"GEV3huwwB4emUKtrFl33": "interv_pro",
	"aV8diQqVqgMjkfDIJgmO": "learning",
	"bodIS0A9ChjadjUFXY9U": "chatbot_ia",
	"cfM8ylIv3RM8htrJw5IY": "prospection",
	"On2w1vxTEb6iahPEDUVk": "seances",
	"mQqrin4Q5cw5wBFWEwNK": "transmission",
	"ifQYHUEOsGGW57Y4BdWp": "en_ligne",
}

F, P, S, B = "Formation", "Prospection", "Séances", "B2B"
IDENT = None  # « même nom que l'étape GHL »

# (clé du pipeline GHL, étape GHL normalisée) -> (pipeline Frappe, étape Frappe). Seules les correspondances
# validées par le propriétaire ou documentées dans le dépôt y figurent.
_RAW = {
	"seances": {s: (S, s) for s in ("Nouveau lead", "Contact pris", "RDV proposé", "RDV confirmé", "Séance réalisée", "Perdu / sans suite")},
	"prospection": {s: (P, s) for s in ("Nouveau", "À qualifier", "Contacté", "Intérêt identifié", "À relancer", "Non pertinent / Perdu")},
	"interv_pro": {s: (B, s) for s in ("Nouveau contact pro", "Échange en cours", "Devis envoyé", "Intervention validée")},
	"transmission": {
		"À qualifier": (F, "Nouveau"), "Échange avec Gwladys": (F, "Nouveau"),
		"Créneau proposé": (F, "RDV pédagogique confirmé"),
		"Inscrit (paiement reçu)": (F, "Inscrit (paiement reçu)"),
		"En formation (présentiel)": (F, "En formation (présentiel)"),
		"Learning (en ligne)": (F, "Learning (en ligne)"),
		"Praticien certifié": (F, "Praticien certifié"),
		"Formation formateur (en cours)": (F, "Formation formateur (en cours)"),
		"Formateur certifié": (F, "Formateur certifié"),
		"Apporteur d'affaires": (F, "Apporteur d'affaires"),
		"Terminé / Perdu": (F, "Perdu / sans suite"),
	},
	"bdr": {
		"RDV à valider / à confirmer": (F, "RDV pédagogique confirmé"), "APL Stratégique": (F, "RDV pédagogique confirmé"),
		"FUP (suivi post appel)": (F, "Conseil donné"), "Facture envoyée": (F, "Conseil donné"),
		"Client → formation": (F, "Inscrit (paiement reçu)"), "RDV no-show": (F, "Absent / annulé"),
		"Frigo / Pas maintenant": (F, "À relancer (frigo)"), "Refusé": (F, "Perdu / sans suite"),
	},
	"webinaire": {
		"Inscrit Webinaire": (P, "Intérêt identifié"), "Présent au Live / Replay": (P, "Intérêt identifié"),
		"RDV Découverte Programmé": (F, "RDV pédagogique confirmé"), "Acompte envoyé": (F, "RDV pédagogique confirmé"),
		"Frigo": (F, "À relancer (frigo)"),
	},
	"learning": {"Nouveaux client": (F, "Learning (en ligne)")},
	# Tranchées par le propriétaire : « En ligne », « Suivi des élèves » et « LEARNING » vont vers Formation.
	# Les étapes ci-dessous sont les seules sans ambiguïté ; le reste est volontairement absent (voir UNRESOLVED).
	"en_ligne": {"Intéressé": (F, "Nouveau"), "Client actif": (F, "Learning (en ligne)")},
	"suivi_eleves": {
		"Intégration en cours": (F, "Inscrit (paiement reçu)"), "En stage pratique": (F, "En formation (présentiel)"),
		"Certifié / Formation terminée": (F, "Praticien certifié"),
	},
	# Pipeline chatbot IA : volontairement vide, voir UNRESOLVED (le dépôt prévoit de le dissoudre en tags).
	"chatbot_ia": {},
}

UNRESOLVED = {
	"chatbot_ia": "toutes les étapes : dissoudre en tags bot_stage_* (docs/crm-structure.md) ou étapes de Prospection ?",
	"en_ligne": ("Accès envoyé", "Upsell proposé", "Terminé / Inactif"),
	"suivi_eleves": ("En formation active", "En coaching individuel", "En suivi post-formation", "En pause / en attente"),
}

LOST_STAGE = {P: "Non pertinent / Perdu", S: "Perdu / sans suite", F: "Perdu / sans suite", B: "Perdu / sans suite"}


def _key(text: str) -> str:
	"""Compare sans emoji, accents, casse ni ponctuation superflue."""
	text = unicodedata.normalize("NFKD", text or "")
	text = "".join(c for c in text if not unicodedata.combining(c)).replace("’", "'")
	text = re.sub(r"[^\w/'()→ ]+", " ", text.casefold(), flags=re.UNICODE)
	return re.sub(r"\s+", " ", text).strip()


_INDEX = {pid: {_key(k): v for k, v in table.items()} for pid, table in _RAW.items()}


def map_stage(ghl_pipeline_id: str, ghl_stage_name: str, ghl_status: str | None = None):
	"""(pipeline, étape Frappe, nom complet du statut) ou None si la correspondance n'est pas tranchée.
	Un statut GHL « lost » ou « abandoned » envoie l'opportunité à l'étape « perdu » du pipeline cible."""
	table = _INDEX.get(PIPELINE_IDS.get(ghl_pipeline_id, ""))
	if not table:
		return None
	target = table.get(_key(ghl_stage_name))
	if not target:
		return None
	pipeline, stage = target
	if (ghl_status or "").lower() in ("lost", "abandoned"):
		stage = LOST_STAGE[pipeline]
	return pipeline, stage, pipelines.status_name(pipeline, stage)


def unresolved_report(stage_pairs) -> dict:
	"""Compte, pour une liste de (pipeline_id, étape, statut), les étapes sans correspondance. À montrer avant l'import."""
	out: dict = {}
	for pid, stage, status in stage_pairs:
		if map_stage(pid, stage, status) is None:
			key = (PIPELINE_IDS.get(pid, pid), stage)
			out[key] = out.get(key, 0) + 1
	return out
