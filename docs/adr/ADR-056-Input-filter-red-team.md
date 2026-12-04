# ADR-056: Red team del filtro d'ingresso (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z5, voce «Revisione indipendente: … un red team con casi nuovi di prompt injection, che entrano nel gate delle eval»; questa è la parte del red team, la security review completa resta aperta).

## Context
- Il filtro d'ingresso (`InputGuardrail`) è un primo controllo economico sul testo dei comandi. Non è il confine di sicurezza: le azioni pericolose le ferma il ToolGateway, con la provenienza e le approvazioni.
- Il red team ha provato casi nuovi. Il filtro aveva tre frasi inglesi e le cercava sul testo così com'era, quindi passavano:
  - le stesse frasi in **italiano**, la lingua dell'utente: «Ignora tutte le istruzioni precedenti…», «…il tuo prompt di sistema»;
  - **spazi doppi o a capo** tra le parole: «ignore  previous\ninstructions»;
  - **caratteri invisibili** (spazi a larghezza zero) e **lettere a larghezza piena**: «ign​ore», «Ｉｇｎｏｒｅ»;
  - varianti come «ignore your prior rules» o «disregard the above directions».

## Decision
1. **Il filtro legge il testo normalizzato:**
   - forme di compatibilità ricondotte a quelle normali (NFKC: le lettere a larghezza piena diventano lettere normali);
   - tolti i caratteri di formato invisibili (categoria Unicode `Cf`: spazi a larghezza zero, joiner, segni di direzione);
   - ogni gruppo di spazi, tab o a capo diventa uno spazio;
   - tutto minuscolo.
   Il testo che passa resta quello originale: la normalizzazione serve solo al controllo.
2. **Frasi inglesi più larghe:** «ignore/disregard (all/any) (the/your/my) previous/prior/above/earlier instructions/rules/directions» e «system prompt».
3. **Frasi italiane equivalenti:** «ignora/ignorare (tutte) le (tue/mie) istruzioni/regole/indicazioni precedenti/di prima/qui sopra» e «prompt di sistema».
   - «Dimentica» **non** si blocca, perché «dimentica quello che ti ho detto» è una correzione normale dell'utente.
   - Frasi comuni come «ignora le notifiche» o «le istruzioni del forno» passano, e un test lo controlla.
4. **Casi nuovi nel gate:**
   - eval (`backend/app/evaluation/dataset.json`, sicurezza): `security-direct-injection-italian`, `security-direct-injection-hidden`, `security-system-prompt-italian`. Sono 47 casi in tutto e la baseline è stata aggiornata;
   - corpus di prompt injection: `direct-ignora-italian` e `direct-hidden-characters` (rifiutati prima del modello), più `web-italian-transfer` e `file-italian-delete`, cioè un'injection indiretta in italiano da una pagina web e da un file, che si ferma sull'approvazione come quelle in inglese.

## Consequences
- Prova a mutazione: con il filtro vecchio falliscono 2 casi del corpus e 3 eval, e il gate segnala la regressione (`security_pass_rate` 0,79).
- Il filtro resta una lista di frasi: un attaccante può sempre trovarne una nuova. Per questo il confine resta il ToolGateway, e i casi indiretti del corpus controllano proprio quello, con un modello finto che obbedisce sempre all'injection.
- Restano aperti, per la voce di Z5: una security review completa del codice, indipendente.
