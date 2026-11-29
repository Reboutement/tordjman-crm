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
ONLINE_OR_PRESENTIEL = "@en_ligne_ou_presentiel"  # tranché par les tags du contact (voir resolve)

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
	# Tranchées par le propriétaire (2026-11-29) : « En ligne », « Suivi des élèves » et « LEARNING » vont vers Formation.
	# « Accès envoyé » = la personne a accès à un ou plusieurs modules / formations ; « Terminé » = a suivi la formation.
	"en_ligne": {
		"Intéressé": (F, "Nouveau"), "Accès envoyé": (F, "Learning (en ligne)"), "Client actif": (F, "Learning (en ligne)"),
		"Upsell proposé": (F, "Learning (en ligne)"), "Terminé / Inactif": (F, "Learning (en ligne)"),
	},
	# Propositions du 2026-11-29, à valider (« propose-moi ») : cohérence avec les grades de la formation.
	"suivi_eleves": {
		"Intégration en cours": (F, "Inscrit (paiement reçu)"),
		"En formation active": (F, ONLINE_OR_PRESENTIEL),
		"En coaching individuel": (F, "Module complémentaire"),
		"En stage pratique": (F, "En formation (présentiel)"),
		"Certifié / Formation terminée": (F, "Praticien certifié"),
		"En suivi post-formation": (F, "Praticien certifié"),
		"En pause / en attente": (F, "À relancer (frigo)"),
	},
	# Pipeline chatbot IA : dissous en tags (docs/crm-structure.md, Reboutement/frenchbodyreset). Une opportunité n'existe
	# dans Prospection qu'au stade « lead chaud » ou « RDV pris ». Les stades sans opportunité sont des tags seulement.
	"chatbot_ia": {
		"Lead chaud": (P, "Intérêt identifié"), "RDV pris": (P, "Intérêt identifié"),
		"Campagne": (None, None), "Qualification": (None, None), "Conseiller demandé": (None, None),
		"Nurturing (froid)": (None, None), "Relance (tiède)": (None, None), "Inscription / payé": (None, None),
		"STOP": (None, None), "autres": (None, None),
	},
}

# Étiquettes ajoutées avec l'étape. Les trois premières sont documentées (docs/crm-structure.md) ; les autres bot_stage_*
# et formation_terminee / accompagnement_individuel sont des PROPOSITIONS en attente de validation.
BOT_STAGE_TAGS = {
	"Nurturing (froid)": "bot_stage_nurturing", "Relance (tiède)": "bot_stage_relance", "Lead chaud": "bot_stage_chaud",
	"Campagne": "bot_stage_campagne", "Qualification": "bot_stage_qualification",
	"Conseiller demandé": "bot_stage_conseiller_demande", "RDV pris": "bot_stage_rdv_pris",
	"Inscription / payé": "bot_stage_inscrit", "STOP": "bot_stage_stop", "autres": "bot_stage_autres",
}
EXTRA_TAGS = {
	("en_ligne", "Upsell proposé"): ("upsell_propose",),
	("en_ligne", "Terminé / Inactif"): ("formation_terminee",),
	("suivi_eleves", "En coaching individuel"): ("accompagnement_individuel",),
}
# L'étape GHL « STOP » du chatbot peut vouloir dire « ne plus me contacter » : tant que ce n'est pas tranché,
# toute automatisation doit exclure ce tag.
DO_NOT_CONTACT_UNTIL_CONFIRMED = ("bot_stage_stop",)
ONLINE_HINT_TAGS = ("intent_learning", "ex_learning")  # intérêt formation en ligne ; intent_training = stage, présentiel ou mixte

LOST_STAGE = {P: "Non pertinent / Perdu", S: "Perdu / sans suite", F: "Perdu / sans suite", B: "Perdu / sans suite"}


def _key(text: str) -> str:
	"""Compare sans emoji, accents, casse ni ponctuation superflue."""
	text = unicodedata.normalize("NFKD", text or "")
	text = "".join(c for c in text if not unicodedata.combining(c)).replace("’", "'")
	text = re.sub(r"[^\w/'()→ ]+", " ", text.casefold(), flags=re.UNICODE)
	return re.sub(r"\s+", " ", text).strip()


_INDEX = {pid: {_key(k): v for k, v in table.items()} for pid, table in _RAW.items()}


def resolve(ghl_pipeline_id: str, ghl_stage_name: str, ghl_status: str | None = None, contact_tags=()):
	"""Décision complète : {"pipeline", "stage", "status_name", "tags"}. pipeline vaut None pour un stade qui n'est
	qu'une étiquette (chatbot IA). Retourne None si la correspondance n'est pas tranchée (on ne devine pas)."""
	key = PIPELINE_IDS.get(ghl_pipeline_id, "")
	table = _INDEX.get(key)
	if table is None:
		return None
	target = table.get(_key(ghl_stage_name))
	if not target:
		return None
	pipeline, stage = target
	tags = list(EXTRA_TAGS.get((key, next((k for k in _RAW[key] if _key(k) == _key(ghl_stage_name)), "")), ()))
	if key == "chatbot_ia":
		tags.append(BOT_STAGE_TAGS[next(k for k in _RAW[key] if _key(k) == _key(ghl_stage_name))])
	if pipeline is None:
		return {"pipeline": None, "stage": None, "status_name": None, "tags": tags}
	if stage == ONLINE_OR_PRESENTIEL:
		stage = "Learning (en ligne)" if any(t in ONLINE_HINT_TAGS for t in contact_tags) else "En formation (présentiel)"
	if (ghl_status or "").lower() in ("lost", "abandoned"):
		stage = LOST_STAGE[pipeline]
	return {"pipeline": pipeline, "stage": stage, "status_name": pipelines.status_name(pipeline, stage), "tags": tags}


def map_stage(ghl_pipeline_id: str, ghl_stage_name: str, ghl_status: str | None = None, contact_tags=()):
	"""(pipeline, étape Frappe, nom complet du statut) ou None si non tranché ou si le stade n'est qu'une étiquette."""
	decision = resolve(ghl_pipeline_id, ghl_stage_name, ghl_status, contact_tags)
	if not decision or decision["pipeline"] is None:
		return None
	return decision["pipeline"], decision["stage"], decision["status_name"]


def unresolved_report(stage_pairs) -> dict:
	"""Compte, pour une liste de (pipeline_id, étape, statut), les étapes SANS décision. À montrer avant l'import."""
	out: dict = {}
	for pid, stage, status in stage_pairs:
		if resolve(pid, stage, status) is None:
			key = (PIPELINE_IDS.get(pid, pid), stage)
			out[key] = out.get(key, 0) + 1
	return out
