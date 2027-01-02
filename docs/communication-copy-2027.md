# MozEconomia Cloud — communication copy 2027

Every message from the trial to the paying customer, written for review **before** any Notification, Email
Template or WhatsApp template changes. **The goal of every message is more paid sales**: each one moves the lead
one step closer to the installation, and the installation closes with the first invoice of the plan. Plan: `trial-manual-activation.md`. Voice: builds on
`communication-copy-review.md` (2026-08-28). Bodies are pt-MZ; everything around them is English.

How to review: read §0–§3 once (they change many messages at a time), then each message in §4–§9. Mark
changes next to the message. Placeholders in `«»` are filled by the system.

**Revision 2026-12-31 (commercial review).** An external review rated the first version 8/10: right direction,
but it moved customers through a process more than it sold the value. Changes made: outcome-led promise (§2),
treatment by behaviour and a team-led close (§5.0), D+7 value checkpoint (T7), A3 in three stages with the plan
and price confirmed before installation, 30-day onboarding after activation (§6b), a soft annual introduction at
the first payment and the real offer at day 30 (§8), reason capture in win-back (§9), proof slots, marketing
consent, IVA disclaimer, KPIs (§0). Policy questions it raised are in §12.

---

## 0. Commercial architecture — what the system is for

Notifications support the team; they do not replace it. The CRM (Opportunity stage + ToDos) decides what happens
next for each lead, and the messages below carry it out.

| Stage | Objective | Main activity | Messages |
|---|---|---|---|
| 1. Acquisition | registration → active prospect | access, first help | T0, T0w, T3w |
| 2. Engagement | show business value | behaviour-based messages, demos with their data | T1p, T2, TCw, T7 |
| 3. Conversion | trial → paying customer | conversation, installation, subscription | T−7…T0d, A1–A4 |
| 4. Adoption | make the customer successful | training and follow-up in the first 30 days | O1–O30 |
| 5. Retention | protect recurring revenue | usage, support, payment | P1–P7, B, Patrão §11 |
| 6. Expansion | raise lifetime value | annual plan, more users, more functions | U1–U3 |

**KPIs (measure results, never messages sent):**
| KPI | Source |
|---|---|
| Registration → first login | Usage snapshot `last_login` |
| Registration → first invoice | Usage snapshot `invoice_count` |
| Trial → activation request | Opportunity reaches `Cloud - Activation Requested` |
| Activation request → installation (activated) | `Cloud - Activated` |
| Installation → first payment | first subscription Sales Invoice paid |
| **Trial → paid** (the main indicator) | Contracts with a paid invoice / trials created, per month |
| Monthly churn | Subscriptions cancelled / active |
| Annual conversion | contracts moved to a `Year` plan within 90 days |
| Overdue recovery | invoices paid before due / within 7 / within 15 days; suspended; reactivated |
| Revenue per customer | billed per active contract |

---

## 1. Voice — what stays and what changes

**Stays (2026-08 guide):**
- Two registers. **Relationship** (trial, activation, onboarding): `mz_greeting` ("Olá, Ana"), signature of the
  account manager, "Com boas energias". **Formal** (invoices, arrears, suspension): "Prezado(a)", "Com os melhores
  cumprimentos".
- One call to action per message: one black pill button in email, one link in SMS, one button in WhatsApp.
- Subjects state a fact or a benefit. Arrears are written as facts and dates, never threats.
- Data is never at risk: say "os seus dados estão intactos" whenever access changes.

**Changes:**
- Spelling **fatura / faturação** everywhere (never "factura").
- **Activation is a conversation, not a button.** No message says "active em 1 minuto" or links to a self-service
  page. Every trial message ends by asking the customer to **write to us** (WhatsApp 84 or reply to the email).
- **Two numbers, never mixed:** relationship messages show **84 216 7117**; billing messages show **87 444 4645**.
- **No "grátis".** The trial removes risk; the installation is "incluída" or "sem custo de instalação", never the
  headline. We sell to real Mozambican businesses: MZN, IVA, NUIT, AT.
- **Each product has its own message, goal and way of selling (§3) — not one product per lead.** Every company
  gets the **Desktop installation** at activation (the mode depends on the business); every company can also use
  **Patrão** for what it does best. Trial messages about activation sell the installation; Patrão has its own
  moments and its own CTA (download).
- **Patrão is described only in the store's words:** Visão do Negócio · Fature em Segundos · Registe Despesas com
  uma Foto (plus Saiba Quem lhe Deve, Cotações na Hora when there is room).
- Email stays the long form; WhatsApp carries one fact and one button; SMS is the fallback, ≤ 160 characters,
  no accents (GSM-7).
- **Sell outcomes, then the method.** Lead with what changes in the business (faturação e gestão num só sistema,
  menos erros, menos trabalho manual); the installation and training are how we get there.
- **Proof, not adjectives.** Selected messages carry one real customer reference («PROVA», §2) — only with that
  customer's written permission.
- **Consent.** WhatsApp MARKETING templates go only to leads who gave their number at signup; every one has the
  quick reply **"Parar mensagens"**, which moves the Opportunity to `Cloud - Unsubscribed` (marketing stops,
  billing and account messages continue).

---

## 2. Fixed lines (written once, reused verbatim)

These replace the constants in `install.py` and the copies in `fixtures/notification.json`.

**SUPPORT_LINE_SALES** (relationship emails)
> Responda a este email ou escreva-nos no WhatsApp **+258 84 216 7117**.

**SUPPORT_LINE_BILLING** (billing emails)
> Dúvidas sobre faturas e pagamentos: WhatsApp **+258 87 444 4645** ou cloud@mozeconomia.co.mz.

**ACTIVATION_PROMISE** (replaces `TRIAL_PROMISE` "Activar não custa nada…")
> Organizamos a faturação e a gestão da «empresa» num único sistema, preparado para o seu negócio. A nossa equipa
> instala nos seus computadores e ensina quem vai trabalhar com ele — menos erros, menos trabalho manual. Não há
> custo de instalação. O plano começa a contar no dia da activação.

**ACTIVATION_ASK** (replaces `CALL_OFFER` "20 minutos connosco…") — the one CTA of every activation message
> **Responda a esta mensagem e preparamos a «empresa» para trabalhar com a MozEconomia Cloud.**

