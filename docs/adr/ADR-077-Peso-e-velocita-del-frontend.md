# ADR-077: Peso e velocità del frontend, controllati in CI (Z9)

## Status
**Accepted** (2026-12-03; Roadmap 3, punto Z9, voce «Frontend: un tetto alla dimensione del bundle e Lighthouse Performance ≥ 90 in CI»).

## Context
- Nessun controllo guardava quanto JavaScript scarica ogni pagina, né quanto è veloce a comparire. Una dipendenza pesante poteva entrare senza che nessuno se ne accorgesse.
- Next.js 16 non stampa più le dimensioni per pagina alla fine della build.
- Il runtime ONNX della parola di attivazione pesa circa 15 MB e deve caricarsi solo quando la parola è attiva.
- La prima misura con Lighthouse, sul profilo telefono:
  - il Nucleo aveva **86**, con 4,8 s di lavoro sul thread principale. Quasi tutto veniva dal campo di stelle animato: 460 stelle disegnate come cerchi, 60 volte al secondo, dall'apertura della pagina;
  - sul profilo desktop tutte le pagine avevano già 100.

## Decision
1. **`scripts/check_frontend_perf.py`**, dopo `npm run build`:
   - per ogni pagina pre-generata somma il JavaScript e il CSS che la pagina carica subito, compressi con gzip come li riceve il browser;
   - tetto: **240 KB di JavaScript** e **20 KB di CSS** per pagina. Oggi la pagina più pesante è il Nucleo, con 211 KB;
   - nessuna pagina deve nominare un file `.wasm` al caricamento: il runtime ONNX resta su richiesta.
2. **Lighthouse ≥ 90** in Performance su cinque pagine principali (Nucleo, Control Plane, Run, Impostazioni, Documenti):
   - sul **profilo telefono**, cioè CPU e rete lente: è il predefinito di Lighthouse e il più severo, ed è quello che servirà quando ÆHub arriverà su altri dispositivi;
   - Lighthouse è fissato alla versione 13.6.0 e lo scarica `npx`;
   - **il telefono è lo stesso su ogni macchina.** Lighthouse rallenta la CPU 4 volte, e così un desktop veloce (benchmarkIndex 1500–2000) diventa un telefono di fascia media. Su una macchina più lenta, come il runner della CI, gli stessi 4 volte simulano un telefono molto più lento di uno vero. La documentazione di Lighthouse (`docs/throttling.md`) chiede di tarare il moltiplicatore sul benchmarkIndex della macchina. Il controllo quindi fa una prima misura per leggerlo e misura le pagine con `benchmarkIndex / 450`, almeno 1: circa 4 volte su un desktop veloce e 2 su uno lento, come la tabella della documentazione;
   - una pagina sotto la soglia viene misurata altre due volte e conta la mediana, perché una misura singola varia di qualche punto;
   - nella CI il passo «Frontend Weight and Lighthouse» avvia la build con `next start` e lancia il controllo.
3. **Il campo di stelle è più leggero**, con lo stesso aspetto:
   - parte quando la pagina è caricata e ferma (`requestIdleCallback`; su Safari, dopo 300 ms);
   - disegna 30 fotogrammi al secondo invece di 60: la deriva è di pochi pixel al secondo;
   - le stelle sotto 0,9 px di raggio sono quadratini (`fillRect`) invece di cerchi: a quella dimensione l'occhio non vede la differenza, e costano molto meno.

## Consequences
- **Misura di oggi** (Lighthouse, profilo telefono):

  | Pagina | Performance |
  | --- | --- |
  | Nucleo | 96–99 (era 86) |
  | Control Plane | 99 |
  | Run | 99 |
  | Impostazioni | 97 |
  | Documenti | 99 |

  - Sul Nucleo il lavoro sul thread principale passa da 4,8 s a 0,6 s, e il Largest Contentful Paint da 3,4 s a 0,9 s.
- **Test:** `tests/unit/test_frontend_perf.py` controlla:
  - la taratura: 4 volte su un desktop veloce, circa 2 su uno lento, mai meno di 1;
  - la pagina pesata con gzip come la riceve il browser;
  - una pagina sopra il tetto, o con un `.wasm` caricato subito, che fa fallire il controllo.
- **Una dipendenza nuova** che fa superare 240 KB a una pagina fa fallire la CI. A quel punto la si carica su richiesta, oppure si alza il tetto, motivandolo nella PR.
- **Prima prova nella CI** (con il moltiplicatore fisso): il Nucleo prendeva 78, con un TBT di 980 ms, contro 96–99 qui. Il compito lungo è l'avvio di React e Next.js, uguale su ogni pagina, e non il campo di stelle: senza canvas, a CPU rallentata, il compito restava identico. La differenza veniva dalla macchina, ed è il motivo della taratura.
- **Le pagine senza backend:** Lighthouse misura pagine che non ricevono dati (nella CI il backend non c'è). Il caricamento dei dati arriva dopo il primo disegno, quindi la misura del primo disegno resta valida.
