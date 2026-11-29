"""Tests de la logique pure (sans Frappe) : python -m unittest discover -s . -t .. depuis tordjman_crm/."""
import re
import unittest
from pathlib import Path

from tordjman_crm import fields, ghl_import, ghl_opps, ghl_pipelines, ghl_sync, pipelines, taxonomy, team, whatsapp

FIELD_TYPES = {"Data", "Small Text", "Long Text", "Int", "Check", "Date", "Datetime", "Select", "Section Break"}
REFERENCE = next((p / "docs" / "crm-reference-for-tajfine.md" for p in Path(__file__).resolve().parents
                  if (p / "docs" / "crm-reference-for-tajfine.md").exists()), None)


class TaxonomyTests(unittest.TestCase):
	def test_canonical_tags_are_accepted(self):
		for tag in taxonomy.CANONICAL_TAGS:
			self.assertTrue(taxonomy.check_tag(tag)[0], tag)

	def test_forbidden_and_dashed_variants_are_refused_with_a_suggestion(self):
		self.assertEqual(taxonomy.check_tag("intent-training"), (False, "Tag interdit : « intent-training »", "intent_training"))
		self.assertEqual(taxonomy.check_tag("intent training")[2], "intent_training")
		self.assertEqual(taxonomy.check_tag("segment-hotel")[2], "segment_hotel")
		self.assertFalse(taxonomy.check_tag("intent_mini_stage")[0])
		self.assertEqual(taxonomy.check_tag("Lang-FR")[2], "lang_fr")

	def test_the_dashed_exception_is_kept(self):
		self.assertTrue(taxonomy.check_tag("source-site-premium")[0])
		self.assertEqual(taxonomy.check_tag("source_site_premium")[2], "source-site-premium")

	def test_unknown_tags_are_left_alone(self):
		self.assertTrue(taxonomy.check_tag("ex_bdr_fup")[0])
		self.assertTrue(taxonomy.check_tag("geo_island_guadeloupe")[0])


class PipelineTests(unittest.TestCase):
	def test_status_names_are_unique_and_prefixed(self):
		names = [row["name"] for row in pipelines.all_statuses()]
		self.assertEqual(len(names), len(set(names)))
		for row in pipelines.all_statuses():
			self.assertTrue(row["name"].startswith(row["pipeline"] + pipelines.SEP))

	def test_every_pipeline_starts_open_and_types_are_valid(self):
		for name, stages in pipelines.PIPELINES.items():
			self.assertEqual(stages[0][1], "Open", name)
			for stage, typ, color in stages:
				self.assertIn(typ, {"Open", "Ongoing", "On Hold", "Won", "Lost"}, stage)
				self.assertIn(color, {"gray", "blue", "green", "red", "pink", "orange", "amber", "yellow", "cyan", "teal", "violet", "purple", "black"}, stage)

	def test_the_four_pipelines_wanted_by_the_owner(self):
		self.assertEqual(list(pipelines.PIPELINES), ["Prospection", "Séances", "Formation", "B2B"])
		self.assertEqual({k: len(v) for k, v in pipelines.PIPELINES.items()},
		                 {"Prospection": 6, "Séances": 7, "Formation": 14, "B2B": 5})

	def test_every_working_pipeline_ends_with_a_lost_stage(self):
		for name in ("Séances", "Formation", "B2B"):
			self.assertEqual(pipelines.PIPELINES[name][-1][1], "Lost", name)

	def test_the_pipeline_select_follows_the_pipelines(self):
		options = fields.deal_only_definitions()[0]["options"].split("\n")[1:]
		self.assertEqual(options, list(pipelines.PIPELINES))

	def test_routing(self):
		self.assertEqual(pipelines.route_pipeline("Private Session"), "Séances")
		self.assertEqual(pipelines.route_pipeline("Training"), "Formation")
		self.assertEqual(pipelines.route_pipeline("Partnership"), "B2B")
		self.assertEqual(pipelines.route_pipeline("Hospitality Partner"), "B2B")
		self.assertEqual(pipelines.route_pipeline("Other"), "Prospection")
		self.assertEqual(pipelines.route_pipeline(None, ["intent_private_session"]), "Séances")
		self.assertEqual(pipelines.route_pipeline(None, ["lang_fr"]), "Prospection")

	def test_conflicting_intents_go_to_human_review_not_to_two_pipelines(self):
		self.assertEqual(pipelines.route_pipeline(None, ["intent_training", "intent_private_session"]), "Prospection")

	def test_the_field_beats_the_tags(self):
		self.assertEqual(pipelines.route_pipeline("Training", ["intent_private_session"]), "Formation")

	def test_lookup_helpers(self):
		self.assertEqual(pipelines.first_status("Séances"), "Séances – Nouveau lead")
		self.assertEqual(pipelines.pipeline_of_status("Formation – Inscrit (paiement reçu)"), "Formation")
		self.assertIsNone(pipelines.pipeline_of_status("Won"))
		self.assertIsNone(pipelines.pipeline_of_status(None))


