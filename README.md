# Galleria Respiro

*Spazio alle opere. Tempo allo sguardo.*

Prototipo web bilingue di una galleria d’arte simulata a Napoli. I visitatori consultano le mostre e prenotano una fascia oraria. Il personale gestisce mostre, prenotazioni e accessi dalla dashboard. Il progetto usa Python, Django, SQLite, HTML, CSS e JavaScript.

## Installazione e avvio

Usa Python 3.12 con `venv` e `pip`. Apri il terminale nella cartella che contiene questo README. La prima installazione delle dipendenze richiede l’accesso a PyPI. Per partire con un database vuoto salta il comando `seed_demo`.

### Windows con il launcher Python

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\gallery\requirements.txt
.\.venv\Scripts\python.exe .\gallery\manage.py migrate
.\.venv\Scripts\python.exe .\gallery\manage.py check
.\.venv\Scripts\python.exe .\gallery\manage.py seed_demo
.\.venv\Scripts\python.exe .\gallery\manage.py runserver 127.0.0.1:8000
```

Se usi direttamente un interprete Python 3.12, sostituisci `py -3.12` con `python` o con il percorso dell’interprete. La cartella virtuale è locale e va ricreata se cambia il percorso dell’interprete di origine.

### macOS e Linux

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r gallery/requirements.txt
.venv/bin/python gallery/manage.py migrate
.venv/bin/python gallery/manage.py check
.venv/bin/python gallery/manage.py seed_demo
.venv/bin/python gallery/manage.py runserver 127.0.0.1:8000
```

Apri [Galleria Respiro](http://127.0.0.1:8000/) e usa il selettore IT/EN. Per arrestare il server premi Ctrl+C nel terminale. Se la porta 8000 è già occupata, puoi usare 8001 sia nel comando sia nel browser.

## Dati dimostrativi

Al primo avvio su un database vuoto con debug attivo, `seed_demo` crea 204 account, 3 mostre, 192 turni e 1.082 prenotazioni. Le date a Napoli, le tariffe e le visite sono simulate.

Le [otto immagini](gallery/bookings/demo/images) sono incluse nel progetto. Il comando le importa offline in `gallery/media/`. Consulta i [crediti e le licenze](docs/image-credits.md) e i [riferimenti storici](gallery/bookings/demo/exhibitions.json). L’opzione facoltativa `--images` permette di indicare una cartella alternativa con gli stessi otto nomi di file.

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

Accedi dalla [pagina di accesso](http://127.0.0.1:8000/accounts/login/) con un account del personale e apri la [dashboard](http://127.0.0.1:8000/dashboard/). La [guida della dashboard](docs/dashboard.md) spiega indicatori, confronto, filtri ed esportazioni. L’analisi economica è riservata agli Head Admin. Chart.js è incluso nei file statici e funziona offline.

## Provare le prenotazioni

Apri [Prenota](http://127.0.0.1:8000/book/) e scegli una mostra con turni futuri. Per confermare puoi registrarti oppure usare un account visitatore della demo. Nell’[area personale](http://127.0.0.1:8000/visits/) puoi consultare le prenotazioni e scaricare il PDF con il codice QR.

Dalla dashboard il personale può creare una prenotazione per un ospite senza account. In accoglienza può cercare il codice, controllare le tariffe e registrare ingressi e uscite.

## Verifica e amministrazione

I test si lanciano dalla cartella `gallery`. Il seguente esempio usa PowerShell.

```powershell
Set-Location gallery
..\.venv\Scripts\python.exe manage.py test
```

Se hai saltato la demo, per creare il primo Head Admin, dalla cartella `gallery` esegui `..\.venv\Scripts\python.exe manage.py createsuperuser`. Inserisci email, nome, cognome e password nel terminale. Il comando è disponibile solo se non esistono Head Admin. Per gli account successivi usa le [API di gestione](docs/accounts.md). L’[area amministrativa](http://127.0.0.1:8000/admin/) consente al personale di consultare gli utenti in sola lettura. Il progetto non contiene credenziali predefinite.

## Configurazione locale

- Django 5.2 usa SQLite nel file `gallery/respiro.sqlite3`. Le migrazioni creano le tabelle degli account, delle mostre, dei turni, delle prenotazioni e degli avvisi. Il file di sviluppo precedente `gallery/db.sqlite3`, se presente, rimane separato. I suoi dati non vengono importati.
- Per il recupero della password il link monouso compare nel terminale del server e scade dopo un’ora. Usa dati fittizi e mantieni riservato il terminale.
- Il fuso orario è `Europe/Rome`. La prima visita usa l’italiano e la scelta esplicita IT/EN viene ricordata nel browser.
- Al primo avvio Django legge `DJANGO_SECRET_KEY` oppure genera una chiave locale in `gallery/.secret_key`. Git ignora questo file, il database, l’ambiente virtuale e i contenuti caricati.
- La configurazione è destinata allo sviluppo locale, con debug attivo e accesso limitato agli indirizzi locali.

Consulta il [modello dei dati](docs/database.md) e le API di [account](docs/accounts.md), [mostre](docs/exhibitions.md) e [prenotazioni](docs/bookings.md).
