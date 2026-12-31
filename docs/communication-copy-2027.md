# MozEconomia Cloud — communication copy 2027

Every message from the trial to the paying customer, written for review **before** any Notification, Email
Template or WhatsApp template changes. **The goal of every message is more paid sales**: each one moves the lead
one step closer to the installation, and the installation closes with the first invoice of the plan. Plan: `trial-manual-activation.md`. Voice: builds on
`communication-copy-review.md` (2026-08-28). Bodies are pt-MZ; everything around them is English.

How to review: read §1–§3 once (they change many messages at a time), then each message in §4–§9. Mark
changes next to the message. Placeholders in `«»` are filled by the system.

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

---

## 2. Fixed lines (written once, reused verbatim)

These replace the constants in `install.py` and the copies in `fixtures/notification.json`.

**SUPPORT_LINE_SALES** (relationship emails)
> Responda a este email ou escreva-nos no WhatsApp **+258 84 216 7117**.

**SUPPORT_LINE_BILLING** (billing emails)
> Dúvidas sobre faturas e pagamentos: WhatsApp **+258 87 444 4645** ou cloud@mozeconomia.co.mz.

**ACTIVATION_PROMISE** (replaces `TRIAL_PROMISE` "Activar não custa nada…")
> A activação é feita pela nossa equipa, consigo: instalamos a MozEconomia Cloud nos computadores da «empresa»,
> preparamos o sistema para o seu negócio e formamos quem vai trabalhar com ele. Não há custo de instalação.
> O plano começa a contar no dia da activação.

**ACTIVATION_ASK** (replaces `CALL_OFFER` "20 minutos connosco…") — the one CTA of every activation message
> **Responda a esta mensagem para marcarmos a instalação nos seus computadores.**

Button (email pill / WhatsApp URL button), always to 84 with the instance prefilled:
> **Marcar a instalação** → `wa.me/258842167117?text=Olá, quero activar a conta «instância» e marcar a instalação.`

The inbound hook looks for **"activar a conta «instância»"** (also sent by the Patrão pause sheet, §6 A2).

**«MODO»** — one phrase from the installation mode (§3), used where a message describes the installation:
- Gestão: "no modo **Gestão** — faturas, clientes, compras, stock e relatórios"
- POS: "no modo **Caixa (POS)** para as vendas no balcão, e **Gestão** no computador do escritório"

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
| P1 | Invoice issued | email + SMS + WA `mz_fatura_emitida` (UTILITY) | 87 | Pay in 7 days | F |
| P2 | due −3 | email | — | Reminder | F |
| P3 | due day | email + SMS + WA `mz_fatura_vence_hoje` (UTILITY) | 87 | Pay today | F |
| P4 | due +1 / +7 / +15 | email (+ SMS +7, WA `mz_fatura_em_atraso` +7) | 87 | Fact + suspension date | F |
| P5 | due +30 | email + SMS + WA `mz_suspensao_3_dias` (UTILITY) | 87 | Action notice | F |
| P6 | due +33 | email "Conta Suspensa" | — | Why; data safe; way back | F |
| P7 | Annual renewal −30 / −7 | email + WA `mz_renovacao_anual` (UTILITY) | 87 | No surprise | F |
| B1–B3 | Desk banner (owner) | in product | — | Invoice state | F |
| U1 | 1st subscription invoice paid, plan not annual | email + SMS + WA `mz_proposta_anual` (MARKETING) | 87 | Annual offer | R |
| U2 | Before 2nd and 3rd monthly invoice; semiannual before 2nd | email | — | Offer again, once | R |
| U3 | Pós-Contrato Dia 33 (existing) | email | — | + one line on the annual plan | R |
| W1 | Trial Expirado D+1 | email + WA `mz_conta_em_pausa` (MARKETING) | 84 | Nothing lost; ask activation | R |
| W7 | Trial Expirado D+7 / D+21 | email | — | Same, softer | R |
| WC | Conta Encerrada D+3 / D+30 | email | — | Copy kept; way back | R |
| WR | Conta Reactivada | email | — | Back; next step | R |
| AI | Inbound on 84 | WA free text | 84 | AI first answer (§9) | R |

