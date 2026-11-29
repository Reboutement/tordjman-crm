"""Lecture SEULE de GHL (API v2) vers des fichiers du site : contacts, pipelines, opportunités, notes. Sans dépendance
externe. Le jeton est lu dans la configuration du site (ghl_readonly_token), jamais journalisé, jamais écrit dans un
fichier. Les écritures dans Frappe se font à part (ghl_import, ghl_opps). Les formes de pagination des contacts et des
opportunités ont été observées sur le compte ; les chemins des notes et des pipelines suivent la documentation GHL et
sont à vérifier au premier appel : une erreur HTTP s'affiche sans jamais montrer le jeton."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://services.leadconnectorhq.com"
API_VERSION = "2021-07-28"
PAGE = 100


class GhlError(Exception):
	"""Erreur d'appel GHL. Ne contient que le statut et le chemin, jamais l'en-tête d'autorisation."""


class GhlClient:
	def __init__(self, token: str, location_id: str, opener=urllib.request.urlopen, sleep=time.sleep, pace: float = 0.12):
		if not token or not location_id:
			raise GhlError("jeton ou identifiant d'emplacement absent de la configuration du site")
		self._token, self.location_id, self._open, self._sleep, self._pace = token, location_id, opener, sleep, pace

	def get(self, path: str, params: dict | None = None) -> dict:
		query = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v not in (None, "")})
		url = f"{BASE}{path}" + (f"?{query}" if query else "")
		request = urllib.request.Request(url, headers={"Authorization": f"Bearer {self._token}", "Version": API_VERSION,
		                                              "Accept": "application/json"})
		for attempt in range(6):
			self._sleep(self._pace)  # GHL limite le débit : on reste bien en dessous
			try:
				with self._open(request, timeout=30) as response:
					return json.loads(response.read().decode("utf-8"))
			except urllib.error.HTTPError as error:
				if error.code in (429, 500, 502, 503, 504) and attempt < 5:
					self._sleep(min(30, 2 ** attempt))
					continue
				raise GhlError(f"HTTP {error.code} sur {path}") from None
			except (urllib.error.URLError, TimeoutError):
				if attempt < 5:
					self._sleep(min(30, 2 ** attempt))
					continue
				raise GhlError(f"réseau indisponible sur {path}") from None
		raise GhlError(f"échec sur {path}")


def paginate(client: GhlClient, path: str, params: dict, items_key: str, limit: int = 0):
	"""Parcourt une liste paginée par curseur (meta.startAfter / meta.startAfterId), jusqu'à épuisement ou `limit`."""
	params = {**params, "limit": PAGE}
	seen = 0
	while True:
		data = client.get(path, params)
		payload = data.get("data", data)
		items = payload.get(items_key) or []
		for item in items:
			yield item
			seen += 1
			if limit and seen >= limit:
				return
		meta = payload.get("meta") or {}
		if not items or not meta.get("nextPageUrl") or not meta.get("startAfterId"):
			return
		params["startAfter"], params["startAfterId"] = meta.get("startAfter"), meta.get("startAfterId")


def write_jsonl(path: Path, items) -> int:
	count = 0
	with open(path, "w", encoding="utf-8") as handle:
		for item in items:
			handle.write(json.dumps(item, ensure_ascii=False) + "\n")
			count += 1
	return count


def read_jsonl(path: Path):
	with open(path, encoding="utf-8") as handle:
		for line in handle:
			if line.strip():
				yield json.loads(line)


def fetch_contacts(client, out: Path, limit=0):
	return write_jsonl(out, paginate(client, "/contacts/", {"locationId": client.location_id}, "contacts", limit))


def fetch_pipelines(client, out: Path):
	data = client.get("/opportunities/pipelines", {"locationId": client.location_id})
	pipelines = (data.get("data", data)).get("pipelines") or []
	return write_jsonl(out, pipelines)


def fetch_opportunities(client, pipeline_ids, out: Path, limit=0):
	def gen():
		for pid in pipeline_ids:
			yield from paginate(client, "/opportunities/search", {"location_id": client.location_id, "pipeline_id": pid}, "opportunities", limit)
	return write_jsonl(out, gen())


def fetch_notes(client, contact_ids, out: Path, limit=0):
	"""Notes par contact (GHL n'a pas de lecture groupée). Reprenable : les contacts déjà lus sont ignorés."""
	done = {n["contactId"] for n in read_jsonl(out)} if out.exists() else set()
	count = 0
	with open(out, "a", encoding="utf-8") as handle:
		for cid in contact_ids:
			if cid in done:
				continue
			data = client.get(f"/contacts/{cid}/notes")
			notes = (data.get("data", data)).get("notes") or []
			handle.write(json.dumps({"contactId": cid, "notes": notes}, ensure_ascii=False) + "\n")
			count += 1
			if limit and count >= limit:
				break
	return count


def run_fetch(what: str = "contacts", limit: int = 0):
	"""bench --site <site> execute tordjman_crm.ghl_sync.run_fetch --kwargs '{"what": "contacts", "limit": 50}'
	what : contacts | pipelines | opportunities | notes. Les fichiers vont dans sites/<site>/private/ghl_export/ (données personnelles :
	à garder sur le serveur, jamais dans Git)."""
	import frappe

	token = frappe.conf.get("ghl_readonly_token")
	location = frappe.conf.get("ghl_location_id") or "71KxWMJ57EHi6Un6h08j"
	client = GhlClient(token, location)
	folder = Path(frappe.get_site_path("private", "ghl_export"))
	folder.mkdir(parents=True, exist_ok=True)
	if what == "contacts":
		return {"contacts": fetch_contacts(client, folder / "contacts.jsonl", limit)}
	if what == "pipelines":
		return {"pipelines": fetch_pipelines(client, folder / "pipelines.jsonl")}
	if what == "opportunities":
		pids = [p["id"] for p in read_jsonl(folder / "pipelines.jsonl")]
		return {"opportunities": fetch_opportunities(client, pids, folder / "opportunities.jsonl", limit)}
	if what == "notes":
		ids = [c["id"] for c in read_jsonl(folder / "contacts.jsonl")]
		return {"contacts_lus": fetch_notes(client, ids, folder / "notes.jsonl", limit)}
	return {"erreur": "what inconnu"}
