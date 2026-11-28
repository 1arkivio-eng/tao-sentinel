# BSETD – Bittensor Subnet Early Trend Detection

Prototipo quantitativo per stimare la probabilità che l'alpha di una subnet **sovraperformi TAO** a 7, 30 e 90 giorni.
Solo lettura: nessuna transazione, nessuna chiave.

## Fonti dati (tutte pubbliche, nessuna chiave)
| Fonte | Cosa | Come |
|---|---|---|
| Chain Bittensor, nodo archivio `archive.chain.opentensor.ai` e nodo pubblico OnFinality | storico giornaliero per netuid: `SubnetTAO`, `SubnetAlphaIn`, `SubnetAlphaOut`, `SubnetVolume` (cumulato), `SubnetTaoInEmission`, `SubnetAlphaInEmission`, `NetworkRegisteredAt`, `SubnetworkN`, `FirstEmissionBlockNumber`, `SubtokenEnabled`; identità `SubnetIdentitiesV3` | JSON-RPC `state_queryStorageAt` a un blocco per giorno (00:00 UTC) |
| CoinGecko `/coins/bittensor/market_chart` | prezzo TAO in USD giornaliero | API pubblica gratuita |
| GitHub | storia dei commit (data, autore) del repo dichiarato nell'identità on-chain | `git clone --bare --filter=blob:none` (nessuna API) |

**Non disponibili senza chiavi o non ricostruibili nel tempo:** numero di holder e loro concentrazione storica, movimenti dei singoli wallet,
validator attivi, ricavi, utenti effettivi, social (X, Reddit). Taostats richiede una chiave; Taosis blocca i server automatici.
Questi dati **non sono stati inventati né stimati**: le variabili corrispondenti mancano dal modello.

## Pipeline
1. `raccolta.py` – database storico (`data/storico.csv`), incrementale.
2. `github.py` – identità on-chain e commit (`data/identita.json`, `data/commit.csv`).
3. `features.py` – pannello giornaliero, un asset per registrazione (netuid riusati = subnet diverse, le cancellate restano: niente survivorship bias); indicatori: rendimenti 1/3/7/14/30, accelerazione, RSI 7/14, MACD, distanza da EMA 7/14/30/50, volatilità, volume/mcap, variazione liquidità, flusso netto di staking (Δriserva TAO − emissioni), quota e variazione della quota di emissioni, neuroni, attività GitHub (commit e autori a 30 giorni, accelerazione), forza relativa vs mediana delle subnet, divergenze flusso/prezzo e volume/prezzo.
4. `modello.py` – modelli A (accumulazione), B (fondamentali), C (breakout), ensemble; LightGBM o regressione logistica; probabilità calibrate (isotoniche) su una porzione cronologica separata; walk-forward con riaddestramento ogni 14 giorni ed embargo pari all'orizzonte (niente look-ahead); costo 1% andata e ritorno.
5. `qualita.py` – verifica indipendente: buchi, salti di prezzo, confronto con Taosis, stabilità dell'AUC nel tempo, intervallo bootstrap del rendimento extra, **test con etichette mescolate** (deve dare AUC ≈ 0,5).
6. `classifica.py` – classifica del giorno, liste TOP, anomalie, `rapporto.html`.

Obiettivo: rendimento dell'alpha **in TAO** (cioè relativo a TAO) oltre +5% (7g), +15% (30g), +30% (90g). Classi: forte (>2×soglia), moderata, neutrale, sottoperformance.
Universo investibile: pool ≥ 300 TAO, ≥ 14 giorni dal lancio (i lanci sono gestiti dall'allarme lanci).
