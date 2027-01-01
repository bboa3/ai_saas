# Trial → customer: manual activation, WhatsApp, annual upsell

Decided 2026-12-10 … 2026-12-31. Copy for every message: `communication-copy-2027.md` (review it first;
no fixture or template changes before it is approved).

## Why
Self-service signup provisions a trial automatically; most leads create the account and forget it. Trials grow,
customers do not. The trial stays automatic. **Activation becomes a conversation with our team**: the Desktop
installation, training, and the first invoice of the plan on the same day. Goal of every change: **more paid sales**.

## Outcomes, by phase
| Phase | Outcome | Where |
|---|---|---|
| A | No customer can sign alone. `/activar` is an info page pointing to WhatsApp 84 | `saas/activation.py`, `www/activar` |
| B | One desk action activates: `MZ Overdue Review` status `Activate` runs `sign_contract(contract, by_user)` → Subscription, "Conta Activada" | `mz_overdue_review`, `saas/activation.py` |
| C | No message carries `activation_url`; every trial CTA asks for a reply or a WhatsApp message, to mark the installation | `fixtures/notification.json`, `install.py` |
| D | Stage `Cloud - Activation Requested`; trial-end messages stop for a lead who already asked | `saas/crm.py`, Notification conditions |
| E | WhatsApp through `frappe_whatsapp`: templates + `WhatsApp Notification` fixtures; inbound messages linked to the Opportunity with a ToDo; phones stored as `258…` | `saas/whatsapp_inbound.py`, `saas/accounts.py`, fixtures |
| F | Monthly/semiannual customers get the annual offer after the first payment; `Upgrade` review switches the plan and credits the unused period | Notifications on Sales Invoice, `mz_overdue_review` |
| G | Every company gets the Desktop installation (mode from `Contract.mz_segment`); every company can use Patrão as a companion. Each product has its own message, goal and way of selling | copy §3, mapping below |
| H | Patrão trial pause sheet opens WhatsApp **84** "Olá, quero activar a conta <instância>" (overdue keeps 87) | Patrão repo `paused-banner.tsx`, `doc-gate.tsx` |
| I | **84 216 7117** = sales & support (templates + AI). **87 444 4645** = payments (billing templates, humans only). Both Active | `saas/settings.py` constants |
| J | AI first answer on 84, Claude Messages API, tools `account_state` / `request_activation` / `handoff` | `saas/whatsapp_ai.py` |
| K | One "Como pagar" block everywhere + "Enviar comprovativo pelo WhatsApp" (wa.me 87); owner-only desk banner on the instance; first invoice at activation | `install.py` snippet, `mz_connect`, `contract_lifecycle.compute_billing_start` |

## Added after the commercial review (2026-12-31)
Copy in `communication-copy-2027.md` §0, §5.0, T7, A3, §6b, §8, §9.
- **Behaviour decides the treatment.** The usage snapshot class picks the message branch and opens a team ToDo:
  Engaged → call within 1 working day to close; logged in without invoices → demo with their data; never logged
  in → fix access; Cooling → ask what stopped them; Patrão user → sell what Desktop adds.
- **D+7 value checkpoint (T7)** — a conversation, not a reminder; Engaged leads get the call first.
- **Activation conversation in three stages** — qualify, plan the installation, confirm plan + price + NUIT
  before scheduling. The customer never meets the team without knowing the price.
- **First 30 days after activation (O1–O30)** replace `Pós-Contrato Dia 3/5/33`: access, first invoices,
  difficulties, one function, business review with the annual offer at day 30 (U1 becomes a soft mention).
- **Why they did not buy** — 7-option list on WhatsApp/email at Expired D+7, stored as the native Opportunity
  Lost Reason; recoverable reasons open a ToDo.
- **Consent** — "Parar mensagens" on every WhatsApp MARKETING template → `Cloud - Unsubscribed`.
- **KPIs** — trial → paid is the headline; funnel ratios, churn, annual conversion, overdue recovery (§0).

## Rules that do not bend
- Activating is always a person's act on the review. The hook and the AI only *open* the `Activate` review.
- Native first: Notifications and WhatsApp Notifications as fixtures, MZ Overdue Review as the one action doc,
  Opportunity stage as the funnel. No new DocType.
- Patrão never shows prices or the upgrade (store rule 3.1.3(c)).
- Multipay is out of scope and left as it is.

## Two products, two jobs
| | Desktop | Patrão |
|---|---|---|
| Who | every company | every company (companion) |
| Job | closes the paid sale: installation = activation = first invoice | daily use on the phone: fast invoices, quotes, expenses with a photo |
| Sold by | the team (conversation on 84, visit or remote session) | self-service store download; no prices in the app |