Button (email pill / WhatsApp URL button), always to 84 with the instance prefilled:
> **Preparar a minha empresa** → `wa.me/258842167117?text=Olá, quero activar a conta «instância» e marcar a instalação.`

The inbound hook looks for **"activar a conta «instância»"** (also sent by the Patrão pause sheet, §6 A2).

**«MODO»** — one phrase from the installation mode (§3), used where a message describes the installation:
- Gestão: "no modo **Gestão** — faturas, clientes, compras, stock e relatórios"
- POS: "no modo **Caixa (POS)** para as vendas no balcão, e **Gestão** no computador do escritório"

**«PROVA»** — one line of social proof, in T7, T−7 and O30 only. Written per customer, approved by them in
writing before use, never invented. Shape:
> «Empresa», em «cidade», «resultado concreto com número, nas palavras do cliente».

Candidate references to ask (permission pending): DEMMA, UNISAFETY, CertiFlor, ONIX. Until one is approved, the
line is left out — the message works without it.

**PATRAO_ASK** — the one CTA of every Patrão message
> **Descarregue o Patrão e entre com o mesmo email** → [Google Play] [App Store] (links from `MZ SaaS Settings`)

**COMO_PAGAR** (one Jinja snippet; every billing email, the Conta Activada email and the desk banner)
> **Como pagar** — use sempre o número da fatura **«FT-…»** como referência.
> • Transferência bancária — ABSA Moçambique · Conta 0015102004707 · NIB 000200151510200470737
> • E-Mola — +258 87 444 4645
>
> [ **Enviar comprovativo pelo WhatsApp** ] → `wa.me/258874444645?text=Comprovativo da fatura «FT-…» — «instância»`
>
> Confirmamos o pagamento no próprio dia útil e enviamos o recibo para este email.

(M-Pesa is added only when a number is given.)

---

## 3. The two products — each with its message, goal and way of selling

| | **Desktop** (MozEconomia Cloud nos computadores) | **Patrão** (app no telemóvel) |
|---|---|---|
| Who | **Every company** | **Every company**, as a companion |
| Goal | **Close the paid sale**: the installation *is* the activation and ends with the first invoice of the plan | Daily use: the owner sees the business and works from the phone, so the account is not forgotten and the value is felt every day |
| Message | "A nossa equipa instala nos seus computadores, prepara o sistema para o seu negócio e forma a sua equipa." | "Fature em segundos, faça cotações ao lado do cliente, registe despesas com uma foto." (store words) |
| How it is sold | A conversation with the team (WhatsApp 84 / reply), installation visit or remote session | Self-service download from the stores; no price, no upgrade inside the app |
| CTA | Marcar a instalação | Descarregar o Patrão |

**Installation mode (from `Contract.mz_segment`):**
| Mode | Who | What is installed |
|---|---|---|
| **POS** | Comércio a Retalho, Restauração & Catering, Saúde & Bem-Estar (farmácias), Hotelaria & Turismo, Distribuição & Atacado with a counter | Caixa (POS) on the counter PCs + Gestão on the office PC |
| **Gestão** | Services and everything else (consultoria, construção, transporte, logística, ONGs, …) | Gestão |
| **Gestão** | Instance created from Patrão | Gestão — "mais possibilidades" on the computer than in the app |

**Patrão's moments (its own messages, never mixed into the activation CTA):** T1p (D+1), the Patrão line in A4
(after activation), Pós-Contrato Dia 3. A lead who signed up in Patrão skips T1p (already has it).

## 4. Message map

R = relationship register, F = formal. WA templates: category as submitted to Meta (MARKETING may be re-classified;
Meta decides).

| # | When | Channel | From | Purpose | Reg. |
|---|---|---|---|---|---|
| T0 | Account created (D0) | email | — | Deliver access; sell the installation | R |
| T0w | D0 | WA `mz_conta_pronta` (UTILITY) | 84 | Account ready; save the number | R |
| T1p | D+1, web signups | email + WA `mz_patrao` (MARKETING) | 84 | Patrão download | R |
| T2 | D+2 | email | — | First invoice; offer the installation | R |
| T7 | D+7, by behaviour (§5.0) | email + WA `mz_como_esta_a_correr` (MARKETING) + team call for active leads | 84 | Value checkpoint; surface objections | R |
| T3w | D+3, never logged in | WA `mz_ainda_nao_entrou` (MARKETING) | 84 | Get them in; offer help | R |
| TCw | Stage → Trial At Risk | WA `mz_conta_parada` (MARKETING) | 84 | Re-engage with a person | R |
| T−7 | end −7 | email | — | Use → decision; ask activation | R |
| T−3 | end −3 | email + WA `mz_activacao_3_dias` (MARKETING) | 84 | Book activation | R |
| T−1 | end −1 | email | — | Avoid interruption | R |
| T0d | end day | email + SMS + WA `mz_activacao_hoje` (UTILITY) | 84 | Last call | R |
| A1 | `/activar` opened | web page | — | Old links land well | R |
| A2 | Patrão pause sheet | prefilled WA | → 84 | Activation request | — |
| A3 | Request received | WA free text / email reply | 84 | Confirm, fix date | R |
| A4 | Activated | email "Conta Activada" + WA `mz_conta_activada` (UTILITY) | 84 | Confirm; plan; first invoice; how to pay | R |
| O1–O30 | Activation +1 / +3 / +7 / +15 / +30 | email (+ WA at +1) | 84 | Adoption: first 30 days (§6b) | R |
| P1 | Invoice issued | email + SMS + WA `mz_fatura_emitida` (UTILITY) | 87 | Pay in 7 days | F |
| P2 | due −3 | email | — | Reminder | F |
| P3 | due day | email + SMS + WA `mz_fatura_vence_hoje` (UTILITY) | 87 | Pay today | F |
| P4 | due +1 / +7 / +15 | email (+ SMS +7, WA `mz_fatura_em_atraso` +7) | 87 | Fact + suspension date | F |
| P5 | due +30 | email + SMS + WA `mz_suspensao_3_dias` (UTILITY) | 87 | Action notice | F |
| P6 | due +33 | email "Conta Suspensa" | — | Why; data safe; way back | F |
| P7 | Annual renewal −30 / −7 | email + WA `mz_renovacao_anual` (UTILITY) | 87 | No surprise | F |
| B1–B3 | Desk banner (owner) | in product | — | Invoice state | F |
| U1 | 1st subscription invoice paid, plan not annual | email only | — | Thank you + soft annual introduction | R |
| U2 | Before 2nd and 3rd monthly invoice; semiannual before 2nd | email | — | Offer again, once | R |
| U3 | = O30, business review (day 30) | email + WA `mz_proposta_anual` (MARKETING) | 87 | The annual offer, from real use | R |
| W1 | Trial Expirado D+1 | email + WA `mz_conta_em_pausa` (MARKETING) | 84 | Nothing lost; ask activation | R |
| W7 | Trial Expirado D+7 / D+21 | email (+ WA reason list at D+7) | 84 | Ask why; record the reason | R |
| WC | Conta Encerrada D+3 / D+30 | email | — | Copy kept; way back | R |
| WR | Conta Reactivada | email | — | Back; next step | R |
| AI | Inbound on 84 | WA free text | 84 | AI first answer (§9) | R |

