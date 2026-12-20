# Mostre, turni e variazioni amministrative

La fase 9.2 espone API JSON. Il prefisso è `/api/`. Per le operazioni di scrittura usare la sessione e il [token CSRF](accounts.md). La lingua del catalogo dipende dal cookie IT/EN. Le chiavi delle API sono in inglese.

## Consultazione

| Metodo e percorso | Risultato |
|---|---|
| GET `exhibitions/` | Mostre programmate e in corso. L’annullamento rimane visibile fino alla data finale prevista. |
| GET `exhibitions/?archive=1` | Mostre terminate negli ultimi due anni, in ordine di conclusione decrescente. |
| GET `exhibitions/7/?group_size=3&date=2027-01-15` | Scheda, fotografie, tariffe, orari e suggerimenti per un gruppo da tre persone. Il valore predefinito è 1, il massimo 5. Senza data il confronto copre tutta la mostra. |
| GET `exhibitions/7/images/0/` | Copertina JPEG. Le posizioni da 1 a 5 identificano le fotografie aggiuntive. |
| GET `staff/exhibitions/` | Elenco completo, comprese bozze e storico amministrativo. |
| GET `staff/exhibitions/7/` | Dati in entrambe le lingue, eccezioni al calendario e numero di revisione. |

Gli identificativi sono di esempio. La disponibilità conta i nuovi ingressi. Il campo `potential_visitors` somma le persone prenotate al turno e le persone autorizzate a rimanere dal turno precedente. Il suggerimento `suggested` seleziona tutte le fasce ancora prenotabili online con il minimo valore tra quelle con abbastanza posti. Gli addetti verificano le uscite effettive.

## Preparare la mostra

Un Admin o un Head Admin invia POST a `staff/exhibitions/`. Un oggetto vuoto crea una bozza. Una bozza completa può avere questo contenuto.

```json
{
  "artists": ["Rosa Gialli", "Gino Verdi"],
  "categories": ["painting", "sculpture"],
  "artwork_count": 24,
  "translations": {
    "it": {"title": "Il mare", "theme": "Napoli", "description": "Mostra collettiva sul Golfo"},
    "en": {"title": "The sea", "theme": "Naples", "description": "A group exhibition about the Gulf"}
  },
  "start_date": "2027-01-15",
  "end_date": "2027-01-17",
  "first_opening": "16:00",
  "last_closing": "14:00",
  "excluded_dates": [],
  "disabled_slots": ["2027-01-16T12:00"],
  "slot_minutes": 120,
  "slot_capacity": 30,
  "allow_extension": true,
  "price_cents": 1500,
  "reduced_price_cents": 800
}
```

Per ripetere l’esempio scegliere date future. Sono disponibili le categorie `painting`, `sculpture`, `photography`, `drawing`, `ceramics`, `installation`, `digital_art`, `art_objects` e `other`.

1. Leggere il campo `id` della risposta 201 e usarlo al posto di 7 nei percorsi.
2. Inviare POST a `exhibitions/7/images/0/` con `multipart/form-data`, file `image` e testi `alt_it` e `alt_en`. Sono accettati JPEG, PNG e WebP entro 8 MiB e 20 milioni di pixel. Il server ricodifica in JPEG con lato massimo di 2.400 pixel. Ripetere per le eventuali posizioni da 1 a 5. Una nuova foto sostituisce la precedente nella stessa posizione. DELETE rimuove la foto salvo la copertina pubblicata.
3. Inviare POST a `staff/exhibitions/7/` con `{"action":"publish"}`. Il server verifica i campi obbligatori, le date, la presenza di turni e le sovrapposizioni con le altre mostre pubblicate. Le date iniziale e finale sono incluse. Ogni giorno è riservato a una sola mostra.
4. Consultare la scheda pubblica. Lo stato passa da `scheduled` a `ongoing` e infine a `finished` in base agli estremi dei turni. Soltanto una bozza può essere rimossa con DELETE a `staff/exhibitions/7/`.

## Orari e prezzi