class FieldTests(unittest.TestCase):
	def test_fieldnames_are_unique_prefixed_and_short(self):
		names = [d["fieldname"] for d in fields.definitions() + fields.deal_only_definitions()]
		self.assertEqual(len(names), len(set(names)))
		for name in names:
			self.assertTrue(name.startswith("tj_"), name)
			self.assertLessEqual(len(name), 60, name)

	def test_types_are_known_and_selects_have_options(self):
		for d in fields.definitions() + fields.deal_only_definitions() + list(fields.CONTACT_CONSERVATION_FIELDS):
			self.assertIn(d["fieldtype"], FIELD_TYPES, d["fieldname"])
			if d["fieldtype"] == "Select":
				self.assertTrue(d["options"].startswith("\n"), d["fieldname"])

	def test_intention_values_are_exactly_the_six_documented_ones(self):
		self.assertEqual(fields.INTENTION_VALUES,
		                 ("Private Session", "Training", "Workshop", "Hospitality Partner", "Partnership", "Other"))

	def test_conservation_fields_keep_the_names_created_on_28_october(self):
		names = {d["fieldname"] for d in fields.CONTACT_CONSERVATION_FIELDS}
		self.assertTrue({"custom_ghl_contact_id", "custom_ghl_source", "custom_ghl_created_at", "custom_ghl_updated_at",
		                 "custom_ghl_first_attribution", "custom_ghl_last_attribution", "custom_ghl_payload"} <= names)

	def test_side_panel_fields_exist(self):
		defined = {d["fieldname"] for d in fields.definitions()}
		self.assertTrue(set(fields.side_panel_fieldnames()) <= defined)

	def test_the_core_is_exactly_the_fourteen_validated_fields(self):
		labels = [row[0] for row in fields.BUSINESS_FIELDS]
		self.assertEqual(len(labels), 14)
		self.assertEqual(labels[:11], ["Intention", "Main Objective", "Timing / Urgency", "Current Location", "Chosen Format",
		                              "Session Location Preference", "Pre-Session Notes", "Form Language", "Marketing Consent",
		                              "Known Contraindication", "Prior Experience"])
		self.assertEqual(labels[11:], ["Company / Establishment", "Establishment Type", "Role / Function"])
		for dropped in ("Qualification Score", "Webinar Date", "Main Obstacle", "Internal Notes", "Number of Participants"):
			self.assertNotIn(dropped, labels)

	@unittest.skipUnless(REFERENCE, "docs/crm-reference-for-tajfine.md introuvable")
	def test_every_label_comes_from_the_reference_document(self):
		text = REFERENCE.read_text(encoding="utf-8")
		block = re.search(r"## Existing GHL Fields\s+```text\n(.*?)```", text, re.S).group(1)
		documented = {line.strip() for line in block.splitlines() if line.strip()}
		self.assertTrue({row[0] for row in fields.BUSINESS_FIELDS} - {"Intention"} <= documented)