---

## 5. Trial

### 5.0 Who gets what — treatment by behaviour
The usage probe (`usage_signals`) already classifies every trial daily. Each class gets a different commercial
treatment; messages branch on it and the team gets a ToDo where a person should act.

| Behaviour (from the snapshot) | Commercial approach | Message branch | Team action |
|---|---|---|---|
| Issuing invoices regularly (Engaged) | **Close the sale**: installation + plan | T7/T−7 "pronto para a instalação" | **Call within 1 working day** (ToDo "Fechar: «empresa»") |
| Logged in, no invoices | Practical demo with their own items and clients | T7 "mostramos com os seus dados" | ToDo "Demonstração" |
| Never logged in | Fix access, offer help | T3w, T7 "não conseguiu entrar?" | ToDo only if they reply |
| Active, then stopped (Cooling) | Ask what stopped them | TCw | ToDo "Perguntar o que parou" |
| Signed up in Patrão / uses Patrão | Sell what Desktop adds (compras, stock, relatórios, caixas) | T0 Patrão line, T7 Patrão branch | ToDo when they ask |

### T0 — Welcome / delivery email (code: `provisioning._send_welcome_email`)
**Subject:** A conta da «empresa» na MozEconomia Cloud está pronta

> «Olá, Nome»
>
> A conta da **«empresa»** está pronta em **«instância».mozeconomia.co.mz**.
>
> [ **Definir a palavra-passe e entrar** ]
> Utilizador: «email» · a ligação só funciona uma vez.
>
> Até **«fim do período»** pode usar tudo, sem compromisso.
>
> **O próximo passo é a instalação.** A nossa equipa instala a MozEconomia Cloud nos computadores da
> «empresa» «MODO», e forma quem vai trabalhar com o sistema.
>
> *Patrão signup only:* Já tem o Patrão no telemóvel. No computador, a mesma conta dá-lhe mais possibilidades —
> compras, stock, relatórios completos — e a instalação é feita pela nossa equipa.
>
> «ACTIVATION_PROMISE»
>
> «ACTIVATION_ASK» — button
>
> «SUPPORT_LINE_SALES»
> «assinatura»

*Signed variant (contract already signed at creation):* keep today's text ("O seu plano «plano» está activo…"),
replace the payment lines with «COMO_PAGAR».

### T0w — WhatsApp `mz_conta_pronta` · UTILITY · from 84
> Olá {{1}}, a conta da {{2}} na MozEconomia Cloud está pronta. Enviámos o acesso para o seu email. Guarde este número: é aqui que a nossa equipa responde às suas dúvidas e trata da activação.

Variables: 1 first name, 2 empresa. Button (quick reply): "Preciso de ajuda".

### T1p — Patrão · D+1 · email + WhatsApp `mz_patrao` (web signups only)
**Subject:** A «empresa» também no telemóvel: o Patrão

> «Olá, Nome»
>
> Com a mesma conta, tem também o **Patrão**, a nossa app para o telemóvel. É o que faz melhor:
> • **Fature em Segundos** — escolha o cliente, junte os artigos e emita. O IVA é calculado por si.
> • **Cotações na Hora** — faça a cotação ao lado do cliente; aprovada, passa a fatura sem voltar a escrever.
> • **Registe Despesas com uma Foto** — fotografe o recibo: o fornecedor, a data e os valores ficam lidos.
> E na **Visão do Negócio** vê as vendas do dia e do mês, onde estiver.
>
> «PATRAO_ASK» — buttons
> «SUPPORT_LINE_SALES» «assinatura»

WhatsApp · MARKETING · from 84:
> Olá {{1}}, a conta da {{2}} funciona também no telemóvel, com o Patrão: faturas em segundos, cotações ao lado do cliente e despesas registadas com uma foto. Descarregue e entre com o mesmo email.

Buttons (URL): "Google Play" · "App Store".

### T2 — D+2 email (`Trial - Primeira fatura`)
**Subject:** Emita a primeira fatura da «empresa» em 5 minutos

> «Olá, Nome»
>
> O melhor teste é real: crie um cliente, junte um artigo e emita uma fatura. Leva 5 minutos e mostra logo se a
> MozEconomia Cloud serve à «empresa».
>
> Se preferir, fazemos isto consigo — na instalação deixamos o sistema pronto, com os seus artigos e clientes.
>
> «ACTIVATION_ASK» — button
> «SUPPORT_LINE_SALES» «assinatura»

### T7 — D+7 value checkpoint · email + WhatsApp `mz_como_esta_a_correr` · by behaviour
Not a mass reminder: the branch follows §5.0, and **Engaged leads get a call from the team first** (the message
goes only if the call did not happen within 1 working day).

**Subject:** Como está a correr a gestão da «empresa» com a MozEconomia Cloud?

