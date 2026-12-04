# ADR-051: Date con fuso orario (Z4)

## Status
**Accepted** (2026-12-02; Roadmap 3, punto Z4, ultima voce).

## Context
- Il backend creava le date con `datetime.utcnow()`: ore in UTC ma senza fuso. Python la sta togliendo, e la suite dei test dava più di 4.000 avvisi.
- Le date arrivavano al frontend senza fuso, e ogni pagina le leggeva a modo suo.
  - Alcune aggiungevano una `Z`.
  - Altre no, e il browser leggeva l'ora come locale. Lo storico delle conversazioni mostrava così l'ora UTC come se fosse quella italiana: una o due ore indietro.
- Mischiare date con e senza fuso fa fallire i confronti (`TypeError`). Serviva farlo ovunque nello stesso momento.

## Decision
1. **Un orologio solo:** `app/core/clock.py`. `utc_now()` restituisce l'ora attuale con il fuso UTC. `utcnow()` e `utcfromtimestamp()` non si usano più; lo controlla `tests/unit/test_dates_have_a_zone.py`.
2. **Colonne del database: `UTCDateTime`.**
   - In Postgres la colonna resta un `timestamp` in UTC: nessuna migrazione.
   - Quello che entra viene convertito in UTC.
   - Quello che esce porta il fuso.
   - Una data vecchia senza fuso vale come UTC, com'era scritta.
3. **Verso il frontend:** ISO 8601 con lo scostamento (`+00:00`). Il frontend legge ogni data con `lib/time.ts` (`parseTime`, `timeOf`). Accetta `Z`, `+00:00` e le date senza fuso dei file vecchi, sempre come UTC.
4. **La catena dell'audit non cambia.** Nell'hash la data entra sempre nella forma di prima: UTC senza fuso. Così i record scritti prima di questa modifica si verificano ancora (lo controlla un test).
5. **Le ore locali restano locali** dove sono volute: promemoria, nomi degli screenshot, calendario Google.

## Consequences
- I test non danno più avvisi: da 4.340 a 0.
- Le ore mostrate nel Control Plane sono giuste in ogni fuso.
- Una nuova colonna di date va dichiarata `UTCDateTime`; un test lo controlla.
