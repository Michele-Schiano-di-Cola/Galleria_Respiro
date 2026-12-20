# Galleria Respiro · Progetto del database

La galleria simulata ha sede a Napoli. Il sito parte in italiano e permette di scegliere l’inglese. La prenotazione identifica una fascia oraria della mostra ed è valida per tutto il gruppo. Cambiare lingua conserva la stessa mostra, gli stessi turni e la stessa disponibilità.

![Diagramma delle cinque entità e delle loro relazioni](relationships.png)

[Diagramma vettoriale](relationships.svg)

## 1. Come leggere il diagramma

La chiave primaria (PK) identifica una riga. Una chiave esterna (FK) rimanda alla riga di un’altra tabella. Il simbolo UQ indica un valore univoco. La cardinalità 0..N ammette da zero a molte righe collegate.

| Relazione | Cardinalità e significato |
|---|---|
| Exhibition → ExhibitionTranslation | Una bozza può avere da zero a due versioni. Per la pubblicazione si propongono entrambe le versioni complete, italiana e inglese. |
| Exhibition → TimeSlot | Ogni fascia appartiene a una sola mostra. Una bozza può essere vuota. Una mostra pubblicata ha almeno un turno. |
| TimeSlot → Booking | Una fascia può ricevere molte prenotazioni. Ogni prenotazione riguarda un solo turno. |
| User → Booking | Un account può effettuare più prenotazioni nel tempo. Ogni gruppo ha un unico account di riferimento. |

Il diagramma rappresenta le entità del progetto. Le tabelle tecniche che Django utilizza per sessioni, gruppi e permessi restano fuori dallo schema. Le scelte di implementazione seguenti sono proposte per il prototipo.

## 2. Dati e vincoli

### User · account

Il modello `accounts.User` estende `AbstractUser`. L’email univoca viene salvata in minuscolo e identifica l’utente al login. Il profilo permette di modificare nome e cognome. Django gestisce l’hash della password e le sessioni. Il diagramma riporta solo i campi principali.

Un visitatore attivo può prenotare. Il personale ha `is_staff` attivo e gli Head Admin hanno anche `is_superuser` attivo. Un vincolo del database esclude la combinazione di superutente senza accesso staff. Il ruolo è calcolato a partire da questi campi. Le [regole di gestione degli account](accounts.md) si applicano sul server.

Il codice di prenotazione da solo non autorizza la modifica di una prenotazione. Il collegamento con lo storico e la gestione delle prenotazioni alla cancellazione dell’account saranno definiti nel modulo prenotazioni.

### Exhibition · mostra

| Campo | Significato e regola |
|---|---|
| `id` | Identificatore della mostra. |
| `status` | `draft` o `published`. Le date distinguono mostre future, in corso e trascorse. |
| `start_date`, `end_date` | Primo e ultimo giorno inclusi, con fine uguale o successiva all’inizio. |
| `slot_minutes`, `slot_capacity` | Durata di 60 o 120 minuti. Massimo di 30, 35 o 40 nuovi ingressi. |
| `allow_extension` | Attivabile solo con 30 ingressi. Due gruppi completi possono raggiungere 60 paganti. |
| `price_cents` | Prezzo unitario in centesimi di euro. Con 1.200 centesimi il biglietto costa 12 €. |
| `cover_image` | Percorso dell’immagine condivisa tra le due versioni linguistiche. |

Il servizio di pubblicazione controlla in una transazione che il calendario sia valido, che esistano i contenuti richiesti e che sia rispettato il vincolo di una mostra alla volta. Per il primo prototipo si propone di riservare l’intero periodo della mostra, estremi inclusi. Le bozze possono sovrapporsi finché restano private.

### ExhibitionTranslation · contenuti localizzati

La riga contiene `id`, la chiave esterna `exhibition_id`, il codice `language_code` e i testi `title`, `theme`, `description`, `image_alt`. Il codice è limitato a `it` ed `en`. La coppia mostra e lingua è univoca.

| exhibition_id | language_code | title | theme |
|---|---|---|---|
| 7 | it | La luce del Golfo | Napoli tra pittura e scultura |
| 7 | en | Light of the Gulf | Naples in painting and sculpture |