> «Olá, Nome»
>
> Passou uma semana desde que a «empresa» começou a usar a MozEconomia Cloud. Queremos saber como está a correr.
>
> *Engaged:* Já emitiu **«n» faturas** — está a trabalhar a sério com o sistema. O passo seguinte é deixá-lo
> pronto para o dia-a-dia: instalamos nos seus computadores, «MODO», e ensinamos a sua equipa.
> *Logged in, no invoices:* Ainda não emitiu faturas. Em 20 minutos mostramos consigo, com os seus artigos e
> clientes, como fica a faturação da «empresa».
> *Never logged in:* Ainda não conseguiu entrar? Respondemos hoje e resolvemos o acesso consigo.
> *Patrão user:* Já usa o Patrão no telemóvel. No computador, a mesma conta dá-lhe compras, stock, relatórios
> completos e as caixas da loja.
>
> Diga-nos numa linha: o que está a funcionar, o que ainda não experimentou e onde precisa de ajuda.
>
> «PROVA»
> «ACTIVATION_ASK» — button
> «SUPPORT_LINE_SALES» «assinatura»

WhatsApp · MARKETING · from 84:
> Olá {{1}}, passou uma semana desde que a {{2}} começou a usar a MozEconomia Cloud. Como está a correr? Responda a esta mensagem e diga-nos o que está a funcionar e onde precisa de ajuda.

Buttons (quick reply): "Está a correr bem" · "Preciso de ajuda" · "Parar mensagens".

### T3w — WhatsApp `mz_ainda_nao_entrou` · MARKETING · from 84 · only if never logged in
> Olá {{1}}, a conta da {{2}} está pronta mas ainda não entrou. Se a ligação do email não funcionou, ou se prefere que a nossa equipa configure consigo, responda a esta mensagem.

Buttons (quick reply): "Enviem nova ligação" · "Quero ajuda".

### TCw — WhatsApp `mz_conta_parada` · MARKETING · from 84 · on Trial At Risk (Cooling/Cold)
> Olá {{1}}, vimos que a conta da {{2}} está parada há alguns dias. O que o impediu de continuar? Responda a esta mensagem: se for alguma dificuldade, a nossa equipa resolve consigo.

Buttons (quick reply): "Falta de tempo" · "Tive uma dificuldade" · "Parar mensagens".

### T−7 — email (`Trial - 7 dias`)
**Subject:** Faltam 7 dias — a «empresa» já emitiu «n» faturas *(if n = 0: "Faltam 7 dias para o fim do período de experiência")*

> «Olá, Nome»
>
> O período de experiência da **«empresa»** termina em **«data»**.
> *n > 0:* Já emitiu **«n» faturas** — o mais difícil está feito. Na activação continuamos exactamente daqui:
> nada é migrado, nada se perde.
> *logged in, n = 0:* Já entrou na conta. Emita a primeira fatura esta semana — ou peça-nos e fazemos consigo.
> *never logged in:* Ainda não entrou na conta. Responda a este email e enviamos uma nova ligação hoje.
>
> «ACTIVATION_PROMISE»
> «ACTIVATION_ASK» — button
> «SUPPORT_LINE_SALES» «assinatura»

### T−3 — email (`Trial - 3 dias`) + WhatsApp `mz_activacao_3_dias`
**Subject:** Vamos marcar a instalação da «empresa»?

> «Olá, Nome»
>
> Faltam 3 dias para o fim do período de experiência (**«data»**). Para continuar sem interrupção, marque agora
> a instalação: instalamos a MozEconomia Cloud «MODO» e formamos a sua equipa.
>
> O plano começa a contar no dia da activação — nem um dia antes.
>
> «ACTIVATION_ASK» — button
> «SUPPORT_LINE_SALES» «assinatura»

WhatsApp · MARKETING · from 84:
> Olá {{1}}, faltam 3 dias para o fim do período de experiência da {{2}}. Vamos marcar a instalação? A nossa equipa instala nos seus computadores, forma a sua equipa e o plano só começa a contar nesse dia.

Button (quick reply): "Marcar a instalação".

### T−1 — email (`Trial - Último dia amanhã`)
**Subject:** Amanhã termina o período de experiência da «empresa»

> «Olá, Nome»
>
> Amanhã (**«data»**) a conta entra em pausa. Os seus dados ficam intactos, mas deixa de poder emitir faturas
> até à activação. Se responder hoje, combinamos a activação para amanhã.
>
> «ACTIVATION_ASK» — button
> «SUPPORT_LINE_SALES» «assinatura»

### T0d — end day: email (`Trial - Hoje`) + SMS + WhatsApp `mz_activacao_hoje`
**Subject:** Hoje é o último dia — respondemos ainda hoje

> «Olá, Nome»
>
> Hoje termina o período de experiência da **«empresa»**. Escreva-nos agora e tratamos da activação: a conta
> continua exactamente como está, com tudo o que registou.
>
> «ACTIVATION_ASK» — button
> «SUPPORT_LINE_SALES» «assinatura»

SMS (no accents, ≤ 160):
> MozEconomia Cloud: hoje termina o periodo de experiencia da «empresa». Para activar, escreva-nos no WhatsApp 84 216 7117. Os seus dados ficam intactos.

WhatsApp · UTILITY · from 84:
> Olá {{1}}, hoje termina o período de experiência da {{2}}. A partir de amanhã a conta fica em pausa: os dados ficam guardados, mas deixa de poder emitir faturas até à activação. Para continuar, responda a esta mensagem.

Button (quick reply): "Quero activar".

---

## 6. Activation

### A1 — `/activar` (info page for old links)
**Title:** A activação é feita com a nossa equipa
> A partir de agora, a activação da conta MozEconomia Cloud é feita pela nossa equipa, consigo: instalamos,
> preparamos o sistema para o seu negócio e formamos a sua equipa. Não há custo de instalação.
>
> [ **Pedir a activação pelo WhatsApp** ] → 84, text "Olá, quero activar a conta «instância»."
>
> Também pode responder ao email que recebeu, ou escrever para cloud@mozeconomia.co.mz.

### A2 — Patrão prefilled texts (app)
| Account state | Number | Text |
|---|---|---|
| Trial (send/print blocked) | 84 | Olá, quero activar a conta «instância». |
| Em pausa (overdue) | 87 | Olá, quero regularizar a conta «instância». |

Pause-sheet copy in trial (app, no prices): **"Para imprimir, partilhar e enviar, a nossa equipa activa a sua
conta e instala a MozEconomia Cloud no seu computador. Escreva-nos no WhatsApp."** Button: **"Pedir a activação"**.

### A3 — The activation conversation (team, WhatsApp free text or email; the AI opens it, a person continues)
The customer has just said yes. This is a sales conversation, not a technical booking. Three stages, in order;
the installation is only scheduled after stage 3.

