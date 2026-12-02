# ADR-054: Il preventivo dei compiti lunghi (Z4)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z4, voce «Preventivo per i compiti lunghi: costo e tempo stimati mostrati con il piano. Oltre una soglia scelta in IMPOSTAZIONI, chiede prima di partire»).

## Context
- Un compito lungo scrive un piano in più passi (`plan_steps`, ADR-047) e poi lavora passo per passo. Prima di questa decisione l'utente vedeva il piano, ma non quanto sarebbe costato né quanto ci sarebbe voluto.
- I limiti della run (costo massimo, tempo attivo) fermano un compito che esagera, ma solo quando il costo è già speso. Per un compito caro o lento l'utente vuole poter dire «no» prima.

## Decision
1. **La stima nasce con il primo piano** di una run di primo livello (`app/agent_engine/plan_estimate.py`). A quel punto la run ha già fatto le sue prime chiamate al modello, quindi si conoscono il costo e il tempo di una chiamata per questo compito, questo modello e questo contesto:
   - stima = quanto è già speso + (passi × 2 + 2) × 1,5 chiamate × costo e tempo medi di una chiamata;
   - 2 chiamate per passo (il lavoro e il segno del passo), 2 finali (la risposta e il controllo del Critic), × 1,5 perché il contesto cresce con i risultati dei passi;
   - se il tempo non è ancora misurato, una chiamata vale 8 s.
   - È una cifra di massima e si dice così («circa»). Non è un limite: a fermare la run restano i limiti della run.
2. **Si salva nel piano** (`plan["estimate"]`, con `cost_usd`, `seconds`, `steps`) e viaggia con lui:
   - nell'evento `plan.updated`;
   - nelle viste della run (`LiveRun`, `RunDetail`), come `PlanEstimate`;
   - dopo una ripresa, perché il piano ora sopravvive alla ripresa (`worker_context["plan"]`); questo corregge anche `plan_step` dopo un'approvazione.
3. **Due soglie in IMPOSTAZIONI**, gruppo limiti: `AEHUB_PLAN_CONFIRM_COST` (0,5 USD) e `AEHUB_PLAN_CONFIRM_MINUTES` (10 minuti). 0 spegne una soglia; un valore non valido conta come spento.
4. **Oltre una soglia la chiamata a `plan_steps` chiede l'approvazione**, con il meccanismo che esiste già (ADR-037):
   - la run si ferma in `waiting_approval`;
   - l'approvazione in attesa porta la stima (`PendingApproval.estimate`), e il Control Plane la mostra con «Questo compito supera le soglie scelte in IMPOSTAZIONI.»;
   - a voce la domanda diventa «Il piano ha N passi: costa circa X USD e ci vogliono circa M minuti. Procedo? Sì o no.» (o la versione inglese).
   - Con un **sì** il piano si scrive e la run continua.
   - Con un **no** la run si chiude come `cancelled`, con «The plan was not confirmed: its estimate is over the limits set in Settings.», tradotto nella pagina RUN.
5. **Solo il primo piano** fa la stima: riscrivere il piano a metà lavoro non chiede di nuovo. Le sotto-run non la fanno: conta la stima della run che le ha delegate.

## Consequences
- Il Nucleo (RunsPanel), la pagina della run e la scheda dell'approvazione mostrano «Stima: circa 0,80 USD · circa 12 min» accanto al piano.
- Test:
  - `tests/agent_engine/test_plan_estimate.py`: la formula, le soglie, la domanda a voce; da capo a fondo: sotto soglia (stima nel piano, nell'evento e nella pagina della run), sopra soglia con il sì (l'approvazione e la domanda portano la stima, la run finisce), sopra soglia con il no (la run si chiude e dice perché);
  - `frontend/tests/estimate.test.ts`, `runs.test.tsx` e `components.test.tsx`: la riga della stima, la stima in RunsPanel e nella scheda dell'approvazione.
- La stima sbaglia quando le prime chiamate non somigliano alle successive (per esempio un passo con uno strumento lento). Per questo resta «circa» e non sostituisce i limiti della run.
