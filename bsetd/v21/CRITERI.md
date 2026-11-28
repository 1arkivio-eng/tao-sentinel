# BSETD 2.1 – Forward test H3: regole fissate PRIMA di osservare qualsiasi dato prospettico (28-11-2026)

## Algoritmo congelato
`v21/congelato/` contiene copie esatte di `features.py` (1.0) e `segnali.py` (2.0); le impronte SHA-256 sono in `HASH.txt`.
`forward.py` si rifiuta di girare se un file congelato cambia. Punteggio: `H3_cusum_flussi` così com'è nel 2.0, senza modifiche.

## Cosa si registra ogni giorno (file solo in aggiunta, mai riscritti; catena di hash in `registro_hash.txt`)
- Strategie: H3 TOP 5, H3 TOP 10, momentum 30g TOP 5 (il benchmark più forte nel 2.0), casuale TOP 5 (seme = data), universo (tutte), TAO (= 0 in TAO; prezzo USD registrato).
- Per ogni segnale: timestamp UTC, netuid, registrazione, prezzo di riferimento (fotografia 00:00 UTC), prezzo di esecuzione
  (prezzo on-chain al momento dell'esecuzione del job), CUSUM, allarme CUSUM, shift dei flussi, flusso 30g, pool.
- Prezzi on-chain di tutte le subnet al momento dell'esecuzione (`prezzi_live.csv`): servono per i rendimenti a 7 e 30 giorni
  dal prezzo di esecuzione e per rilevare le cancellazioni (registrazione cambiata = cancellata, rendimento escluso e contato).

## Criteri di successo (tutti obbligatori, valutati solo con ≥ 90 giorni di segnali con rendimento maturo)
1. **Supera il casuale:** extra di H3 TOP 5 sopra il 95° percentile della distribuzione di 5.000 portafogli casuali con la stessa rotazione di H3, calcolata sugli stessi giorni prospettici.
2. **Supera il momentum:** differenza media giornaliera H3 − momentum 30g > 0 con intervallo al 90% (bootstrap a blocchi di h giorni) sopra lo zero.
3. **Vantaggio netto:** rendimento medio H3 TOP 5 − 1% di costi − media dell'universo > 0.
4. **Non dipende da una subnet:** l'extra resta > 0 togliendo la subnet che contribuisce di più.
5. **Regimi:** in nessun regime TAO con ≥ 20 giorni l'extra è sotto −2%.
6. **Fuori campione:** il segno dell'extra prospettico è uguale a quello storico (positivo) a 7 e a 30 giorni.
7. **Intervalli informativi:** l'intervallo al 95% dell'extra a 30 giorni è interamente sopra lo zero.

Il p-value non è usato da solo: servono tutti e sette i criteri. Se anche uno solo manca, il verdetto resta negativo.
Nessun parametro verrà modificato dopo aver visto i risultati; un'eventuale variante sarà una nuova ipotesi con un nuovo forward test.