**Stage 1 — Qualification** (understand the business)
> Olá «Nome», obrigado! Já registámos o pedido da «empresa». Para prepararmos tudo certo, uma pergunta: a
> «empresa» trabalha sobretudo com vendas ao balcão, com prestação de serviços, ou com as duas?

Then, as needed: how many people sell/invoice, how they invoice today (papel, Excel, outro sistema), what hurts
most. The answer confirms the installation mode (POS or Gestão) and the plan.

**Stage 2 — Implementation** (what the installation needs)
> Para a instalação: quantos computadores vai usar («POS: quantas caixas e o computador do escritório» /
> «Gestão: quem vai trabalhar no sistema»)? Onde fica a loja ou o escritório? Quem da sua equipa deve estar na
> formação?

**Stage 3 — Commercial confirmation** (before anything is scheduled)
> Fica assim: plano **«plano»**, **«preço» por «período»** (IVA incluído), com «n» utilizadores. A instalação e a
> formação não têm custo. A primeira fatura sai no dia da instalação, com 7 dias para pagamento. Para a fatura,
> precisamos do **NUIT** e do **endereço** da «empresa». Confirma? Se sim, marcamos a instalação para «dia, hora».

The customer always knows the plan and the price before the visit (critical point from the review).

### A4 — "Conta Activada" email (Email Template) + WhatsApp `mz_conta_activada`
**Subject:** A «empresa» está activa na MozEconomia Cloud

> «Olá, Nome»
>
> Obrigado pela confiança. A conta da **«empresa»** está activa — tudo o que registou continua exactamente onde
> estava.
>
> | Plano | «plano» |
> | Início | «data de activação» |
> | Próxima fatura | «data» |
>
> A primeira fatura do plano foi emitida hoje e segue em anexo noutro email, com 7 dias para pagamento.
>
> «COMO_PAGAR»
>
> No telemóvel, use o **Patrão** com a mesma conta: faturas em segundos, cotações e despesas com uma foto.
> *(link line, not a button — the one button of this email is in COMO_PAGAR)*
>
> Precisa de mudar de plano ou de corrigir os dados de faturação? Responda a este email.
> «SUPPORT_LINE_SALES» «assinatura»

WhatsApp · UTILITY · from 84:
> Olá {{1}}, a conta da {{2}} está activa. Obrigado pela confiança! A fatura do plano chega por email e pelo nosso número de pagamentos, +258 87 444 4645. Para dúvidas sobre o sistema, continue a escrever-nos aqui.

---

## 6b. Adoption — the first 30 days after activation
The sale is not finished at the installation; that is where recurring revenue starts. Replaces `Pós-Contrato Dia
3 / 5 / 33` with one sequence (same Notification mechanism, Contract `signed_on` + N).

| # | When | Goal | Team action |
|---|---|---|---|
| O1 | +1 day | Did the team get in? | if nobody logged in → ToDo "Ligar" |
| O3 | +3 | First invoices issued? | if 0 invoices → ToDo |
| O7 | +7 | Operational difficulties | reply → ToDo |
| O15 | +15 | One relevant function they do not use yet | — |
| O30 | +30 | Business review + annual offer (U3) | ToDo "Revisão" for customers with low use |

**O1** · email + WhatsApp (UTILITY, 84) — **Subject:** A equipa da «empresa» já entrou?
> «Olá, Nome», ontem deixámos a MozEconomia Cloud a trabalhar na «empresa». Se alguém da equipa não conseguir
> entrar, responda a esta mensagem e resolvemos hoje.

WhatsApp: *Olá {{1}}, ontem instalámos a MozEconomia Cloud na {{2}}. A sua equipa já conseguiu entrar? Se houver alguma dificuldade, responda a esta mensagem.*

**O3** · email — **Subject:** As primeiras faturas da «empresa»
> *n > 0:* Já emitiu «n» faturas com a MozEconomia Cloud. Bom começo! Dica: registe os pagamentos dos clientes
> no sistema — assim sabe sempre quem lhe deve.
> *n = 0:* Ainda não vimos faturas emitidas. Quer que acompanhemos a primeira consigo? Responda a este email.

**O7** · email — **Subject:** Uma semana com a MozEconomia Cloud — alguma dificuldade?
> Há alguma coisa que ainda faz fora do sistema, ou que está a demorar mais do que devia? Diga-nos numa linha e
> resolvemos consigo.

**O15** · email — **Subject:** «Função» na «empresa»
> One function picked by use: stock (if POS and no stock entries), cobranças automáticas (if unpaid invoices),
> Patrão (if not installed), equipa (if one user). Two sentences + one link.

**O30 / U3** · email + WhatsApp `mz_proposta_anual` (87) — see §8.

## 7. Payment (formal register; WhatsApp from 87; email/SMS carry the 87 link)

### P1 — Fatura Emitida: email + SMS + WA `mz_fatura_emitida`
**Subject:** Fatura «FT-…» — MozEconomia Cloud | «empresa» *(unchanged)*

> Prezado(a) «empresa»,
>
> Segue em anexo a fatura do período «início – fim».
>
> | Fatura | «FT-…» | Emissão | «data» | Vencimento | «data» | Valor | «valor» (IVA incluído) |
>
> «COMO_PAGAR»
>
> «SUPPORT_LINE_BILLING»
> Com os melhores cumprimentos, MozEconomia Cloud

SMS:
> MozEconomia Cloud: fatura «FT» de «valor» emitida, vence a «dd-mm». Comprovativo: WhatsApp 87 444 4645. Ref. «FT».

WhatsApp · UTILITY · from 87:
> Prezado(a) {{1}}, foi emitida a fatura {{2}} da MozEconomia Cloud, no valor de {{3}}, com vencimento a {{4}}. Os dados de pagamento seguem no email. Depois de pagar, envie o comprovativo para este número.

Document header: the invoice PDF (frappe_whatsapp supports a document header).

### P2 — due −3 (`Lembrete 2`) · email only
**Subject:** A fatura «FT-…» vence em 3 dias
> Prezado(a) «empresa», lembramos que a fatura **«FT-…»** («valor») vence a **«data»**. Se já pagou, obrigado —
> envie-nos o comprovativo e não receberá mais lembretes. «COMO_PAGAR» «SUPPORT_LINE_BILLING»

