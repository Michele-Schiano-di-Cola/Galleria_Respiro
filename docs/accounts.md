# Account e permessi

Il prototipo utilizza sessioni Django. La registrazione pubblica crea un visitatore. Per creare il primo Head Admin seguire la [procedura di avvio](../README.md). Il pannello Django mostra gli utenti in sola lettura. Le operazioni di gestione passano per le API.

| Operazione | Visitatore | Admin | Head Admin |
|---|---|---|---|
| Modificare il proprio nome, cognome o password | Sì | Sì | Sì |
| Eliminare il proprio account con la password attuale | Sì | Sì | Sì |
| Consultare l’elenco degli utenti | No | Sì | Sì |
| Creare un Admin | No | Sì | Sì |
| Creare un Head Admin | No | No | Sì |
| Eliminare un altro visitatore | No | Sì | Sì |
| Eliminare un altro Admin | No | No | Sì |
| Eliminare un altro Head Admin | No | No | No |

La pagina `/dashboard/users/` è riservata al personale. Gli Admin possono modificare dati e password dei visitatori. Gli Head Admin possono farlo anche per gli Admin. Per il proprio account si usano le operazioni personali, con verifica della password attuale per il cambio password e la cancellazione.

Nessun utente può cambiare la propria email. Se l’ultimo Head Admin si elimina, il comando `createsuperuser` torna disponibile. La proprietà `can_book` vale solo per i visitatori attivi. Il servizio di prenotazione verifica la condizione lato server. Il personale può registrare per conto di terzi una [prenotazione in sede](bookings.md). La cancellazione dell’account annulla le prenotazioni future e rimuove le notifiche personali. I movimenti rimangono disponibili senza il collegamento all’utente, così una cancellazione durante la visita non altera il conteggio delle persone presenti.

## API

Tutti i percorsi della tabella hanno il prefisso `/api/accounts/`. Inviare i corpi POST e PATCH come oggetti JSON con valori stringa. Per le richieste che modificano dati occorre includere il cookie di sessione quando presente e l’intestazione `X-CSRFToken` con il valore corrente del cookie `csrftoken`. La prima richiesta GET a `session/` imposta questo cookie. Django lo rinnova al login.

| Metodo e percorso | Campi | Risultato |
|---|---|---|
| GET `session/` | — | Utente corrente o `null` |
| POST `register/` | `email`, `first_name`, `last_name`, `password1`, `password2` | 201, visitatore creato. Accesso separato |
| POST `login/` | `email`, `password` | Utente e cookie di sessione |
| POST `logout/` | `{}` | Sessione chiusa |
| GET `profile/` | — | Proprio profilo e conteggio `unread_notifications`. Vedi [avvisi di modifica](exhibitions.md). |
| PATCH `profile/` | `first_name` e/o `last_name` | Profilo aggiornato |
| POST `password/change/` | `old_password`, `new_password1`, `new_password2` | Password modificata, sessione corrente mantenuta |
| POST `password/reset/` | `email` | Risposta identica per indirizzi validi presenti e assenti |
| POST `delete/` | `password` | Proprio account eliminato e sessione chiusa |
| GET `staff/users/` | — | Elenco utenti per il personale |
| POST `staff/users/` | Campi della registrazione e `role` tra `admin` e `head_admin` | 201, account del personale creato |
| PATCH `staff/users/<id>/` | `first_name` e `last_name` oppure `new_password1` e `new_password2` | Modifica di un account gestibile, senza cambio di ruolo o email |
| DELETE `staff/users/<id>/` | — | Account altrui eliminato se il ruolo lo consente |

Le richieste valide restituiscono 200 salvo le creazioni. Gli errori di validazione restituiscono 400, le credenziali assenti o errate 401, le operazioni vietate 403, un utente inesistente in fase di eliminazione 404 e un tipo di contenuto non supportato 415. Un conflitto di registrazione può restituire 409. Le risposte includono un codice in `error` oppure errori per campo in `errors`. Django può rifiutare una richiesta priva di token CSRF prima che raggiunga la vista JSON.

## Prova locale del recupero

1. Avviare il server e registrare un visitatore di prova. La registrazione non richiede la verifica dell’indirizzo.
2. Inviare una richiesta a `password/reset/` con l’email del visitatore.
3. Aprire nel browser il collegamento stampato nel terminale del server. Il backend console di Django simula l’invio senza usare un servizio esterno.
4. Scegliere una nuova password. Verificare che il login funzioni con la nuova password e che il collegamento già usato sia rifiutato. Il link scade comunque dopo un’ora.

Il terminale consente di leggere i link di recupero di tutti i ruoli. Questa configurazione è destinata alle prove locali con dati fittizi. Evitare di includere link e credenziali negli screenshot.

## Collaudo automatico

Dalla radice della repository in PowerShell eseguire `Set-Location gallery` e poi `..\.venv\Scripts\python.exe manage.py test accounts`. I [test degli account](../gallery/accounts/tests/test_accounts.py) creano un database temporaneo e controllano le risposte HTTP, le sessioni e i dati salvati.
