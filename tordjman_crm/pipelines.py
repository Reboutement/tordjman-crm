"""Les quatre pipelines voulus par le propriétaire (2026-11-07) : Prospection, Séances, Formation, B2B.
Pipelines et étapes. Frappe CRM n'a pas d'objet pipeline : chaque étape est un « CRM Deal Status » dont le
nom est « <Pipeline> – <Étape> » (tiret demi-cadratin, convention déjà présente sur les préproductions).
Prospection reprend les étapes de GHL du 2026-11-01 ; Séances, Formation et B2B validés par le propriétaire le 2026-11-28 (ajouts : Contact pris, Absent / annulé, À relancer (frigo), grades de la formation). Sans dépendance à Frappe."""

SEP = " – "

# (étape, type Frappe CRM, couleur Frappe CRM). Les types Won / Lost / On Hold sont des hypothèses à valider.
PIPELINES: dict[str, tuple[tuple[str, str, str], ...]] = {
	"Prospection": (
		("Nouveau", "Open", "gray"),
		("À qualifier", "Open", "gray"),
		("Contacté", "Ongoing", "orange"),
		("Intérêt identifié", "Ongoing", "blue"),
		("À relancer", "Ongoing", "yellow"),
		("Non pertinent / Perdu", "Lost", "red"),
	),
	"Séances": (
		("Nouveau lead", "Open", "gray"),
		("Contact pris", "Ongoing", "orange"),
		("RDV proposé", "Ongoing", "blue"),
		("RDV confirmé", "Ongoing", "green"),
		("Séance réalisée", "Won", "teal"),
		("Absent / annulé", "On Hold", "yellow"),  # jamais compté comme chiffre d'affaires réalisé
		("Perdu / sans suite", "Lost", "red"),
	),
	# Avant-vente (Nouveau -> Conseil donné), puis la montée en grade de l'élève. Noms repris de la structure déjà en
	# place dans GHL (pipeline Transmission) ; « Module complémentaire » est ajouté à la demande du propriétaire.
	"Formation": (
		("Nouveau", "Open", "gray"),
		("RDV pédagogique confirmé", "Ongoing", "green"),
		("Absent / annulé", "On Hold", "yellow"),
		("Conseil donné", "Ongoing", "blue"),
		("À relancer (frigo)", "Ongoing", "yellow"),
		("Inscrit (paiement reçu)", "Won", "teal"),
		("En formation (présentiel)", "Won", "blue"),
		("Learning (en ligne)", "Won", "blue"),
		("Praticien certifié", "Won", "orange"),
		("Module complémentaire", "Won", "green"),
		("Formation formateur (en cours)", "Won", "orange"),
		("Formateur certifié", "Won", "green"),
		("Apporteur d'affaires", "Won", "teal"),
		("Perdu / sans suite", "Lost", "red"),
	),
	"B2B": (
		("Nouveau contact pro", "Open", "gray"),
		("Échange en cours", "Ongoing", "orange"),
		("Devis envoyé", "Ongoing", "blue"),
		("Intervention validée", "Won", "green"),
		("Perdu / sans suite", "Lost", "red"),
	),
}

# Intention (valeur du champ) -> tag d'intention. Seules les trois premières lignes sont documentées ;
# Workshop et Hospitality Partner sont des hypothèses (à valider par le propriétaire).
INTENTION_TO_TAG = {
	"Private Session": "intent_private_session",
	"Training": "intent_training",
	"Workshop": "intent_training",  # hypothèse
	"Hospitality Partner": "intent_partnership",
	"Partnership": "intent_partnership",
	"Other": None,
}

TAG_TO_PIPELINE = {
	"intent_private_session": "Séances",
	"intent_training": "Formation",
	"intent_partnership": "B2B",
}

DEFAULT_PIPELINE = "Prospection"


def status_name(pipeline: str, stage: str) -> str:
	return f"{pipeline}{SEP}{stage}"


def all_statuses() -> list[dict]:
	rows = []
	for pipeline, stages in PIPELINES.items():
		for position, (stage, typ, color) in enumerate(stages, start=1):
			rows.append(
				{"name": status_name(pipeline, stage), "pipeline": pipeline, "stage": stage,
				 "type": typ, "color": color, "position": position}
			)
	return rows


_BY_NAME = {row["name"]: row for row in all_statuses()}


def pipeline_of_status(status: str | None) -> str | None:
	row = _BY_NAME.get(status or "")
	return row["pipeline"] if row else None


def first_status(pipeline: str) -> str:
	return status_name(pipeline, PIPELINES[pipeline][0][0])


def route_pipeline(intention: str | None, tags: list[str] | tuple[str, ...] = ()) -> str:
	"""Un contact ne reste jamais dans deux pipelines : l'intention du formulaire décide ; sinon les tags
	d'intention, s'il n'y en a qu'un ; en cas de conflit ou d'absence, Prospection (revue humaine)."""
	via_field = INTENTION_TO_TAG.get(intention or "")
	if via_field:
		return TAG_TO_PIPELINE[via_field]
	intents = {t for t in tags if t in TAG_TO_PIPELINE}
	if len(intents) == 1:
		return TAG_TO_PIPELINE[next(iter(intents))]
	return DEFAULT_PIPELINE


def tag_for_intention(intention: str | None) -> str | None:
	return INTENTION_TO_TAG.get(intention or "")


# Formulaires du site -> intention. « infos » et « contact » n'imposent rien : l'intention vient des champs ou des tags,
# sinon le contact va en Prospection pour revue humaine. Un type inconnu n'impose rien non plus.
FORM_TYPES = {
	"contact": None,
	"infos": None,
	"demande_seance": "Private Session",
	"seance": "Private Session",
	"demande_stage": "Training",
	"rdv_pedagogique": "Training",
}


def intention_for_form(form: str | None) -> str | None:
	return FORM_TYPES.get((form or "").strip().lower())