if __name__ == "__main__":
	unittest.main()


class WhatsappTests(unittest.TestCase):
	CLOUD = {"entry": [{"changes": [{"value": {
		"contacts": [{"wa_id": "33612345678", "profile": {"name": "Test"}}],
		"messages": [{"from": "33612345678", "text": {"body": "Bonjour"},
		              "referral": {"source_id": "120246537594180068", "ctwa_clid": "AbC", "headline": "Réservez", "source_type": "ad"}}]}}]}]}

	def test_cloud_api_referral_is_extracted(self):
		ev = whatsapp.extract_events(self.CLOUD)[0]
		self.assertEqual(ev["phone"], "+33612345678")
		self.assertEqual(ev["ad"]["ad_id"], "120246537594180068")
		self.assertEqual(ev["ad"]["click_id"], "AbC")

	def test_organic_message_has_no_ad(self):
		ev = whatsapp.extract_events({"phone": "0033 6 12 34 56 78", "text": "salut"})[0]
		self.assertEqual(ev["ad"], {})
		self.assertEqual(ev["phone"], "+0033612345678")

	def test_invalid_phone_is_skipped(self):
		self.assertEqual(whatsapp.extract_events({"phone": "abc"}), [])

	def test_ad_fields_are_ascii_frappe_fieldnames(self):
		names = [d["fieldname"] for d in fields.definitions()]
		for n in ("tj_canal_d_entree", "tj_pub_meta_id", "tj_clic_pub_id", "tj_titre_de_la_pub", "tj_url_source"):
			self.assertIn(n, names)
		self.assertTrue(all(n.isascii() for n in names))


class ApiResultShapeTests(unittest.TestCase):
	def test_plan_never_overwrites_the_result_status(self):
		"""Régression : le plan portait une clé « status » (l'étape) qui écrasait le statut du résultat."""
		import ast
		src = (Path(__file__).resolve().parents[1] / "api.py").read_text(encoding="utf-8")
		for node in ast.walk(ast.parse(src)):
			if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "plan" for t in node.targets):
				keys = [k.value for k in node.value.keys if isinstance(k, ast.Constant)]
				self.assertNotIn("status", keys)
				self.assertIn("stage", keys)


class GhlImportTests(unittest.TestCase):
	CSV = ("Contact Id,First Name,Last Name,Phone,Email,Business Name,Created,Last Activity,Tags,Source\n"
	       "a1,Ana,Lopez,+33 6 12 34 56 78,ANA@Example.com,,2026-11-01 10:00:00,2026-11-02 11:00:00,\"intent-training, lang_fr, intent_mini_stage\",WhatsApp\n"
	       ",Sans,Id,+33600000000,,,,,,\n"
	       "a2,,,,,,,,,\n"
	       "a3,,Dupont,,d@x.fr,,,,,\n"
	       "a1,Doublon,Id,+33611111111,,,,,,\n")

	def test_dashed_tags_are_normalized_and_forbidden_ones_dropped(self):
		kept, dropped = ghl_import.normalize_tags("intent-training, lang_fr, intent_mini_stage, intent_training")
		self.assertEqual(kept, ["intent_training", "lang_fr"])
		self.assertEqual(dropped, ["intent_mini_stage"])

	def test_export_is_parsed_without_losing_or_duplicating_contacts(self):
		contacts, skipped = ghl_import.read_export(self.CSV)
		self.assertEqual([c["ghl_id"] for c in contacts], ["a1", "a3"])
		self.assertEqual(skipped, 3)  # sans identifiant, sans e-mail ni téléphone, doublon
		self.assertEqual(contacts[0]["email"], "ana@example.com")
		self.assertEqual(contacts[0]["phone"], "+33612345678")
		self.assertEqual(contacts[0]["created"], "2026-11-01 10:00:00")
		self.assertEqual(contacts[1]["first_name"], "Dupont")  # prénom absent : jamais de first_name vide

	def test_unparseable_date_does_not_drop_the_contact(self):
		self.assertIsNone(ghl_import.parse_date("n'importe quoi"))

	def test_summary_counts_unsubscribed(self):
		contacts, skipped = ghl_import.read_export(self.CSV)
		self.assertEqual(ghl_import.summarize(contacts, skipped, {"a3"})["desabonnes_email"], 1)


