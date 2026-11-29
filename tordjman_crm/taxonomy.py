"""Tags canoniques et règles d'orthographe. Source : docs/crm-reference-for-tajfine.md. Sans dépendance à Frappe."""

# Orthographe exacte, avec les underscores. `source-site-premium` est la seule exception à tirets.
CANONICAL_TAGS = (
	"source-site-premium",
	"intent_training",
	"intent_private_session",
	"intent_partnership",
	"status_prospect",
	"status_customer",
	"priority_cold",
	"priority_warm",
	"priority_hot",
	"lang_fr",
	"lang_es",
	"lang_en",
	"campaign_hotels_resorts",
	"campaign_training",
	"campaign_private_sessions",
	"campaign_spas_institutes",
	"geo_country_mexique",
	"geo_city_mexico_city",
	"segment_hotel",
	"segment_villa",
	"segment_spa",
	"segment_praticien",
	"human_takeover_needed",
	# Ajouts documentés dans Reboutement/frenchbodyreset docs/tags-taxonomy.md (2026-07-23 à 2026-08-26), snake_case uniquement.
	"channel_email", "channel_whatsapp",
	"geo_island_guadeloupe", "geo_island_martinique", "geo_island_saint_martin", "geo_island_saint_barthelemy",
	"geo_city_sayulita", "geo_territory_french_guiana",
	"campaign_conciergeries_yachts", "campaign_conciergerie_vip", "campaign_mini_workshops",
	"campaign_conciergeries_villas", "campaign_practitioner_training", "campaign_yachting", "campaign_monitoring",
	"segment_yachting", "segment_b2c_premium", "segment_retraite", "segment_wellness",
	"reoriente_praticien_reseau", "sans_reponse_24h", "payment_cash_onsite",
)

# Tags dont dépend la production GHL : jamais renommés, jamais supprimés, jamais écrasés par un import ou un miroir.
# `client_booked` arrête toutes les relances dès qu'une réservation valide existe : toute automatisation du nouveau
# CRM doit le respecter avant d'envoyer quoi que ce soit.
PROTECTED_TAGS = ("client_booked", "reactivation_session_fr", "a_supprimer_test_technique")

# Reste en suspens (à trancher par le propriétaire) : intent_learning (120 contacts) est cité comme actif par
# tags-taxonomy.md, mais formation-app/CLAUDE.md le déclare erreur de saisie à corriger.

# Écritures explicitement interdites par la référence.
FORBIDDEN_TAGS = (
	"intent-training",
	"intent training",
	"segment-hotel",
	"intent_mini_stage",
)

INTENT_TAGS = ("intent_training", "intent_private_session", "intent_partnership")


def _norm(name: str) -> str:
	return name.strip().lower().replace("-", "_").replace(" ", "_")


_CANON_BY_NORM = {_norm(tag): tag for tag in CANONICAL_TAGS}


def check_tag(name: str) -> tuple[bool, str, str | None]:
	"""Retourne (ok, raison, suggestion). Un tag inconnu mais non ambigu reste accepté : seuls les tags
	interdits et les variantes à tiret ou à espace d'un tag canonique sont refusés."""
	if name in FORBIDDEN_TAGS:
		canon = _CANON_BY_NORM.get(_norm(name))
		return False, f"Tag interdit : « {name} »", canon
	canon = _CANON_BY_NORM.get(_norm(name))
	if canon and name != canon:
		return False, f"Écriture non canonique : « {name} »", canon
	return True, "", None