---

## 5. Trial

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

### T3w — WhatsApp `mz_ainda_nao_entrou` · MARKETING · from 84 · only if never logged in
> Olá {{1}}, a conta da {{2}} está pronta mas ainda não entrou. Se a ligação do email não funcionou, ou se prefere que a nossa equipa configure consigo, responda a esta mensagem.

Buttons (quick reply): "Enviem nova ligação" · "Quero ajuda".

### TCw — WhatsApp `mz_conta_parada` · MARKETING · from 84 · on Trial At Risk (Cooling/Cold)
> Olá {{1}}, vimos que a conta da {{2}} está parada há alguns dias. Quer que alguém da nossa equipa lhe mostre como emitir as faturas da sua empresa? É só responder a esta mensagem.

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
> Olá {{1}}, hoje termina o período de experiência da {{2}}. Responda a esta mensagem e tratamos da activação ainda hoje. Os seus dados ficam intactos.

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

### A3 — Reply to an activation request (team, WhatsApp free text or email; also the AI's hand-off wording)
> Olá «Nome», obrigado! Já registámos o pedido de activação da «empresa».
> Para a instalação, que dia e hora lhe dá jeito esta semana? Diga-nos quantos computadores vai usar
> («POS: quantas caixas e o computador do escritório» / «Gestão: quem vai trabalhar no sistema») e o endereço.
> Para a fatura do plano, envie-nos também o **NUIT** e o **endereço** da empresa.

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
> Prezado(a) {{1}}, o acesso da {{2}} à MozEconomia Cloud será suspenso a {{3}} por falta de pagamento da fatura {{4}} ({{5}}). Os dados ficam intactos. Para evitar a suspensão, pague e envie o comprovativo para este número.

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
> Prezado(a) {{1}}, o plano anual da {{2}} na MozEconomia Cloud renova a {{3}}. A fatura de renovação, de {{4}}, será emitida nesse dia. Para alterar o plano ou os dados de faturação, responda a esta mensagem.

### B — Desk banner (instance, owner / System Manager only, never on Caixa)
| State | Colour | Text | Button |
|---|---|---|---|
| Issued, not due | grey | Fatura «FT-…» de «valor» vence a «data». | Como pagar |
| Due today / overdue < 7 | amber | A fatura «FT-…» de «valor» venceu a «data». | Como pagar |
| Overdue ≥ 7 | red | Fatura «FT-…» em atraso. O acesso será suspenso a «data». Os seus dados ficam intactos. | Como pagar |
"Como pagar" opens «COMO_PAGAR» in a dialog. The banner disappears when the invoice is paid.

---

## 8. Upsell to annual (relationship register; replies go to 87)

Saving shown is computed per plan: monthly 12 × «mensal» − «anual» (today 53 988 − 29 990 = **23 998 MT**);
semiannual 2 × «semestral» − «anual».

### U1 — First subscription invoice paid, plan not annual · email + SMS + WA `mz_proposta_anual`
**Subject:** Obrigado pelo pagamento — e uma forma de poupar «poupança» por ano

> «Olá, Nome»
>
> Recebemos o pagamento da fatura **«FT-…»**. Obrigado!
>
> A «empresa» está no plano **«plano»**. No **plano anual** paga **«anual» por 12 meses** — uma poupança de
> **«poupança»** por ano face ao «mensal/semestral». O que já pagou neste período é descontado.
>
> Para mudar, basta responder a este email ou escrever-nos no WhatsApp de pagamentos. Tratamos da troca e enviamos
> a fatura do plano anual com o desconto.
>
> [ **Quero passar ao plano anual** ] → `wa.me/258874444645?text=Olá, quero passar a «instância» para o plano anual.`
> «assinatura»