### P3 — due day (`Lembrete 3`): email + SMS + WA `mz_fatura_vence_hoje`
**Subject:** A fatura «FT-…» vence hoje
> Prezado(a) «empresa», a fatura **«FT-…»** («valor») vence hoje. «COMO_PAGAR» «SUPPORT_LINE_BILLING»

SMS:
> MozEconomia Cloud: a fatura «FT» («valor») vence hoje. Comprovativo: WhatsApp 87 444 4645. Ref. «FT».

WhatsApp · UTILITY · from 87:
> Prezado(a) {{1}}, a fatura {{2}} da MozEconomia Cloud, no valor de {{3}}, vence hoje. Se já pagou, envie o comprovativo para este número e confirmamos no próprio dia útil.

### P4 — due +1 / +7 / +15 · email; +7 also SMS + WA `mz_fatura_em_atraso`
Keep today's texts (facts + the D+33 date + "os seus dados ficam intactos"; at +15 "se houver alguma dificuldade,
diga-nos — encontramos uma solução"). Changes: payment lines → «COMO_PAGAR»; support line → «SUPPORT_LINE_BILLING».

SMS +7 (unchanged except number format):
> MozEconomia Cloud: a fatura «FT» («valor») esta em atraso ha 7 dias. Sem pagamento, o acesso e suspenso a «dd-mm». WhatsApp 87 444 4645.

WhatsApp +7 · UTILITY · from 87:
> Prezado(a) {{1}}, a fatura {{2}} ({{3}}) venceu a {{4}} e ainda não registámos o pagamento. Sem regularização, o acesso será suspenso a {{5}}. Os seus dados ficam sempre intactos. Se já pagou, envie o comprovativo para este número.

### P5 — due +30 (`Suspensão em 3 dias`): email + SMS + WA `mz_suspensao_3_dias`
Keep today's email; «COMO_PAGAR», «SUPPORT_LINE_BILLING».

WhatsApp · UTILITY · from 87:
> Prezado(a) {{1}}, o seu acesso à MozEconomia Cloud será suspenso a {{2}} por falta de pagamento da fatura {{3}} ({{4}}). Os dados ficam intactos. Para evitar a suspensão, pague e envie o comprovativo para este número.

### P6 — Conta Suspensa (Email Template) — two causes
*Overdue:* keep today's text; replace payment wording with «COMO_PAGAR»; support line → billing.
*Trial ended (no activation):* replace the activation button:
> Para voltar a trabalhar, peça a activação: a nossa equipa trata de tudo consigo e o acesso volta no mesmo dia.
> [ «ACTIVATION_ASK» button ] · «SUPPORT_LINE_SALES»

### P7 — Annual renewal heads-up (new) · −30 and −7 days · email + WA `mz_renovacao_anual`
**Subject:** O plano anual da «empresa» renova a «data»
> Prezado(a) «empresa», o seu plano **«plano»** renova a **«data»**. A fatura de renovação («valor») será emitida
> nesse dia, com 7 dias para pagamento. Se quiser mudar de plano ou de dados de faturação, responda até lá.
> «SUPPORT_LINE_BILLING»

WhatsApp · UTILITY · from 87:
> Prezado(a) {{1}}, o seu plano anual da MozEconomia Cloud renova a {{2}}. A fatura de renovação, de {{3}}, será emitida nesse dia. Para alterar o plano ou os dados de faturação, responda a esta mensagem.

### B — Desk banner (instance, owner / System Manager only, never on Caixa)
| State | Colour | Text | Button |
|---|---|---|---|
| Issued, not due | grey | Fatura «FT-…» de «valor» vence a «data». | Como pagar |
| Due today / overdue < 7 | amber | A fatura «FT-…» de «valor» venceu a «data». | Como pagar |
| Overdue ≥ 7 | red | Fatura «FT-…» em atraso. O acesso será suspenso a «data». Os seus dados ficam intactos. | Como pagar |
"Como pagar" opens «COMO_PAGAR» in a dialog. The banner disappears when the invoice is paid.

---

## 8. Upsell to annual (relationship register; replies go to 87)

Saving shown is computed per plan, against the annual plan **of the same tier** (Básico → Básico Anual,
Premium → Premium Anual; `fixed_lines.annual_offer`): monthly 12 × «mensal» − «anual» (site prices: Premium
53 988 − 44 990 = **8 998 MT**, two months), semiannual 2 × «semestral» − «anual». A tier with no annual plan,
and Corporativo (per user), get no offer — never another tier's price.

### U1 — First subscription invoice paid, plan not annual · email only · soft introduction
The customer has barely used the paid service: thank them, plant the idea, no pressure.

**Subject:** Obrigado pelo pagamento da fatura «FT-…»

> «Olá, Nome»
>
> Recebemos o pagamento da fatura **«FT-…»**. Obrigado pela confiança.
>
> Para quando fizer sentido: no **plano anual** a «empresa» paga **«anual» por 12 meses** — **«poupança»** a menos
> por ano do que no plano «mensal/semestral». Não precisa de decidir agora; voltamos a falar quando completar o
> primeiro mês.
> «SUPPORT_LINE_SALES» «assinatura»

### U2 — Before the 2nd and 3rd monthly invoice; semiannual before the 2nd · email only
**Subject:** Antes da próxima fatura: o plano anual poupa «poupança»
> «Olá, Nome»
>
> A próxima fatura da «empresa» é emitida a **«data»**. Se mudar agora para o plano anual, essa fatura passa a
> ser a do ano inteiro — **«anual»**, com o que já pagou descontado — e poupa **«poupança»** por ano.
> [ **Quero passar ao plano anual** ] «assinatura»

### U3 = O30 — Business review at day 30 · email + WhatsApp `mz_proposta_anual` (87) · the real offer
Based on real use: the team is trained, the records are organised, the value is felt. Saving and credit always
use the customer's actual plan and what is left of the period already paid.

**Subject:** Um mês da «empresa» na MozEconomia Cloud