- Ora locale di Napoli. Lunedì chiuso. Apertura dalle 10 alle 18, venerdì e sabato fino alle 20. Domeniche ordinarie aperte. Le chiusure comprendono festività nazionali, Pasqua, San Gennaro il 19 settembre e San Francesco il 4 ottobre dal 2026. Il calcolo è locale.
- La prima apertura e l’ultima chiusura devono rispettare l’orario giornaliero e produrre turni interi di 60 o 120 minuti. Un turno disabilitato lascia invariata la codifica dei successivi. La sequenza giornaliera A–J corrisponde a blu, giallo, verde, rosso, viola, arancione, bianco, nero, rosa e azzurro.
- Una singola generazione è limitata a 10.000 turni per contenere l’uso di memoria. Le eccezioni sono date locali o inizi di turno locali senza fuso. L’uscita massima `exit_by` comprende soltanto il turno successivo contiguo della stessa giornata. L’estensione è ammessa solo con 30 ingressi, per un massimo di 60 persone in sala. Con capienza 35 o 40 il server rifiuta l’estensione esplicita e la disattiva se il campo è omesso.
- Intero dai 26 anni, ridotto tra 18 e 25 inclusi, gratuito per minori e persone con disabilità con un accompagnatore. Le agevolazioni hanno precedenza sulla tariffa ordinaria. Il personale verifica i requisiti all’ingresso. La prenotazione conserva le quantità per tariffa e i prezzi in centesimi. Non sono richiesti documenti o motivi sanitari. Ogni partecipante occupa un posto.
- Il servizio `bookings.services.reserve` gestisce le [prenotazioni online e in sede](bookings.md). Il numero di ingressi rimasti è distinto dal campo `online_open`. Un turno con posti disponibili può essere chiuso alle prenotazioni online.

## Anteprima e conferma

Inviare POST a `staff/exhibitions/7/` con i soli campi da modificare all’interno di `changes`.

```json
{
  "action": "edit",
  "changes": {"slot_capacity": 30},
  "reason": "Riduzione della capienza per esigenze di allestimento",
  "preview": true
}
```

L’anteprima non salva modifiche. Per una mostra pubblicata `impact` riporta `cancelled_bookings`, `cancelled_visitors`, `notifications`, `requires_confirmation` e `confirmation`. Il motivo sarà letto dagli interessati. Per confermare inviare lo stesso contenuto senza `preview`, aggiungendo `confirmation` al livello di `action`. Se cambiano le prenotazioni interessate o la revisione, una risposta 409 restituisce il nuovo riepilogo. La motivazione è obbligatoria se ci sono avvisi o se si annulla una mostra.

- I turni rimossi vengono disattivati conservando il collegamento con lo storico. Le prenotazioni future coinvolte vengono annullate. Se cambia soltanto il braccialetto o il limite di uscita l’utente riceve un aggiornamento.
- Per ridurre la capienza il sistema annulla gruppi interi dal più recente, a parità di data partendo dall’identificativo maggiore. Da 32 a massimo 30, se l’ultimo gruppo conta 5 persone restano 27 prenotati e 3 posti disponibili.
- La durata resta bloccata in presenza di prenotazioni future. Le variazioni riguardano turni futuri e rispettano le permanenze già autorizzate. È vietato eliminare tutti i turni futuri tramite una modifica ordinaria.
- Solo un Head Admin può annullare una mostra pubblicata con `{"action":"cancel","reason":"Chiusura imprevista","preview":true}` seguito dalla conferma. La transazione comprende mostra, turni, prenotazioni e notifiche. Un errore ripristina lo stato precedente.

## Avvisi personali

GET `accounts/profile/` restituisce `unread_notifications`. GET `accounts/notifications/` elenca gli avvisi del solo intestatario, con messaggio, motivo, codice prenotazione e dati della visita. POST `accounts/notifications/12/read/` contrassegna come letto il proprio avviso. Non viene inviata posta elettronica.

## Prove riproducibili

Dalla radice della repository, in PowerShell, eseguire `Set-Location gallery` e poi `..\.venv\Scripts\python.exe manage.py test exhibitions`. I [test](../gallery/exhibitions/tests.py) usano un database e una cartella immagini temporanei. Coprono anche il rifiuto di una conferma superata, il ripristino dopo un errore nella creazione degli avvisi e i limiti dell’archivio pubblico.
