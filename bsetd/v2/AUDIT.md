# BSETD 2.0 – audit statistico e definizione delle metriche

## Controlli eseguiti
| Rischio | Come è stato controllato |
|---|---|
| Leakage / look-ahead | Tutte le variabili sono finestre mobili sul passato. CUSUM e z-score usano media e deviazione standard spostate di un giorno. BOCPD è online. Le soglie dei regimi usano percentili "expanding", cioè solo il passato. La calibrazione stima la mappa rango→probabilità solo con etichette note al giorno t (giorno ≤ t−h). |
| Disponibilità delle variabili | Fotografia on-chain alle ~00:00 UTC; il segnale del giorno t usa quella fotografia. **Robustezza:** esecuzione il giorno dopo (colonne `lag1_`). Il tempo di blocco è stimato a 12 s: possibile scarto di alcune ore sull'orario della fotografia. |
| Survivorship bias | Ogni registrazione di un netuid è un asset distinto; le 67 subnet cancellate o riassegnate restano nel campione finché esistono. Se una subnet sparisce prima dell'orizzonte l'etichetta è vuota: **sensibilità** con rendimento ipotetico −50% (colonne `dereg50_`). |
| Finestre sovrapposte | I rendimenti a h giorni calcolati ogni giorno si sovrappongono: gli intervalli usano un **bootstrap a blocchi** di lunghezza h. **Verifica:** su 40 selezioni casuali i p-value sotto 0,05 sono il 0% (7g) e il 7% (30g), coerenti con il 5% atteso. |
| Purged walk-forward / embargo | BSETD 1.0: riaddestramento ogni 14 giorni con dati fino a t−h (embargo = orizzonte) e calibrazione su un blocco cronologico separato. BSETD 2.0: nessun parametro stimato sui rendimenti, tranne la calibrazione (stessa regola). |
| Costi e liquidità | 1% andata e ritorno. Universo: pool ≥ 300 TAO, ≥ 14 giorni dal lancio. Una posizione da 0,05–0,10 TAO è < 0,05% del pool: lo slippage è trascurabile rispetto all'1%. |
| Test multipli | 5 ipotesi fissate prima dei risultati × 3 orizzonti = 15 test. p unilaterali da bootstrap, **correzione di Holm**. |
| Stabilità | Extra per trimestre; extra togliendo la subnet che contribuisce di più; extra per regime TAO e per regime delle subnet. |

## Metriche: come sono calcolate e cosa rappresentano
- **extra_vs_universo:** ogni giorno, rendimento medio a h giorni (in TAO) delle prime 5 subnet per punteggio, meno il rendimento medio di tutte le subnet investibili. È la media su tutti i giorni (portafogli sovrapposti, uno nuovo ogni giorno).
- **top5_netto_vs_TAO:** rendimento delle prime 5 meno l'1% di costi. Tenere TAO vale 0, perché i rendimenti sono già misurati in TAO.
- **IC_medio:** correlazione di rango giornaliera tra punteggio e rendimento futuro, su tutte le subnet, non solo le prime 5.
- **falsi_segnali:** quota delle prime 5 con rendimento negativo. **crolli:** quota sotto −20%.
- **brier_skill:** 1 − Brier/Brier della frequenza di base. Maggiore di 0 vuol dire probabilità utili; minore o uguale a 0 vuol dire meglio usare la frequenza storica.

## Perché nel rapporto 1.0 le metriche sembravano incoerenti
1. **L'AUC era calcolata mescolando tutti i giorni.** Una parte veniva dal riconoscere i *giorni* in cui saliva tutto il mercato, non le *subnet* migliori. Il test con le etichette mescolate dentro ogni giorno dava 0,58–0,60 invece di 0,5. La metrica corretta per scegliere le subnet è quella dentro lo stesso giorno: 0,606 a 7g e 0,555 a 30g.
2. **Il modello 1.0 riconosceva la volatilità, non la direzione:** nel quintile più alto c'erano più rialzi forti ma anche più crolli (2% → 9% a 7g). L'AUC sopra 0,5 conviveva così con un rendimento delle prime 5 uguale alla media.
3. **La strategia simulata** ("strat_rend_totale", "sharpe") capitalizzava periodi non sovrapposti, solo ~10 a 30 giorni. Un solo periodo eccezionale bastava a produrre +494%. Nel 2.0 queste cifre sono state sostituite da medie giornaliere con bootstrap.
4. **Brier vicino alla base:** le probabilità del 1.0 non aggiungevano informazione rispetto alla frequenza storica.