SMS:
> MozEconomia Cloud: obrigado pelo pagamento! No plano anual a «empresa» poupa «poupança» por ano. Para mudar: WhatsApp 87 444 4645.

WhatsApp · MARKETING · from 87:
> Olá {{1}}, recebemos o pagamento da fatura {{2}}. Obrigado! Sabia que no plano anual a {{3}} poupa {{4}} por ano? O que já pagou é descontado. Responda "Quero o anual" e tratamos da troca.

Button (quick reply): "Quero o anual".

### U2 — Before the 2nd and 3rd monthly invoice; semiannual before the 2nd · email only
**Subject:** Antes da próxima fatura: o plano anual poupa «poupança»
> «Olá, Nome»
>
> A próxima fatura da «empresa» é emitida a **«data»**. Se mudar agora para o plano anual, essa fatura passa a
> ser a do ano inteiro — **«anual»**, com o que já pagou descontado — e poupa **«poupança»** por ano.
> [ **Quero passar ao plano anual** ] «assinatura»

### U3 — Pós-Contrato Dia 33 (existing) · add one paragraph, only if not annual
> P.S. — Muitos clientes passam ao plano anual depois do primeiro mês: poupam «poupança» por ano. Se lhe
> interessar, responda a este email.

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

**Plans and prices.** Only the plans published on mozeconomia.co.mz, in MZN with IVA. Today: Premium Mensal
4 499 MT · Premium Anual 29 990 MT (6 utilizadores). Never invent discounts.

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
that month). Figures come from the same IVA map the Impostos screen shows; N2 recomputes them (late invoices).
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

---|---|---|---|---|
| P1 | **Resumo da semana:** «valor» em vendas · «valor» por receber · «n» despesas. | Monday 8h, weekly | server job (Notification has no weekly event) creating a Notification Log | Início |
| P2 | **Pagamento recebido:** «cliente» pagou «valor» da fatura «FT». | Payment Entry (Receive) submitted | server Notification, to the invoice issuer | fatura |
| P3 | **A cotação «Q» para «cliente» expira amanhã.** Fale com o cliente antes de passar a validade. | Quotation `valid_till` −1, status open | server Notification | cotação (with the WhatsApp button) |
| P4 | **A cotação «Q» ainda não teve resposta.** Já passaram 3 dias. | Quotation date +3, status open | server Notification | cotação |
| P5 | **Tem «valor» a pagar a «fornecedor» até «data».** | Purchase Invoice due −2, outstanding > 0 | server Notification | despesa |
| P6 | **O ISPC do «n.º» trimestre vence em «n» dias.** | ISPC deadline −5 (dates to confirm with the accountant) | phone (local), like #1, ISPC only | Impostos |
| P7 | **O mapa de IVA de «mês» está pronto.** Envie-o ao contabilista. | day 5 of the month, Normal do IVA | phone (local) | Impostos |
| P8 | **Esta semana ainda não registou despesas.** Fotografe os recibos e fica feito. | 7 days after the last expense (re-armed at each expense) | phone (local) | Digitalizar despesa |
| P9 | **Faltam 3 dias do período de experiência.** Peça a activação à nossa equipa. / **Hoje é o último dia…** | trial −3 and end day | control → instance Notification Log (same path as `notify_account_active`) | WhatsApp 84, "Olá, quero activar a conta «instância»." |

Rules:
- **At most one push per person per day** from P1–P8 (the most useful wins); none between 20h and 7h.
- Every new notice has its own switch in Preferências, on by default; P9 cannot be switched off while in trial.
- Local notices (P6–P8) work without internet, like #1–#3.
- Spelling: the app uses **ativa/ativar** (store text), the funnel copy uses activar — see open point 1.
- Measure: weekly active owners in trial, and trial → activation rate for owners with push on vs off.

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
   subscription invoice (not the business's invoices to its customers).