class FormTypesAndTeamTests(unittest.TestCase):
	def test_each_form_type_routes_to_the_expected_pipeline(self):
		self.assertEqual(pipelines.route_pipeline(pipelines.intention_for_form("demande_seance")), "Séances")
		self.assertEqual(pipelines.route_pipeline(pipelines.intention_for_form("rdv_pedagogique")), "Formation")
		self.assertEqual(pipelines.route_pipeline(pipelines.intention_for_form("demande_stage")), "Formation")
		self.assertEqual(pipelines.route_pipeline(pipelines.intention_for_form("infos")), "Prospection")
		self.assertEqual(pipelines.route_pipeline(pipelines.intention_for_form("inconnu")), "Prospection")

	def test_gwladys_has_only_the_commercial_role_and_gregory_everything(self):
		self.assertEqual(team.roles_for("gwladys"), ("Sales User",))
		self.assertIn("System Manager", team.roles_for("gregory"))


class GhlPipelineMappingTests(unittest.TestCase):
	SEANCES = "On2w1vxTEb6iahPEDUVk"
	BDR = "6ER6E51zLltXKpNOXbal"
	TRANSMISSION = "mQqrin4Q5cw5wBFWEwNK"

	def test_every_mapped_target_exists_in_the_frappe_pipelines(self):
		for table in ghl_pipelines._RAW.values():
			for pipeline, stage in table.values():
				if pipeline is None or stage == ghl_pipelines.ONLINE_OR_PRESENTIEL:
					continue  # stade chatbot = étiquette seule ; ou étape choisie selon les tags du contact
				self.assertIn(stage, [name for name, _t, _c in pipelines.PIPELINES[pipeline]], (pipeline, stage))
		for stage in ("Learning (en ligne)", "En formation (présentiel)"):
			self.assertIn(stage, [name for name, _t, _c in pipelines.PIPELINES["Formation"]])

	def test_seances_keep_their_names_and_lost_statuses_go_to_lost(self):
		self.assertEqual(ghl_pipelines.map_stage(self.SEANCES, "Contact pris")[2], "Séances – Contact pris")
		self.assertEqual(ghl_pipelines.map_stage(self.SEANCES, "RDV proposé", "lost")[1], "Perdu / sans suite")

	def test_emoji_and_accents_do_not_break_matching(self):
		self.assertEqual(ghl_pipelines.map_stage(self.BDR, "❌ RDV no-show")[1], "Absent / annulé")
		self.assertEqual(ghl_pipelines.map_stage(self.BDR, "🎓 Client → formation")[1], "Inscrit (paiement reçu)")
		self.assertEqual(ghl_pipelines.map_stage(self.BDR, "🧊 Frigo / Pas maintenant")[1], "À relancer (frigo)")

	def test_grades_of_the_formation_path_are_mapped(self):
		for stage in ("Praticien certifié", "Formation formateur (en cours)", "Formateur certifié", "Apporteur d'affaires"):
			self.assertEqual(ghl_pipelines.map_stage(self.TRANSMISSION, stage)[1], stage)
		self.assertEqual(ghl_pipelines.map_stage(self.TRANSMISSION, "Apporteur d’affaires")[1], "Apporteur d'affaires")

	def test_unknown_stage_or_pipeline_is_never_guessed(self):
		self.assertIsNone(ghl_pipelines.resolve("ifQYHUEOsGGW57Y4BdWp", "Étape inventée"))
		self.assertIsNone(ghl_pipelines.resolve("inconnu", "Nouveau"))
		report = ghl_pipelines.unresolved_report([("ifQYHUEOsGGW57Y4BdWp", "Étape inventée", "open")] * 3)
		self.assertEqual(report, {("en_ligne", "Étape inventée"): 3})

	def test_online_course_stages_land_in_learning_with_their_tags(self):
		for stage in ("Accès envoyé", "Client actif", "Upsell proposé", "Terminé / Inactif"):
			self.assertEqual(ghl_pipelines.resolve("ifQYHUEOsGGW57Y4BdWp", stage)["stage"], "Learning (en ligne)")
		self.assertEqual(ghl_pipelines.resolve("ifQYHUEOsGGW57Y4BdWp", "Upsell proposé")["tags"], ["upsell_propose"])

	def test_student_follow_up_uses_the_contact_tags_to_tell_online_from_in_person(self):
		pid = "zGoR8UxFSEwo6NxxT91g"
		self.assertEqual(ghl_pipelines.resolve(pid, "En formation active", None, ["intent_learning"])["stage"], "Learning (en ligne)")
		self.assertEqual(ghl_pipelines.resolve(pid, "En formation active", None, ["intent_training"])["stage"], "En formation (présentiel)")
		self.assertEqual(ghl_pipelines.resolve(pid, "En coaching individuel")["stage"], "Module complémentaire")
		self.assertEqual(ghl_pipelines.resolve(pid, "En pause / en attente")["stage"], "À relancer (frigo)")

	def test_chatbot_stages_become_tags_and_only_hot_leads_get_a_deal(self):
		pid = "bodIS0A9ChjadjUFXY9U"
		self.assertEqual(ghl_pipelines.resolve(pid, "Nurturing (froid)"), {"pipeline": None, "stage": None, "status_name": None, "tags": ["bot_stage_nurturing"]})
		self.assertEqual(ghl_pipelines.resolve(pid, "Lead chaud ")["pipeline"], "Prospection")
		self.assertIn("bot_stage_stop", ghl_pipelines.DO_NOT_CONTACT_UNTIL_CONFIRMED)