Questi contenuti sono dimostrativi. L’amministratore inserisce le due versioni nella stessa scheda mostra. Etichette, navigazione ed errori usano i cataloghi di traduzione dell’applicazione. Le chiavi JSON rimangono in inglese. Si propone di ricordare la scelta IT/EN con un cookie anche per gli ospiti, dando precedenza all’italiano al primo accesso. Il comportamento predefinito di Django può consultare anche la lingua del browser, quindi la precedenza va gestita e collaudata esplicitamente. [Documentazione Django sulla selezione della lingua](https://docs.djangoproject.com/en/5.2/topics/i18n/translation/#how-django-discovers-language-preference).

### TimeSlot · fascia di ingresso

Ogni fascia ha `id`, `exhibition_id`, `starts_at`, `ends_at` e `wristband_color`. Gli orari sono istanti memorizzati in UTC e visualizzati nel fuso di Napoli, `Europe/Rome`, anche sull’interfaccia inglese. Il codice colore resta uguale nelle due lingue.

- Il database impedisce la ripetizione della coppia mostra e ora di inizio e richiede una fine successiva all’inizio.
- Il servizio di generazione verifica durata, giorni di apertura, assenza di sovrapposizioni e colori distinti nella giornata. Sono ammessi turni adiacenti.
- Se l’estensione è attiva, l’uscita massima coincide con la fine del turno successivo contiguo della stessa mostra e giornata. Se manca un turno idoneo, vale la fine della fascia prenotata.

### Booking · prenotazione

| Campo | Significato e regola |
|---|---|
| `id`, `booking_code` | Identificatore interno e codice univoco mostrato al visitatore. |
| `user_id`, `time_slot_id` | Account dell’intestatario e turno scelto. Dal turno si risale alla mostra. |
| `party_size` | Numero totale di persone, compreso l’intestatario, da 1 a 5. |
| `unit_price_cents` | Prezzo del singolo biglietto al momento della conferma. Una variazione successiva del listino lascia invariato il totale già comunicato. |
| `created_at`, `cancelled_at` | Data di creazione e data di disdetta facoltativa. Una disdetta deve essere successiva o uguale alla creazione. |

Si propone di ricavare lo stato dalla data di disdetta e dagli orari del turno. Una prenotazione con `cancelled_at` nullo occupa posti. Una disdetta conserva lo storico. Lo storico documenta le visite prenotate e non certifica l’ingresso fisico.

È ammessa una sola prenotazione attiva per account e mostra, anche su giorni differenti. Il servizio dovrà verificarla nella stessa transazione che assegna i posti, risalendo dal turno alla mostra. Un vincolo di unicità condizionato su utente e turno protegge anche dai duplicati nella stessa fascia. Dopo la disdetta è possibile prenotare di nuovo se la fascia è disponibile. [Vincoli dei modelli Django](https://docs.djangoproject.com/en/5.2/ref/models/constraints/#uniqueconstraint).

Il calendario settimanale prevede chiusura il lunedì, apertura dalle 10:00 alle 18:00 il martedì, mercoledì, giovedì e domenica, e dalle 10:00 alle 20:00 il venerdì e il sabato. Tutti gli orari sono locali.

L’intestatario può modificare il numero di persone da 1 a 5 e scegliere un turno disponibile anche in un’altra data della stessa mostra. Nel ricalcolo dei posti si esclude la prenotazione in modifica. Il controllo e il salvataggio avvengono insieme. Se la nuova fascia appartiene a un’altra mostra o non ha abbastanza posti, la prenotazione originale resta invariata.

## 3. Calcoli e operazioni

| Valore | Calcolo |
|---|---|
| Posti prenotati | Somma delle dimensioni dei gruppi con prenotazione valida nella fascia. |
| Ingressi disponibili | Capienza del turno meno posti prenotati nel turno. |
| Affollamento potenziale | Posti prenotati nel turno più le persone del turno precedente autorizzate a rimanere. |
| Importo da pagare in galleria | Dimensione del gruppo moltiplicata per il prezzo unitario conservato nella prenotazione. |

Per «Visita in tranquillità» si escludono prima le fasce che non possono ospitare tutto il gruppo. Fra le altre si scelgono quelle con minore affollamento potenziale. La stima cambia con le prenotazioni. Chi rimane dal turno precedente non consuma un secondo ingresso.

Il servizio di prenotazione verifica la disponibilità e salva l’intero gruppo nella stessa transazione. Una disdetta può essere eseguita dall’intestatario prima dell’inizio del turno. I servizi devono preservare le prenotazioni esistenti in caso di modifica o rimozione di una mostra.

**Esempio.** Una fascia da 30 posti ha già 27 persone prenotate. Un gruppo di tre trova esattamente posto e, a 12 € per biglietto, riceve un totale di 36 € da pagare in sede. Se 18 visitatori del turno precedente possono restare, dopo la conferma la stima arriva a 48. La disdetta del gruppo ripristina tre posti e riporta la stima a 45.

## 4. Verifica preliminare su SQLite

Su uno schema ridotto in memoria sono state accettate le otto configurazioni valide e respinte le quattro con estensione incompatibile. Per una mostra con due traduzioni, sette prenotazioni da 5, 5, 5, 5, 5, 2 e 3 persone hanno restituito 30 posti occupati in entrambe le lingue. La query selezionava la lingua richiesta prima di sommare le persone. Annullando il gruppo da tre, il totale è sceso a 27 sia in italiano sia in inglese. La nuova prenotazione dello stesso utente ha riportato il totale a 30.

Il database ha respinto una traduzione duplicata, una lingua diversa da IT ed EN, gruppi da 0 o 6 persone e un duplicato attivo sullo stesso turno. Una modifica del prezzo da 12 a 14 € ha lasciato a 36 € l’importo della precedente prenotazione per tre persone. Questi risultati riguardano il modello sperimentale. Restano da verificare le migrazioni definitive, l’interfaccia e le API Django.

## 5. Verifiche previste sul prototipo

- Aprire il sito da un browser configurato in inglese senza preferenze salvate. La prima pagina deve comparire in italiano.
- Passare da IT a EN dopo avere scelto tre posti. Verificare che mostra, data, turno, importo e disponibilità restino invariati e che il cambio lingua non crei prenotazioni.
- Rifiutare una traduzione duplicata e una seconda mostra pubblicata che occuperebbe lo stesso periodo.
- Accettare le otto configurazioni valide di durata, capienza ed estensione. Rifiutare le quattro incompatibili.
- Verificare l’ultimo posto con due richieste concorrenti, la disponibilità dopo la disdetta, la conservazione del prezzo e l’assenza di prenotazioni parziali.
