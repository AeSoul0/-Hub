# ADR-079: Voce a stati e impegno dei modelli

## Status
**Accepted** (2026-12-03; richiesto dall'utente dopo Z10). Aggiorna l'ADR-040 (punto 3 e «Alternatives considered»).

## Context
- **La voce partiva tardi.** Con l'ADR-040 si sentiva qualcosa solo dopo tutta la risposta e il Critic, perché leggere la bozza avrebbe fatto sentire testo non controllato. Con il traguardo dei 2 s alla prima parola, la prima frase va letta mentre la risposta si sta ancora scrivendo.
- **Non tutto il testo ha lo stesso valore.** Il ragionamento dell'Architect cambierà. Una risposta che il Critic controllerà può tornare indietro. La risposta a una domanda semplice, senza strumenti che cambiano qualcosa, invece non cambia più: per queste il Critic è già saltato (`AEHUB_CRITIC_SIMPLE`, PR #159).
- **La voce di un report di agenti** era la prima frase più «il resto è nello storico della run», quando il modello non aveva scritto una versione parlata.
- **L'impegno dei modelli** non si poteva scegliere: ogni modello ragionava quanto voleva.

## Decision
1. **Tre stati per il testo**, con etichetta in inglese nel Nucleo accanto alla bozza:
   - **`processing`:** il lavoro dell'Architect, cioè ragionamento che cambierà;
   - **`refining`:** una risposta che il Critic controllerà, o sta controllando, e che può rimandare indietro. Il Critic non scrive nella bozza, ma quando lavora lo stato diventa `refining`;
   - **`final`:** una risposta che non cambia più. Lo è quando il Critic la salterà (domanda semplice, ruolo triage o fast worker, nessuno strumento che cambia qualcosa, contesto fidato) oppure quando l'ha appena accettata.

   Il runtime decide lo stato prima di ogni turno del modello (`_draft_state`). La bozza lo porta in ogni `answer.delta` e lo annuncia con `answer.state` quando cambia.
2. **Si parla solo del testo `final`, frase per frase mentre si scrive** (`DraftStream._speak`):
   - ogni frase finita passa dal filtro di uscita (`OutputGuardrail`), perde i segni del markdown ed esce come `answer.speak`;
   - il Nucleo la sintetizza appena arriva e la suona dopo quella prima (`speakLive`);
   - l'ultima frase, senza punto finale, parte quando il modello finisce;
   - **la voce si ferma** (`answer.hush`) se il testo smette di essere leggibile (codice, elenco, tabella, formula, oppure oltre 1.500 caratteri): alla fine si sente la versione parlata;
   - **la voce si ferma anche** se la bozza non era la risposta (`answer.reset`), cioè il modello è passato a uno strumento;
   - se la risposta è stata detta tutta così, la risposta finale porta `spoken_live: true` e il Nucleo non la ripete.

   Il vincolo dell'ADR-040 resta: non si sente niente che il controllo previsto non abbia visto. Queste risposte non passano mai dal Critic per scelta (PR #159), e il filtro di uscita controlla ogni frase prima che parta.
3. **Il report degli agenti si sente nella sua versione parlata:**
   - se il modello ha scritto il blocco `<spoken>`, si usa quello. È già una versione parlata, scritta con la risposta e controllata dal Critic (`SPOKEN_MISMATCH`);
   - se non l'ha scritto e il report non si può leggere com'è, **il fast worker lo riscrive** (`voice_version`) in una-tre frasi brevi, senza markdown, nella lingua dell'utente. Il risultato passa dal filtro di uscita;
   - se il fast worker non risponde entro 6 s, oppure fallisce o scrive troppo, resta la regola di prima (la prima frase e «il resto è nello storico»).
4. **I comandi istantanei a voce rispondono «Fatto: …»:**
   - una chiamata breve al fast worker (`done_line`) descrive cosa è stato fatto;
   - se non risponde entro 1,5 s, o non comincia con «Fatto:», si usa la frase fissa del comando, come prima;
   - i comandi scritti restano immediati, con la loro frase fissa.
5. **Impegno dei modelli** (IMPOSTAZIONI → Modelli, `AEHUB_MODEL_EFFORT`):
   - livelli **low · medium · high · xhigh · max**. Vuoto vuol dire il predefinito di ogni modello;
   - va a ogni richiesta come impostazione `thinking` di Pydantic AI, che la scrive nella forma di ogni provider. Un livello che il modello non ha diventa il più vicino che ha. A un modello che non ragiona non arriva niente;
   - le chiamate rapide (versione parlata, «Fatto: …») usano sempre `low`;
   - **OpenRouter** ora usa il modello OpenRouter di Pydantic AI, che manda l'impegno come lo vuole OpenRouter (`reasoning: {effort}`). I nomi senza fornitore (per esempio `auto`) restano su Chat Completions semplice.

   **Cosa arriva davvero a ogni provider.** Ho letto il corpo HTTP inviato, con un trasporto finto (`tests/unit/test_model_effort.py`):

   | Provider | Campo | Valori |
   | --- | --- | --- |
   | OpenAI | `reasoning.effort` | low…xhigh (max → xhigh) |
   | OpenRouter | `reasoning: {effort, enabled}` | low…max (OpenRouter adatta max al modello) |
   | Anthropic (Opus 4.8) | `output_config.effort` + `thinking: adaptive` | low…max |
   | Anthropic (Sonnet/Haiku 4.5) | `thinking.budget_tokens` | 2.048…32.768 token |
   | Gemini 3 | `thinkingConfig.thinking_level` | LOW, HIGH… |
   | Groq (gpt-oss) | `reasoning_effort` | low, medium, high (xhigh e max → high) |
   | Locale (Ollama, LM Studio) | niente | il modello usa il suo predefinito |

   I valori accettati coincidono con quelli degli SDK installati, che li ricavano dalle specifiche delle API: OpenAI `ReasoningEffort`, Anthropic `OutputConfigParam.effort`, Groq `reasoning_effort`, Gemini `ThinkingLevel`. Le pagine di documentazione dei provider non sono raggiungibili dal container di sviluppo. **Per il server locale** non c'è un campo comune verificato, quindi non si manda niente.

## Consequences
- **Tempo alla prima parola:** in un test, un modello finto che scrive per 0,6 s fa partire la prima frase dopo circa 0,1 s, invece che a risposta finita e controllata. Il resto del tempo è la sintesi della prima frase: Piper in locale, o la voce cloud.
- **Un costo nuovo:** un report senza versione parlata costa una chiamata al fast worker, e un comando istantaneo a voce ne costa un'altra. Entrambe usano `low` e sono limitate nel tempo.
- **Una frase si può sentire due volte:** se una risposta letta dal vivo diventa codice o elenco dopo la prima frase, la voce si ferma e alla fine si sente la versione parlata, che può ripetere quella frase.
- **Test:**
  - `tests/agent_engine/test_voice_states.py`: stati, voce frase per frase, filtro di uscita, arresto, versione parlata, «Fatto: …», tempo alla prima frase;
  - `tests/unit/test_model_effort.py`: impostazione e corpo HTTP di ogni provider;
  - `frontend/tests/voiceStates.test.tsx`: etichetta dello stato, voce dal vivo nell'ordine giusto, nessuna ripetizione, arresto.

## Alternatives considered
- **Leggere la bozza di ogni risposta:** si sentirebbe testo che il Critic può ancora rimandare indietro. Resta scartato, come nell'ADR-040. Si legge dal vivo solo ciò che il Critic non controllerebbe comunque.
- **Il fast worker riscrive sempre il report, anche quando il modello ha scritto `<spoken>`:** costerebbe una chiamata in più a ogni comando, e la sua versione non passerebbe dal Critic. Si usa solo quando manca.
- **Un impegno per ruolo:** più fine, ma una scelta sola è più chiara. Si può aggiungere se serve.
