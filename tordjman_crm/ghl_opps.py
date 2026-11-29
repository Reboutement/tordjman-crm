"""Opportunités GHL -> CRM Deal. Les décisions viennent de ghl_pipelines (jamais de devinette). Logique pure d'abord."""
import json
from pathlib import Path

from tordjman_crm import ghl_import, ghl_pipelines


def stage_names(pipelines_rows) -> dict:
	"""{(id du pipeline, id de l'étape): nom de l'étape} à partir de /opportunities/pipelines."""
	return {(p["id"], s["id"]): s["name"] for p in pipelines_rows for s in p.get("stages", [])}


def plan_for(opp: dict, names: dict, contact_tags=()) -> dict:
	"""Plan d'import d'une opportunité GHL. kind : deal | tags_only | unresolved."""
	pid, sid = opp.get("pipelineId"), opp.get("pipelineStageId")
	stage = names.get((pid, sid))
	base = {"ghl_opp_id": opp.get("id"), "ghl_contact_id": opp.get("contactId"), "ghl_pipeline": ghl_pipelines.PIPELINE_IDS.get(pid, pid),
	        "ghl_stage": stage, "ghl_status": opp.get("status")}
	if stage is None:
		return {**base, "kind": "unresolved", "reason": "étape GHL introuvable"}
	decision = ghl_pipelines.resolve(pid, stage, opp.get("status"), contact_tags)
	if decision is None:
		return {**base, "kind": "unresolved", "reason": "correspondance non tranchée"}
	if decision["pipeline"] is None:
		return {**base, "kind": "tags_only", "tags": decision["tags"]}
	attribution = next((a for a in (opp.get("attributions") or []) if a.get("isFirst")), {})
	return {**base, "kind": "deal", "pipeline": decision["pipeline"], "status_name": decision["status_name"], "tags": decision["tags"],
	        "name": opp.get("name"), "value": opp.get("monetaryValue") or 0, "currency": "EUR",  # devise : à confirmer par offre
	        "created": ghl_import.parse_date((opp.get("createdAt") or "").replace("T", " ")[:19]),
	        "source": opp.get("source"), "ad_id": attribution.get("utmAdId"), "campaign": attribution.get("utmCampaign"),
	        "assigned_to": opp.get("assignedTo")}


def summarize(plans) -> dict:
	out = {"deal": 0, "tags_only": 0, "unresolved": 0, "par_pipeline": {}, "non_resolues": {}}
	for p in plans:
		out[p["kind"]] += 1
		if p["kind"] == "deal":
			out["par_pipeline"][p["status_name"]] = out["par_pipeline"].get(p["status_name"], 0) + 1
		elif p["kind"] == "unresolved":
			key = f'{p["ghl_pipeline"]} / {p["ghl_stage"]}'
			out["non_resolues"][key] = out["non_resolues"].get(key, 0) + 1
	return out


def run(dry_run: bool = True, limit: int = 0):
	"""bench --site <site> execute tordjman_crm.ghl_opps.run --kwargs '{"dry_run": true}'
	Lit sites/<site>/private/ghl_export/{pipelines,opportunities,contacts}.jsonl. Idempotent (clé : tj_ghl_opportunity_id)."""
	import frappe
	from frappe.desk.doctype.tag.tag import add_tag

	folder = Path(frappe.get_site_path("private", "ghl_export"))
	read = lambda name: [json.loads(line) for line in open(folder / name, encoding="utf-8") if line.strip()]  # noqa: E731
	names = stage_names(read("pipelines.jsonl"))
	tags_by_contact = {c["id"]: c.get("tags") or [] for c in read("contacts.jsonl")}
	opps = read("opportunities.jsonl")[: limit or None]
	plans = [plan_for(o, names, tags_by_contact.get(o.get("contactId"), ())) for o in opps]
	report = summarize(plans)
	if dry_run:
		return {"dry_run": True, **report}
	contact_by_ghl = dict(frappe.get_all("Contact", fields=["custom_ghl_contact_id", "name"], as_list=True,
	                                     filters={"custom_ghl_contact_id": ["is", "set"]}))
	existing = set(frappe.get_all("CRM Deal", filters={"tj_ghl_opportunity_id": ["is", "set"]}, pluck="tj_ghl_opportunity_id"))
	created = skipped = 0
	for plan in plans:
		contact = contact_by_ghl.get(plan["ghl_contact_id"])
		if not contact:
			skipped += 1  # contact absent de Frappe : importer les contacts d'abord
			continue
		if plan["kind"] == "tags_only":
			for tag in plan["tags"]:
				add_tag(tag, "Contact", contact)
			continue
		if plan["kind"] != "deal" or plan["ghl_opp_id"] in existing:
			continue
		doc = frappe.new_doc("CRM Deal")
		doc.update({"status": plan["status_name"], "tj_pipeline": plan["pipeline"], "tj_ghl_opportunity_id": plan["ghl_opp_id"],
		            "deal_value": plan["value"], "currency": plan["currency"], "first_name": plan["name"] or "Sans nom",
		            "tj_pub_meta_id": plan["ad_id"], "tj_canal_d_entree": "GHL", "tj_source_brute_ghl": plan["source"]})
		doc.append("contacts", {"contact": contact, "is_primary": 1})
		doc.flags.ignore_permissions = True
		doc.insert()
		if plan["created"]:
			frappe.db.set_value("CRM Deal", doc.name, "creation", plan["created"], update_modified=False)
		for tag in plan["tags"]:
			add_tag(tag, "CRM Deal", doc.name)
		created += 1
		if created % 200 == 0:
			frappe.db.commit()
	frappe.db.commit()
	return {"dry_run": False, "crees": created, "contacts_absents": skipped, **report}