## Segment → installation mode (proposal, to confirm)
| POS (Caixa on counter PCs + Gestão) | Gestão |
|---|---|
| Comércio a Retalho, Restauração & Catering, Saúde & Bem-Estar (farmácias), Hotelaria & Turismo, Distribuição & Atacado with a counter | services and all other segments; **every instance created from Patrão** |

## Open decisions
- Installation outside Maputo: remote (AnyDesk) or not offered.
- Semiannual plan: exists in prod? price?
- Upgrade credit: credit note, or discount on the first annual invoice.
- M-Pesa number for "Como pagar" (only if one is given).
- Patrão store URLs → `MZ SaaS Settings`.
- Customer references for «PROVA»: who asks for permission.

## Built on erp.local (2026-12-31, uncommitted)

Stage 1 — email, SMS, manual activation
- `/activar` is an info page; the guest `activate` endpoint is gone. The customer asks (reply, WhatsApp 84,
  Patrão) → `activation.request_activation` opens one pending **MZ Overdue Review** (origin *Pedido do Cliente*),
  moves the Opportunity to **Cloud - Activation Requested** and opens a sales ToDo.
- The team sets the review to **Activate** → `activation.sign_contract`: checks site, plan, real NUIT, billing
  address; signs through the Contract save path; billing starts that day (`compute_billing_start`); sends
  "Conta Activada" (plan, next invoice, "Como pagar") and the WhatsApp `mz_conta_activada`.
- One set of shared lines in `saas/fixed_lines.py`, exposed to every template as `mz_*` Jinja methods:
  activation ask (wa 84 with the instance), "Como pagar" (bank, E-Mola, proof by wa 87), support line per
  number, usage signals, annual offer, install mode by segment.
- `fixtures/notification.json`: 43 notifications — trial (gated on *not requested*, branches on usage),
  adoption O1/O3/O7/O15/O30 (the old Pós-Contrato 3/5/33 are disabled), billing on the shared block,
  annual offer after the first payment and before the next invoice, annual renewal 30/7 days, win-back with
  the 7-reason list. Welcome / Suspensa / Activada / Reactivada Email Templates rewritten in `install.py`.
- The usage probe stays quiet once the customer has asked to activate.

Stage 2 — WhatsApp (`saas/whatsapp.py`, `overrides/whatsapp_notification.py`)
- 17 templates (11 on 84, 6 on 87) and 11 WhatsApp Notifications as data in code. **Inserting a template
  submits it to Meta**, so nothing is a fixture: `setup()` reports, `setup(submit=1)` creates — run by hand.
- Event sends from code (account ready, activated, at risk, expired D+1/D+7, annual renewal) are silent until
  the template is APPROVED. Marketing templates are not sent to a lead who answered "Parar mensagens".
- Numbers are normalised to `258XXXXXXXXX`; parameters come from `set_template_values`.
- Incoming (`WhatsApp Message.after_insert`): match by instance in the text, then by phone → linked to the
  Opportunity; "activar a conta …" on 84 → activation request; "Parar mensagens" → Cloud - Unsubscribed;
  1–7 on an expired lead → Lost Reason (1–4 = recoverable ToDo); anything else → ToDo (84 or 87 marker);
  unknown numbers on 84 → ToDo to the default sales user.

Stage 3 — Patrão app (`~/Desktop/patrao`)
- Trial pause banner / sheet / notice / Subscrição → WhatsApp **84** "Olá, quero activar a conta «instância»."
  with the A2 copy and the button "Pedir a activação". In pausa keeps 87 "regularizar". Suspended with no
  subscription invoices (an expired trial) asks for activation on 84.

Checks: every Notification and Email Template rendered against real contracts; activation and WhatsApp
flows run end to end in a console with rollback and Meta mocked; `run-tests --app ai_saas` (300+ tests incl.
new `test_whatsapp`); Patrão `tsc`, `eslint`, `jest` (163).

Deploy, per control site
1. Pull, `bench --site <site> migrate` (as the bench user) — syncs the Notification fixture, the new review
   status and the settings fields.
2. `bench --site <site> execute ai_saas.install.push_email_templates` — overwrites the site's Email Templates.
3. `sudo supervisorctl restart all`.
4. MZ SaaS Settings → *Comunicação*: check the Play URL, add the App Store URL.
5. WhatsApp: `bench --site <site> execute ai_saas.saas.whatsapp.setup` (report), then with
   `--kwargs "{'submit': 1}"` to submit the templates to Meta. Sends start by themselves as Meta approves.
6. Patrão: ship as an app update (EAS Update or store build) when decided.

Deferred: AI first answer on 84, desk banner in mz_connect, KPI report, «PROVA», the `Upgrade` review status
(plan switch stays a manual desk action for now).
