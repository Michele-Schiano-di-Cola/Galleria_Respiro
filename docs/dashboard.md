# Dashboard amministrativa

Accedere con un account del personale e aprire [Dashboard](http://127.0.0.1:8000/dashboard/). I dati sono calcolati a partire da mostre, turni, prenotazioni e movimenti in SQLite. L’installazione iniziale non inserisce valori di esempio.

## Accessi

| Sezione | Admin | Head Admin |
|---|---|---|
| Panoramica e monitoraggio | Sì | Sì |
| Statistiche, confronto e report operativi | Sì | Sì |
| Analisi e report economici | No | Sì |

La voce economica rimane visibile con un lucchetto agli Admin. Il controllo viene eseguito sul server per pagina, API ed esportazioni. Un accesso vietato restituisce HTTP 403. La verifica del pagamento della singola prenotazione rimane disponibile in accoglienza.

## Panoramica e monitoraggio

L’API GET `/api/dashboard/live/` viene richiamata ogni dieci secondi o premendo Aggiorna. Il timestamp indica l’ultimo aggiornamento ricevuto. Le presenze dipendono dagli ingressi e dalle uscite registrati dagli addetti. La scadenza del braccialetto non determina un’uscita automatica.

La panoramica mostra persone in sala, ingressi odierni, persone prenotate al primo turno futuro e persone oltre l’orario di uscita. Se non è in corso una mostra, la pagina indica la prossima mostra pubblicata e la sua data di inizio, quando disponibile. Selezionando un braccialetto si apre il dettaglio del turno con capienza, prenotati, ingressi, uscite e presenze. Il collegamento «Apri in accoglienza» filtra le prenotazioni per turno. Gli avvisi segnalano ritardi, almeno 54 persone presenti su 60 e inizio del prossimo turno entro dieci minuti. L’indicatore circolare cambia colore al 60%, 80% e 100%.

## Statistiche

La pagina [Statistiche](http://127.0.0.1:8000/dashboard/statistics/) usa GET `/api/dashboard/statistics/` e calcola il riepilogo operativo. Selezionare una mostra per abilitare il confronto con una seconda. La ripartizione tra canali usa il numero di prenotazioni. Le presenze e le mancate presentazioni contano le singole persone.

| Indicatore | Calcolo |
|---|---|
| Giorni di apertura | Date locali distinte con almeno un turno iniziato |
| Ingressi registrati | Somma delle persone nei movimenti di entrata |
| Media giornaliera | Ingressi divisi per i giorni di apertura |
| Tasso di prenotazione | Posti prenotati divisi per posti offerti, compresi i turni futuri selezionati |
| Occupazione effettiva | Ingressi divisi per capienza complessiva dei turni iniziati |
| Mancate presentazioni | Persone prenotate senza ingresso divise per quelle attese nei soli turni terminati |
| Prenotazioni online | Prenotazioni online divise per prenotazioni online e in sede |

Le prenotazioni annullate e i turni disattivati sono esclusi. Una percentuale priva di denominatore appare come trattino. I grafici mostrano ingressi per giorno, ingressi per fascia e distribuzione dei canali. Il pulsante «Per fascia» raggruppa gli ingressi per ora di inizio del turno. «Dati del grafico» mostra i valori esatti in tabella. Il confronto affianca gli indicatori delle due mostre selezionate.

## Analisi economica

La pagina [Analisi economica](http://127.0.0.1:8000/dashboard/finance/) e la sua API GET `/api/dashboard/finance/` sono riservate agli Head Admin. Gli importi nelle API sono in centesimi. Gli incassi registrati sommano le tariffe conservate nelle prenotazioni con pagamento verificato. Al primo ingresso si registra l’intero gruppo una sola volta. I biglietti sono quelli delle prenotazioni verificate. L’incasso medio divide l’incasso registrato per le persone effettivamente entrate. Gli incassi potenziali comprendono le prenotazioni future confermate e ancora da verificare.

I due grafici presentano incassi giornalieri e importi per metodo. Un precedente pagamento con metodo mancante figura come non specificato. Le gratuità hanno valore economico nullo. Il sistema registra le verifiche effettuate dal personale e non elabora transazioni bancarie.

## Filtri ed esportazioni

I filtri aggiornano automaticamente i risultati e restano attivi al cambio di lingua. Le esportazioni CSV e PDF usano gli stessi filtri.

I parametri `show` e `compare` usano identificativi di mostra. Il confronto riguarda solo le statistiche operative. Il periodo segue la data locale del turno in Europe/Rome. Sono disponibili `period=all`, `today`, `7`, `30`, `month`, `year` e `custom`. Mese e anno correnti arrivano a oggi. Per comprendere anche le prenotazioni successive alla giornata corrente usare tutte le date o un intervallo personalizzato con `start` ed `end` inclusi in formato AAAA-MM-GG.

Aggiungere `csv/` o `pdf/` al percorso del report per scaricare gli indicatori filtrati. Esempio di confronto in PDF per un intervallo personalizzato

```text
/api/dashboard/statistics/pdf/?show=1&compare=2&period=custom&start=2027-01-01&end=2027-02-28
```

I CSV usano UTF-8 e il separatore punto e virgola. I PDF riassumono gli indicatori in una pagina A4. I report non includono dati nominativi. I grafici utilizzano la distribuzione locale di [Chart.js 4.5.1](../gallery/static/vendor/chartjs/LICENSE.md).

## Verifica

Dalla cartella `gallery` eseguire `..\.venv\Scripts\python.exe manage.py test dashboard`. I [test](../gallery/dashboard/tests.py) verificano permessi, soglie, conteggi, periodi, confronto, modalità di pagamento e report.