> «Olá, Nome»
>
> A «empresa» completou um mês na MozEconomia Cloud: **«n» faturas** emitidas, **«valor»** faturado, «u»
> pessoas a trabalhar no sistema.
>
> Como isto já faz parte do dia-a-dia, o **plano anual** é a escolha mais económica: **«anual» por 12 meses**,
> **«poupança»** a menos por ano. Os **«crédito»** que já pagou deste período são descontados na fatura anual.
>
> «PROVA»
>
> [ **Quero passar ao plano anual** ] → `wa.me/258874444645?text=Olá, quero passar a «instância» para o plano anual.`
>
> E diga-nos: o que podia ser melhor? Lemos todas as respostas.
> «assinatura»

WhatsApp · MARKETING · from 87:
> Olá {{1}}, a {{2}} completou um mês na MozEconomia Cloud. Obrigado! No plano anual poupa {{3}} por ano, e o que já pagou deste período é descontado. Responda "Quero o anual" e tratamos da troca.

Buttons (quick reply): "Quero o anual" · "Agora não".

(U2, before the 2nd/3rd invoice, stays as written and stops once the contract is annual.)

---

## 9. Win-back

### W1 — Trial Expirado D+1 · email + WA `mz_conta_em_pausa`
**Subject:** A conta da «empresa» está em pausa — nada se perdeu
> «Olá, Nome»
>
> O período de experiência terminou e a conta está em pausa. **Nada se perdeu**: «as n faturas,» os clientes, os
> artigos e as configurações estão exactamente como os deixou.
>
> Para continuar, peça a activação: instalamos nos seus computadores, formamos a sua equipa, e o plano só
> começa a contar nesse dia.
> «ACTIVATION_ASK» — button
> «SUPPORT_LINE_SALES» «assinatura»

WhatsApp · MARKETING · from 84:
> Olá {{1}}, a conta da {{2}} está em pausa, mas nada se perdeu: tudo o que registou continua lá. Responda a esta mensagem e a nossa equipa activa a conta consigo.

### W7 / W21 — Trial Expirado D+7 / D+21 · email
**Subject (D+7):** Os dados da «empresa» continuam guardados
**Subject (D+21):** Ainda podemos activar a conta da «empresa»
> Same body as W1, shorter; D+21 adds: "Se a MozEconomia Cloud não serviu ao seu negócio, diga-nos porquê —
> respondemos a todas as mensagens."

**Why they did not activate (D+7, WhatsApp MARKETING from 84 + the same list in the email):**
> Olá {{1}}, a conta da {{2}} continua guardada. Para melhorarmos, pode dizer-nos porque não continuou? Basta responder com o número: 1 Preço · 2 Falta de tempo · 3 Difícil de usar · 4 Falta uma função · 5 Escolhi outro sistema · 6 Empresa parada · 7 Já não tenho interesse.

Every answer is recorded on the Opportunity as a native **Lost Reason** (the AI on 84 maps the number; the team
does it by hand on email). 1, 2, 3 and 4 open a ToDo — those are recoverable. The monthly report groups them.

### WC — Conta Encerrada D+3 / D+30 · email
> «Olá, Nome»
>
> A conta da «empresa» foi encerrada, mas guardámos uma **cópia de segurança completa**. Se quiser voltar, a nossa
> equipa restaura a conta e activa-a consigo.
> «ACTIVATION_ASK» — button
> «SUPPORT_LINE_SALES» «assinatura»

### WR — Conta Reactivada (Email Template)
*Trial:* "O período de experiência foi prolongado até «data». Para não voltar a haver interrupção, peça já a
activação." + «ACTIVATION_ASK» (replaces the `activation_url` link).
*Paid:* unchanged.

---

## 10. AI first answer on 84 — facts the assistant uses

The system prompt is built from these facts only. Anything outside them → `handoff`.

**Who we are.** MozEconomia Cloud, da MOZ ECONOMIA, SA: software de faturação e gestão certificado pela
Autoridade Tributária de Moçambique. Na activação, a equipa instala a **MozEconomia Cloud nos computadores** de
todas as empresas (modo Caixa/POS para lojas, restaurantes e farmácias; modo Gestão para serviços e para quem
começou no Patrão). Todas as empresas podem usar também o **Patrão** no telemóvel, com a mesma conta.

**Patrão.** Visão do Negócio · Fature em Segundos (IVA calculado) · Registe Despesas com uma Foto · Saiba Quem lhe
Deve · Cotações na Hora. Google Play e App Store. Imprimir, partilhar e enviar ficam disponíveis depois de a
equipa activar a conta.

**Trial.** 14 dias (web) ou 30 dias (Patrão), sem compromisso. Nunca dizer "grátis".

**Activation.** Sempre feita pela equipa. Inclui a instalação nos computadores e a formação;
sem custo de instalação. O plano começa a contar no dia da activação. Para activar: chamar
`request_activation` e responder com A3. Pedir NUIT e endereço para a fatura.

**Plans and prices.** Only the plans published on mozeconomia.co.mz, in MZN with IVA. Read them from the
Subscription Plans; the site shows Básico 1 299 / 12 990, Profissional 2 999 / 29 990, Premium 4 499 / 44 990
(mês / ano, the year costs ten months), with 2 / 3 / 5 users (`mz_users_included`, decided 2027-01-02). Never invent discounts.

**Money.** Pagamentos, comprovativos, faturas em atraso, troca de plano → "Para pagamentos, fale com a nossa
equipa no WhatsApp +258 87 444 4645" + link. Never confirm a payment.

**Hand-off phrase.** "Vou passar a sua mensagem a uma pessoa da nossa equipa, que lhe responde em breve."

**Style.** pt-MZ, "fatura", tratamento por "você" implícito (sem "tu"), frases curtas, uma pergunta de cada vez,
sem emojis em excesso (no máximo um).

---

## 11. Patrão — notifications that keep the account alive

Goal: the owner opens Patrão several times a week because it tells them something useful about **their**
business. Each notice has one fact and opens one screen. These are product notices, not sales: no prices, no
activation pitch except the trial bridge (P9).

### What Patrão has today (2026-12-31)
| # | Notice | Where it runs | When | Toggle |
|---|---|---|---|---|
| 1 | "O IVA de «mês» vence em 3 dias" → Impostos | phone (local) | 3 days before the last day of the next month, 9h; Normal do IVA only | Preferências › prazos |
| 2 | "A fatura «FT» vence em 5 dias" (client) → fatura | phone (local) | 5 days before due, 9h, max 15 | Preferências › faturas |
| 3 | Agenda reminders (reunião, prazo, tarefa, pagamento, evento) | phone (local) | the alert set on the event, max 30 | per event |
| 4 | "Fatura «FT» vencida — «cliente» tem «valor» por pagar" | server push (Notification `System Notification` → Notification Log → Expo) | due +1, to the issuer + Accounts Manager | Avisos do MozEconomia Cloud |
| 5 | "A conta voltou a estar ativa" | server push | on reactivation | same |
| 6 | Payment reminders **to the business's customers** (−3, due day, +7, weekly to +84) | instance email | as set in Cobranças automáticas | per rule |

