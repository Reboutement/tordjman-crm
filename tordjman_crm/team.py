"""Équipe du CRM. À lancer UNE fois, avec les adresses réelles (jamais écrites dans le dépôt) :
bench --site <site> execute tordjman_crm.team.setup_team --kwargs '{"gregory_email": "...", "gwladys_email": "..."}'
Idempotent. Aucun e-mail de bienvenue n'est envoyé : l'invitation se fait ensuite depuis l'interface."""

TEAM_ROLES = {
	"gregory": ("System Manager", "Sales Manager", "Sales User"),
	"gwladys": ("Sales User",),
}


def roles_for(member: str) -> tuple[str, ...]:
	return TEAM_ROLES[member]


def setup_team(gregory_email: str, gwladys_email: str, gregory_name: str = "Grégory", gwladys_name: str = "Gwladys") -> dict:
	import frappe

	result = {}
	for member, email, first in (("gregory", gregory_email, gregory_name), ("gwladys", gwladys_email, gwladys_name)):
		email = (email or "").strip().lower()
		if "@" not in email:
			result[member] = "adresse invalide, rien créé"
			continue
		if frappe.db.exists("User", email):
			user = frappe.get_doc("User", email)
			created = False
		else:
			user = frappe.new_doc("User")
			user.email, user.first_name, user.send_welcome_email, user.enabled = email, first, 0, 1
			created = True
		have = {r.role for r in user.roles}
		for role in roles_for(member):
			if role not in have and frappe.db.exists("Role", role):
				user.append("roles", {"role": role})
		user.flags.ignore_permissions = True
		user.save()
		result[member] = "créé" if created else "mis à jour"
	frappe.db.commit()
	return result
