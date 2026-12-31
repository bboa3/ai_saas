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