class DocumentedTagsTests(unittest.TestCase):
	def test_protected_tags_are_never_rewritten(self):
		for tag in taxonomy.PROTECTED_TAGS:
			self.assertEqual(ghl_import.normalize_tags(tag), ([tag], []))
			self.assertTrue(taxonomy.check_tag(tag)[0])

	def test_documented_geo_tags_are_accepted_and_dashed_variants_corrected(self):
		self.assertEqual(ghl_import.normalize_tags("geo_island_guadeloupe, geo-island-martinique")[0],
		                 ["geo_island_guadeloupe", "geo_island_martinique"])

	def test_undocumented_legacy_tags_are_kept_as_they_are(self):
		self.assertEqual(ghl_import.normalize_tags("legacy_frigo, ex_bdr_fup, seq_n0_base")[0],
		                 ["legacy_frigo", "ex_bdr_fup", "seq_n0_base"])


class GhlSyncTests(unittest.TestCase):
	class FakeResponse:
		def __init__(self, payload): self.payload = payload
		def __enter__(self): return self
		def __exit__(self, *a): return False
		def read(self): import json; return json.dumps(self.payload).encode()

	def client(self, pages):
		calls = []
		def opener(request, timeout=0):
			calls.append(request.full_url)
			return self.FakeResponse(pages.pop(0))
		return ghl_sync.GhlClient("jeton-secret", "LOC", opener=opener, sleep=lambda s: None), calls

	def test_pagination_follows_the_cursor_until_the_end(self):
		client, calls = self.client([
			{"contacts": [{"id": "a"}, {"id": "b"}], "meta": {"nextPageUrl": "x", "startAfter": 5, "startAfterId": "b"}},
			{"contacts": [{"id": "c"}], "meta": {}}])
		ids = [c["id"] for c in ghl_sync.paginate(client, "/contacts/", {"locationId": "LOC"}, "contacts")]
		self.assertEqual(ids, ["a", "b", "c"])
		self.assertIn("startAfterId=b", calls[1])

	def test_limit_stops_early(self):
		client, _ = self.client([{"contacts": [{"id": str(i)} for i in range(5)], "meta": {"nextPageUrl": "x", "startAfterId": "4"}}])
		self.assertEqual(len(list(ghl_sync.paginate(client, "/contacts/", {}, "contacts", limit=3))), 3)

	def test_errors_never_contain_the_token(self):
		import urllib.error
		def opener(request, timeout=0):
			raise urllib.error.HTTPError(request.full_url, 401, "no", {}, None)
		client = ghl_sync.GhlClient("jeton-secret", "LOC", opener=opener, sleep=lambda s: None)
		with self.assertRaises(ghl_sync.GhlError) as ctx:
			client.get("/contacts/")
		self.assertNotIn("jeton-secret", str(ctx.exception))

	def test_missing_token_is_refused(self):
		with self.assertRaises(ghl_sync.GhlError):
			ghl_sync.GhlClient("", "LOC")