Gaps: nothing about quotations (the app knows "Passou da validade" but never says it), nothing when money comes
in, nothing about supplier bills, nothing for ISPC companies, no weekly picture of the business, nothing that
brings back an owner who stopped registering expenses, and the trial end is silent inside the app.

### Decided 2026-12-31 — what we build
Chosen by the user: the IVA notice changes from "deadline" to "IVA apurado + suggested date"; four new notices
are added; the other proposals (payment received, quote without answer, supplier bills, ISPC, trial bridge)
are dropped.

Server notices create a **Notification Log** for the owner/Accounts Manager: it shows in the desk bell and goes
to the phone by push (`patrao.push.on_notification_log`) with no new plumbing.

| # | Notice | Trigger | Runs | Opens |
|---|---|---|---|---|
| N1 | IVA apurado — início do mês | day **2** of each month, Normal do IVA only | server job (needs the month's figures) | Impostos › mapa do mês |
| N2 | IVA apurado — meio do mês | day **15**, Normal do IVA only, only if not marked as submitted | server job | Impostos |
| N3 | Resumo da semana | Monday 8h | server job (Notification has no weekly event) | Início |
| N4 | Cotação expira amanhã | Quotation `valid_till` −1, still open | instance `Notification` (System Notification, Days Before) | cotação, with the WhatsApp button |
| N5 | Sem despesas esta semana | 7 days after the last expense, re-armed at each new expense | phone (local), works offline | Digitalizar despesa |
| N6 | Fatura da subscrição emitida | our subscription invoice for the instance submitted | control → instance Notification Log (same path as `notify_account_active`) | Conta |
| N7 | Fatura da subscrição em aberto | due +1, still unpaid | same | Conta |

N1 **replaces** today's local "O IVA de «mês» vence em 3 dias" (#1 in the table above). N6/N7 never show an amount
or a payment link inside the app (store rule 3.1.3(c)): the details are in the email, and the overdue flow keeps
the existing pause sheet → WhatsApp 87.

**Texts (pt, Patrão spelling):**

**N1** — title: **IVA de «mês»: «valor» a entregar** *(or "«valor» a recuperar" when deductible > collected)*
> Vendas: «IVA liquidado» de IVA · Compras: «IVA dedutível». Sugerimos submeter a declaração até «dia 20 de mês».

**N2** — title: **Já submeteu o IVA de «mês»?**
> O IVA apurado está em «valor» (vendas «x» · compras «y»). Faltam «n» dias para a data sugerida, «dia 20». O
> prazo legal termina a «último dia do mês».

Suggested date = **day 20** of the month after the tax month (10 days before the legal deadline, the last day of
that month). **VAT credit** (a recuperar): the legal deadline is day 15, so the suggested date is **day 10** and N2
goes on **day 8**. Built 2026-12-31: `erpnext_mz/patrao/notices.py` (server) + Patrão app (prefs, "Já submeti",
local N5). Figures come from the same IVA map the Impostos screen shows; N2 recomputes them (late invoices).
"Submitted" = the owner taps **"Já submeti"** in Impostos (stored per company and month); then N2 is skipped.

**N3** — title: **Resumo da semana**
> Vendas «valor» · Por receber «valor» · «n» despesas registadas. Toque para ver o detalhe.

**N4** — title: **A cotação «Q» expira amanhã**
> «cliente» · «valor». Fale com o cliente antes de passar a validade.

**N5** — title: **Esta semana ainda não registou despesas**
> Fotografe os recibos e fica feito: o fornecedor, a data e os valores são lidos por si.

**N6** — title: **A fatura da sua subscrição foi emitida**
> Enviámos a fatura «FT» para o seu email, com os dados de pagamento.

**N7** — title: **A fatura da sua subscrição está em aberto**
> A fatura «FT» venceu a «data». Para evitar a pausa da conta, regularize — os dados estão no seu email.

Rules:
- **At most one push per person per day** (order N7 > N6 > N1/N2 > N4 > N3 > N5); none between 20h and 7h.
- Each notice has its own switch in Preferências, on by default; N6/N7 go to the account owner only and
  cannot be switched off.
- Measure: weekly active owners, and activation/payment rate with push on vs off.

**IVA figures (N1/N2) are not a verified tax liability.** The N1 body ends "Calculado com os documentos
registados.", and the suggested dates are validated by the accounting team before release.

**Next on the roadmap (not in this release):** N3 with the previous week's comparison ("Vendas 45.000 MT
(+12%)", invoices issued, expenses in MT), only with figures the records support; and "A cotação «Q» ainda não
teve resposta — já passaram 3 dias" (direct sales value for the customer).

---

## 12. Open points for the reviewer
1. Spelling of **activar/activação** (current ai_saas copy) vs **ativar/ativação** (Patrão store text, AO90). Pick one.
2. Segment → installation mode (§3).
3. Installation outside Maputo: remote? (changes A3 wording).
4. Semiannual plan price (U1/U2 saving).
5. Upgrade credit: credit note or discount (U1 says "é descontado" — true for both).
6. M-Pesa number (COMO_PAGAR).
7. Patrão store links.
8. WhatsApp template language: submit as **pt_PT** (Meta has no pt-MZ).
9. Patrão notices (§11): confirm the suggested IVA submission date (day 20) and that N6/N7 mean **our**
   subscription invoice (not the business's invoices to its customers). Accounting team validates the dates.

**Policies stay as today (decided 2026-12-31):** first invoice at activation with 7 days to pay for every
customer; suspension at due +33; "Confirmamos o pagamento no próprio dia útil" kept.
13. **Customer references** (DEMMA, UNISAFETY, CertiFlor, ONIX…): who asks them for permission and for a line.
14. **Installation outside Maputo:** remote, travel cost, or not covered (also point 3).
