# Prenotazioni e accoglienza

Il percorso [Visite e prenotazioni](http://127.0.0.1:8000/visits/) usa il catalogo delle mostre e le sessioni Django. Per le richieste di scrittura servono il cookie e il [token CSRF](accounts.md). Inviare i corpi come oggetti JSON.

## Gestione amministrativa

La pagina [Prenotazioni](http://127.0.0.1:8000/dashboard/bookings/) è riservata ad Admin e Head Admin. All’apertura mostra le prenotazioni confermate in ordine di visita. Si può cercare per nominativo, codice completo o prefisso del codice e filtrare per mostra, data, turno e stato. «Azzera filtri» comprende anche le visite concluse, le assenze e gli annullamenti.

GET `/api/staff/bookings/?page=1&state=confirmed` restituisce otto righe per pagina, il numero di pagina, il totale dei risultati e delle pagine. I filtri aggiuntivi sono `q`, `exhibition`, `date` e `slot`. Senza `page` resta disponibile l’elenco completo per l’accoglienza.

Aprendo una prenotazione si consultano i dettagli del gruppo, i biglietti, il braccialetto e il limite di uscita. QR e PDF sono disponibili per le prenotazioni attive. Il personale può creare una prenotazione senza account visitatore tramite «Crea prenotazione visitatore». La registrazione di un ingresso rimane un’operazione separata.

In modifica, il turno corrente include nel calcolo dei posti disponibili il gruppo già prenotato. Le modifiche mantengono le tariffe originarie. Il server ricontrolla i posti alla conferma. La modifica e l’annullamento richiedono una motivazione e generano un avviso per le prenotazioni associate a un account.

## Visitatore

Le disponibilità sono pubbliche. L’ospite può scegliere mostra, data, turno e composizione del gruppo prima di registrarsi o accedere. Il browser conserva temporaneamente gli identificativi della scelta e le quantità durante l’accesso. Alla conferma il server ricalcola disponibilità e tariffe in una transazione. Una selezione provvisoria non blocca posti.

| Operazione | Percorso | Regola |
|---|---|---|
| Elenco | GET `/api/bookings/` | Solo prenotazioni personali, con storico degli ultimi due anni dalla data della visita |
| Conferma | POST `/api/bookings/` | Fino a 60 minuti prima inclusi, da 1 a 5 persone, condizioni accettate |
| Riepilogo | GET `/api/bookings/<code>/` | Stato, date, biglietti, totale, braccialetto e orario di uscita |
| Modifica | PATCH `/api/bookings/<code>/` | Almeno 60 minuti prima di entrambi i turni. La mostra deve essere la stessa |
| Disdetta | DELETE `/api/bookings/<code>/` | Fino a 60 minuti prima del turno inclusi |
| QR | GET `/api/bookings/<code>/qr/` | PNG contenente l’UUID della prenotazione |
| Prenotazione | GET `/api/bookings/<code>/pdf/` | PDF A5 nella lingua selezionata con codice, orari, biglietti e totale |

Per esempio, per riservare quattro posti si invia il seguente corpo indicando un turno effettivamente disponibile.

```json
{
  "slot_id": 12,
  "full_count": 2,
  "reduced_count": 1,
  "free_count": 1,
  "terms_accepted": true
}
```

La risposta 201 contiene `booking_code`. L’intestatario può prenotare per altri e non è tenuto a presentarsi. La somma dei biglietti comprende solo le persone che visiteranno la mostra. Una sola prenotazione attiva per account e mostra è ammessa fino al limite di uscita del turno o alla disdetta.

Una modifica accetta i campi relativi al turno e alle quantità. Per passare da due a tre interi si può inviare `{"full_count":3}`. Le quantità omesse restano invariate. Il calcolo esclude i posti già riservati dalla prenotazione in modifica. Con disponibilità insufficiente si riceve 409 e la prenotazione iniziale rimane valida. Se il listino è cambiato, `price_notice` avvisa che le tariffe originali si applicano anche ai biglietti aggiunti.

Il QR serve per cercare la prenotazione. Soltanto l’intestatario e il personale autenticato possono leggere o scaricare il documento. Un PDF scaricato prima di una modifica potrebbe essere superato. Il personale deve verificare lo stato corrente nel sistema. I documenti di prenotazioni annullate, concluse o senza presentazione non sono più scaricabili.

## Accoglienza

Dal pannello [Admin](http://127.0.0.1:8000/admin/) selezionare **Crea prenotazione visitatore**. Admin e Head Admin possono inserire un solo nominativo per il gruppo. In sede è possibile utilizzare i posti residui fino alla fine della fascia di ingresso, anche se la prenotazione online è già chiusa. Il limite di 60 persone in sala viene ricontrollato a ogni ingresso.

| Operazione | Percorso |
|---|---|
| Ricerca | GET `/api/staff/bookings/?q=Rossi&date=2027-01-16&exhibition=7&slot=12` |
| Nuova prenotazione in sede | POST `/api/staff/bookings/` con le quantità, il turno, la conferma delle condizioni e il campo `guest_name` |
| Riepilogo | GET `/api/staff/bookings/<code>/` |
| Modifica e annullamento | PATCH o DELETE `/api/staff/bookings/<code>/` con campo `reason` obbligatorio |
| Ingresso o uscita | POST `/api/staff/bookings/<code>/movements/` |
| Presenze e ingressi | GET `/api/staff/attendance/` |

Tutti i filtri di ricerca sono facoltativi. Il campo `q` accetta il nominativo o il codice letto da uno scanner che inserisce testo. Il personale può anche incollare il codice. L’app non attiva la fotocamera. Le variazioni amministrative producono una notifica sul profilo per le prenotazioni associate a un account.

Al primo ingresso l’addetto verifica il pagamento e le agevolazioni dell’intero gruppo. Il sistema registra il momento della verifica e la modalità di pagamento, senza acquisire documenti sanitari o dati bancari. Se l’importo è positivo occorre scegliere tra `cash`, `card` e `other`. Se l’importo è zero il server assegna `free`. Gli ingressi successivi dello stesso gruppo conservano la registrazione iniziale. Per registrare l’entrata di due persone si invia `{"direction":"entry","people":2,"payment_verified":true,"payment_method":"card"}`. Per l’uscita di una persona si invia `{"direction":"exit","people":1}`.

L’ingresso è consentito dall’inizio del turno fino alla sua fine esclusa. La permanenza aggiuntiva estende il termine di uscita. Il sistema impedisce di riutilizzare i biglietti già consumati, superare i posti del gruppo o registrare più uscite che ingressi. L’uscita può essere registrata anche dopo il termine. Chi rimane oltre l’orario continua a occupare un posto fino alla registrazione dell’uscita.

La risposta del riepilogo distingue visitatori presenti, permanenze aggiuntive, ritardi, persone entrate oggi, prenotazioni che hanno registrato un ingresso oggi e gruppi senza alcun ingresso a turno concluso. Le presenze dipendono dalla registrazione dei movimenti da parte del personale. Non è previsto il rilevamento automatico delle persone in sala.

## Accoglienza

Da Dashboard → Accoglienza, Admin e Head Admin accedono a `/visits/`. La stessa URL mostra al visitatore il proprio profilo. La richiesta `GET /api/staff/reception/` restituisce le presenze, la disponibilità del turno in corso e le prenotazioni della giornata, comprese le persone ancora presenti dai giorni precedenti. Il parametro `slot` include anche il turno aperto dalla dashboard. Gli orari seguono il fuso Europe/Rome.

La ricerca accetta un nominativo, le prime cifre del codice oppure il codice completo contenuto nel QR, incollato o acquisito tramite un lettore che funziona da tastiera. Il codice completo permette la consultazione anche fuori giornata. La prenotazione in sede per il turno corrente mantiene separata la registrazione dell’ingresso. In assenza di un turno disponibile il pulsante apre la procedura di prenotazione con scelta della data.

Al primo ingresso l’addetto verifica le agevolazioni e il pagamento dell’intero gruppo. Nei successivi ingressi parziali la verifica resta valida. La conferma invia a `POST /api/staff/bookings/<uuid>/movements/` anche i valori visualizzati di turno, quantità di biglietti, ingressi e uscite nel campo `expected`. Se nel frattempo sono cambiati, il server restituisce 409 e l’interfaccia ricarica i dati. Il conteggio delle presenze diminuisce solo registrando le uscite, anche oltre l’orario previsto.

## Collaudo

Dalla radice del progetto in PowerShell eseguire `Set-Location gallery` e poi `..\.venv\Scripts\python.exe manage.py test bookings`. Django crea un database SQLite temporaneo su file, separato da quello di sviluppo.

Il [test dell’ultimo posto](../gallery/bookings/tests.py) predispone 29 prenotati su 30 e avvia due richieste da connessioni distinte tramite una barriera. Controlla una risposta 201, una 409 e 30 posti totali. Dopo la disdetta della prenotazione confermata, il secondo visitatore riprova e ottiene il posto. La transazione SQLite in modalità IMMEDIATE racchiude verifica dei posti e scrittura. Il test riguarda due richiedenti concorrenti su un singolo server locale.