class GhlOppsTests(unittest.TestCase):
	PIPES = [{"id": "On2w1vxTEb6iahPEDUVk", "stages": [{"id": "s1", "name": "RDV confirmé"}]},
	         {"id": "bodIS0A9ChjadjUFXY9U", "stages": [{"id": "s2", "name": "Nurturing (froid)"}, {"id": "s3", "name": "Lead chaud "}]},
	         {"id": "ifQYHUEOsGGW57Y4BdWp", "stages": [{"id": "s4", "name": "Étape inventée"}]}]

	def names(self): return ghl_opps.stage_names(self.PIPES)

	def test_a_booked_seance_becomes_a_deal_with_its_own_value(self):
		plan = ghl_opps.plan_for({"id": "o1", "contactId": "c1", "pipelineId": "On2w1vxTEb6iahPEDUVk", "pipelineStageId": "s1",
		                          "status": "open", "monetaryValue": 60, "createdAt": "2026-11-29T06:06:03.905Z",
		                          "attributions": [{"isFirst": True, "utmAdId": "123", "utmCampaign": "brasles"}]}, self.names())
		self.assertEqual((plan["kind"], plan["status_name"], plan["value"], plan["ad_id"]), ("deal", "Séances – RDV confirmé", 60, "123"))
		self.assertEqual(plan["created"], "2026-11-29 06:06:03")

	def test_chatbot_nurturing_is_tags_only_and_unknown_stages_are_reported(self):
		tags = ghl_opps.plan_for({"id": "o2", "contactId": "c", "pipelineId": "bodIS0A9ChjadjUFXY9U", "pipelineStageId": "s2", "status": "open"}, self.names())
		self.assertEqual((tags["kind"], tags["tags"]), ("tags_only", ["bot_stage_nurturing"]))
		bad = ghl_opps.plan_for({"id": "o3", "contactId": "c", "pipelineId": "ifQYHUEOsGGW57Y4BdWp", "pipelineStageId": "s4", "status": "open"}, self.names())
		self.assertEqual(bad["kind"], "unresolved")
		report = ghl_opps.summarize([tags, bad])
		self.assertEqual(report["non_resolues"], {"en_ligne / Étape inventée": 1})

	def test_dnd_is_read_from_the_api_contact(self):
		contact = ghl_import.contact_from_api({"id": "c1", "firstName": "A", "email": "a@x.fr", "tags": ["intent-training"],
		                                       "dnd": False, "dndSettings": {"Email": {"status": "active"}}})
		self.assertTrue(contact["email_dnd"])
		self.assertFalse(contact["sms_dnd"])
		self.assertEqual(contact["tags"], ["intent_training"])
		self.assertTrue(ghl_import.contact_from_api({"id": "c2", "email": "b@x.fr", "dnd": True})["sms_dnd"])
