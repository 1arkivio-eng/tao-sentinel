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

---
## Aggiunta del 28-11-2026, prima di qualunque rendimento prospettico: verifiche di interpretazione (NON criteri nuovi)
I sette criteri restano invariati. Queste verifiche servono a leggere il verdetto e sono riportate accanto ai criteri.

**Date di verdetto fissate, nessun verdetto anticipato.** Il rapporto mostra i dati man mano, ma i criteri sono valutati solo alle scadenze:
- 7 giorni: **5 marzo 2027** (90 giorni di segnali dal 28-11-2026 + 7 giorni di maturazione);
- 30 giorni: **28 marzo 2027**.
Gli sguardi intermedi non cambiano nulla: nessuna modifica di H3, nessuna dichiarazione anticipata.

**A. Casuale abbinato.** Oltre al casuale con la stessa rotazione (criterio 1), un secondo casuale estrae ogni subnet dalla stessa fascia di
liquidità e di anzianità (terzili del giorno) di quella scelta da H3, mantenendo la rotazione del 71%. Si riportano anche le caratteristiche
di H3 e dei casuali: concentrazione della frequenza di selezione (HHI), permanenza media, ingressi e uscite al giorno.

**B. TAO e USD.** I rendimenti sono riportati in TAO (obiettivo del test) e in USD (prezzo TAO registrato al segnale e all'esito).

**C. Liquidabilità.** Slippage di un pool a prodotto costante (andata e ritorno ≈ 2 × importo / riserva TAO del pool), più lo 0,1% di
commissioni per lato, per capitali di 500, 2.000 e 5.000 € divisi in 5 posizioni uguali (TAO/EUR registrato al segnale).

**D. Incertezza corretta per la dipendenza temporale.** Per la serie giornaliera dell'extra: errore standard di Newey-West (ritardi = h)
e numero effettivo di osservazioni indipendenti, N_eff = T / (1 + 2 Σ autocorrelazioni). I 90 giorni di segnali non sono 90 osservazioni
indipendenti: a 30 giorni N_eff sarà dell'ordine di 3–6.

---
## Aggiunta del 7-12-2026: H8, premio delle subnet piccole (nuova ipotesi, registrata prima dei dati prospettici)
Registro: `bsetd/rapido/registro_h8.csv`. Valutazione con gli stessi sette criteri e la stessa data di verdetto a 30 giorni (28-3-2027),
partendo dal primo giorno registrato. Storico (in campione): quintile più piccolo − più grande +6,6% a 30 giorni, IC95 da −4,6% a +16,1%.
Il premio giornaliero dello studio esterno (0,5–1% al giorno) NON è stato replicato sui dati storici (+0,05% al giorno).
Le ipotesi in forward test diventano tre (H3, H7, H8): al verdetto si applica la correzione per test multipli tra le tre.
