# Remplacer GHL par le CRM Frappe — cahier validé le 2026-11-28

Décisions du propriétaire : 4 pipelines (Prospection, Séances, Formation, B2B), tags et champs canoniques, miroir pendant la
transition, WhatsApp et calendriers restent dans GHL jusqu'à validation complète, numéro WhatsApp provisoire pour configurer
puis numéro réel. Hors périmètre : formation en ligne (LMS), Geo CRM, pilotage des campagnes.

## Règle d'or : un seul envoyeur à la fois
Pendant le miroir, **aucune automatisation du nouveau système n'envoie quoi que ce soit** (mode « journal » : elle écrit
« j'aurais envoyé X à Y »). On bascule une automatisation à la fois : on désactive l'originale dans GHL, puis on active la copie.
Sans cette règle, un client reçoit deux rappels.

## 1. Formulaires (site → GHL → miroir CRM)
| Type (`form`) | Intention | Pipeline | Étape d'entrée |
|---|---|---|---|
| `demande_seance`, `seance` | Private Session | Séances | Nouveau lead |
| `rdv_pedagogique`, `demande_stage` | Training | Formation | Nouveau |
| `contact`, `infos` | selon champs/tags, sinon aucune | Prospection | Nouveau |
Le site appelle le CRM après GHL (`src/lib/frappe-mirror.ts`, `FRAPPE_MIRROR_ENABLED=1`, `FRAPPE_MIRROR_DRY_RUN=1` pour un essai
sans écriture). Un échec du CRM ne touche jamais GHL. Seuls les tags canoniques sont transmis.

## 2. Calendriers et réservation
Aujourd'hui : calendrier pédagogique + calendriers séance Fix (30 min) et Full (60 min), widgets du site, GHL = source de vérité.
Miroir : lecture des rendez-vous GHL (statut confirmé / réalisé / annulé / no-show) → fiche contact + étape du pipeline.
Cible : à choisir après le test d'Easy!Appointments (équipe Grégory ou Gwladys, Any Provider) ; les widgets du site ne changent
qu'à la bascule, et `Schedule` (Meta/CAPI) doit continuer à partir du **rendez-vous confirmé**.

## 3. Automatisations à reconstruire (moteur : n8n, lecture du CRM)
Délais proposés (à valider) ; l'ordre prime : positionner le rendez-vous avant tout prix ou lien.
| Automatisation | Déclencheur | Canal | Délai par défaut |
|---|---|---|---|
| Confirmation de rendez-vous séance | rendez-vous confirmé | WhatsApp, sinon e-mail | immédiat |
| Rappel séance | rendez-vous confirmé | WhatsApp, sinon SMS | veille 18 h, puis 2 h avant |
| Demande d'avis | séance réalisée | WhatsApp, sinon e-mail | +3 h |
| Relance prospect sans rendez-vous | fenêtre WhatsApp de 24 h fermée, aucun rendez-vous | modèle WhatsApp approuvé, sinon e-mail | +24 h, +7 j, puis arrêt |
| Relance d'entretien | séance réalisée +20 jours | WhatsApp | J+20 |
| Relance no-show | rendez-vous absent | WhatsApp | +2 h, puis J+1 |
| Newsletter mensuelle | 1er mardi du mois | e-mail | prospects + clients séance, segmentée |
Les mêmes sept pour les prospects stage / formation (rendez-vous pédagogique à la place de la séance), avec ces garde-fous :
jamais de prix de formation par message automatique ; jamais séance et formation dans le même message ; pas de vente de stage à
une liste froide (la mesure de novembre : 825 e-mails, zéro rendez-vous) : on pousse le rendez-vous, pas le stage.
Arrêt automatique de toute relance dès qu'une réponse humaine arrive ou qu'un rendez-vous est pris.

## 4. WhatsApp ou SMS : choix
**Recommandation : WhatsApp en premier, SMS en secours seulement.**
- WhatsApp : la personne a déjà écrit sur WhatsApp (consentement implicite du fil), taux de lecture plus élevé, modèles « utilité »
  (confirmation, rappel) acceptés par Meta, texte riche en français, espagnol et anglais.
- SMS : uniquement pour un contact sans WhatsApp ou qui a refusé WhatsApp. Contraintes : consentement et STOP, plage horaire
  (8 h–20 h au minimum), pas de promotion le dimanche ni les jours fériés tant que la charte n'est pas vérifiée.
- E-mail : newsletters et demandes d'avis longues ; jamais pour un rappel urgent.
À vérifier avant la mise en production (les sources consultées se contredisent) : tarif WhatsApp France par message (modèles
« utilité » à l'intérieur de la fenêtre de 24 h : gratuit ou payant ?) sur la page de tarifs Meta ; horaires SMS exacts dans la
charte af2m et les lignes directrices CNIL. Je n'ai donc pas chiffré le coût ici.

## 5. Conversations : Chatwoot, agent et widget
Une seule boîte de réception pour : WhatsApp, e-mail, Facebook, Instagram, widget du site. Alexandra (séances) et Michaella
(formations) répondent via un « agent bot » Chatwoot ; ils posent les tags canoniques sous forme d'étiquettes ; passage à un
humain sur colère, demande explicite ou retrait. **Chaque canal est branché sur un seul outil à la fois** : tant que GHL répond
sur WhatsApp, Facebook et Instagram, Chatwoot ne fait que lire.
Numéro WhatsApp provisoire : enregistré sur l'API Cloud de Meta (pas sur l'application WhatsApp Business), branché sur Chatwoot,
sert à tester agent, modèles et tags. Le numéro réel migre ensuite, avec coupure de quelques heures à planifier hors horaires.
Facebook / Instagram : application Meta du propriétaire en production (revue Meta) : à lancer tôt, c'est l'étape la plus longue.

## 6. Équipe
Grégory : System Manager + Sales Manager + Sales User (tous les droits). Gwladys : Sales User (droits commerciaux de base :
contacts, opportunités, notes, tâches ; pas de réglages ni de suppression en masse). Création : `team.setup_team` (adresses
fournies à l'exécution, jamais dans le dépôt, aucun e-mail envoyé).

## 7. Paiements
Stripe → webhook vers le CRM (`checkout.session.completed`, `payment_intent.succeeded`, `charge.refunded`), rapprochement par
e-mail, montant et devise portés par l'Offer réservée, jamais par une constante. Non réalisé : connecteur Stripe à autoriser et
secret de webhook à saisir par le propriétaire.

## 8. Coupure de GHL : critères
Un mois de miroir sans écart (contacts, rendez-vous, étapes, paiements), chaque automatisation reconstruite et testée sur
contacts de test, WhatsApp réel migré, sauvegarde hors serveur vérifiée par une restauration.
