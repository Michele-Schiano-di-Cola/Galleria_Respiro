# Galleria Respiro

*Spazio alle opere. Tempo allo sguardo.*

Prototipo locale di una galleria d’arte simulata a Napoli. Le [API degli account](docs/accounts.md) gestiscono registrazione, accesso, profilo, recupero password e ruoli. La pagina iniziale permette di verificare la lingua IT/EN e l’accesso all’amministrazione di Django. Le [API delle mostre](docs/exhibitions.md) gestiscono calendario, immagini, tariffe, turni e avvisi. La [gestione delle prenotazioni](docs/bookings.md) offre riepilogo, PDF, QR, accessi e avvisi. La pagina operativa usa l’identità grafica provvisoria.

## Avvio su Windows

Se la cartella `.venv` è già configurata, aggiorna le dipendenze dopo aver scaricato una nuova versione. Dalla radice del progetto apri PowerShell ed esegui

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\gallery\requirements.txt
.\.venv\Scripts\python.exe .\gallery\manage.py migrate
.\.venv\Scripts\python.exe .\gallery\manage.py runserver 127.0.0.1:8000
```

Apri [Galleria Respiro](http://127.0.0.1:8000/) e usa il selettore IT/EN. Per arrestare il server premi Ctrl+C nel terminale. Se la porta 8000 è già occupata, puoi usare 8001 sia nel comando sia nel browser.

## Dati dimostrativi

Dopo le migrazioni, su un database locale vuoto e con debug attivo, esegui una sola volta

```powershell
.\.venv\Scripts\python.exe .\gallery\manage.py seed_demo
```

Per usare le otto fotografie del briefing al posto delle copertine testuali, aggiungi `--images "C:\percorso\Briefing95"` alla prima esecuzione. Le foto restano fuori da Git. I nomi dei file, i crediti e i riferimenti storici sono in [exhibitions.json](gallery/bookings/demo/exhibitions.json). Le date a Napoli, le tariffe e le visite sono simulate. La modalità senza foto funziona offline.

Il comando mostra una sola volta la password casuale condivisa dai sei accessi dimostrativi. Conservala in locale e usa questi account esclusivamente per la demo su 127.0.0.1. In caso di smarrimento usa `python gallery/manage.py changepassword head@example.test` con l’ambiente virtuale attivo. Un secondo avvio della demo lascia invariati i dati e le password. Un database già popolato con dati propri viene preservato.

| Accesso | Prova |
|---|---|
| head@example.test | Dashboard e analisi economica |
| admin1@example.test, admin2@example.test, admin3@example.test | Accoglienza e statistiche operative |
| visitor_001@example.test | Prenotazioni già effettuate |
| visitor_200@example.test | Nuova prenotazione per le mostre del 2027 |

La simulazione ha come riferimento il 20 dicembre 2026. Il calendario segue l’orologio del computer e le date restano fisse. Tra una mostra e l’altra il monitoraggio in tempo reale è vuoto. Seleziona tutto il periodo nelle statistiche per consultare lo storico.

- **Un sole in sala**, 1–13 dicembre 2026. Su 1.693 persone prenotate si registrano 1.635 ingressi e 58 assenze. L’incasso è di 15.083 €.
- **A passo d’acqua**, 20–28 febbraio 2027. Il 20 alle 10 il turno è completo. Alle 12 resta un posto.
- **Di fronte a Vincent**, 6–21 marzo 2027. Il 6 alle 12 si prevedono fino a 27 presenze considerando la possibile permanenza dal turno precedente. Alle 14 la stima scende a 10.

Le [prenotazioni simulate](gallery/bookings/demo/bookings.csv) usano identificativi fittizi. Il comando genera i turni con il calendario della galleria. I test confrontano i valori ottenuti con i [risultati attesi per turno](gallery/bookings/demo/slots.csv).

## Dashboard del personale

Dopo l’accesso da [Visite e prenotazioni](http://127.0.0.1:8000/visits/) con un account del personale si apre la [dashboard](http://127.0.0.1:8000/dashboard/). Il pannello Django contiene anche un collegamento diretto. La [guida della dashboard](docs/dashboard.md) spiega indicatori, confronto, filtri ed esportazioni. L’analisi economica è riservata agli Head Admin. Chart.js è incluso nei file statici e funziona offline.

## Provare le prenotazioni

Apri [Visite e prenotazioni](http://127.0.0.1:8000/visits/). Il visitatore può registrarsi, consultare le disponibilità e confermare la visita. Per provare il percorso completo occorre una [mostra pubblicata](docs/exhibitions.md) con turni futuri. L’installazione iniziale non inserisce visite fittizie.

Dopo l’accesso come Admin o Head Admin, il collegamento **Crea prenotazione visitatore** nel pannello Django apre l’accoglienza. Qui è possibile prenotare per ospiti senza account, cercare un codice, controllare le tariffe e registrare ingressi e uscite.

## Prima configurazione

Usa Python 3.12 con supporto per `venv` e `pip`. Esegui i comandi dalla cartella che contiene questo documento. La prima installazione richiede l’accesso a PyPI.

### Windows con il launcher Python

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\gallery\requirements.txt
.\.venv\Scripts\python.exe .\gallery\manage.py migrate
.\.venv\Scripts\python.exe .\gallery\manage.py check
.\.venv\Scripts\python.exe .\gallery\manage.py runserver 127.0.0.1:8000
```

Se usi direttamente un interprete Python 3.12, sostituisci `py -3.12` con `python` o con il percorso dell’interprete. La cartella virtuale è locale e va ricreata se cambia il percorso dell’interprete di origine.

### macOS e Linux

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r gallery/requirements.txt
.venv/bin/python gallery/manage.py migrate
.venv/bin/python gallery/manage.py check
.venv/bin/python gallery/manage.py runserver 127.0.0.1:8000
```

## Verifica e amministrazione

I test si lanciano dalla cartella `gallery`. Il seguente esempio usa PowerShell.

```powershell
Set-Location gallery
..\.venv\Scripts\python.exe manage.py test
```

Per creare il primo Head Admin, dalla cartella `gallery` esegui `..\.venv\Scripts\python.exe manage.py createsuperuser`. Inserisci email, nome, cognome e password nel terminale. Il comando è disponibile solo se non esistono Head Admin. Per gli account successivi usa le [API di gestione](docs/accounts.md). L’[area amministrativa](http://127.0.0.1:8000/admin/) consente al personale di consultare gli utenti in sola lettura. Il progetto non contiene credenziali predefinite.

## Configurazione locale

- Django 5.2 usa SQLite nel file `gallery/respiro.sqlite3`. Le migrazioni creano le tabelle degli account, delle mostre, dei turni, delle prenotazioni e degli avvisi. Il file di sviluppo precedente `gallery/db.sqlite3`, se presente, rimane separato. I suoi dati non vengono importati.
- Per il recupero della password il link monouso compare nel terminale del server e scade dopo un’ora. Usa dati fittizi e mantieni riservato il terminale.
- Il fuso orario è `Europe/Rome`. La prima visita usa l’italiano e la scelta esplicita IT/EN viene ricordata nel browser.
- Al primo avvio Django legge `DJANGO_SECRET_KEY` oppure genera una chiave locale in `gallery/.secret_key`. Git ignora questo file, il database, l’ambiente virtuale e i contenuti caricati.
- La configurazione è destinata allo sviluppo locale, con debug attivo e accesso limitato agli indirizzi locali.

Consulta il [modello dei dati](docs/database.md) per le scelte progettuali.
