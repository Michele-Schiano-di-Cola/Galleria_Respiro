# Galleria Respiro

*Spazio alle opere. Tempo allo sguardo.*

Ambiente di sviluppo per il prototipo di una galleria d’arte simulata a Napoli. La pagina iniziale permette di verificare la lingua IT/EN e l’accesso all’amministrazione di Django. I moduli per mostre e prenotazioni sono predisposti per lo sviluppo successivo.

## Avvio su Windows

Se la cartella `.venv` è già configurata, dalla radice del progetto apri PowerShell ed esegui

```powershell
.\.venv\Scripts\python.exe .\gallery\manage.py runserver 127.0.0.1:8000
```

Apri [Galleria Respiro](http://127.0.0.1:8000/) e usa il selettore IT/EN. Per arrestare il server premi Ctrl+C nel terminale. Se la porta 8000 è già occupata, puoi usare 8001 sia nel comando sia nel browser.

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

Per creare un account amministrativo locale, dalla stessa cartella esegui `..\.venv\Scripts\python.exe manage.py createsuperuser`. Inserisci le credenziali richieste nel terminale. L’[area amministrativa](http://127.0.0.1:8000/admin/) richiede un account abilitato. Il progetto non contiene credenziali predefinite.

## Configurazione locale

- Django 5.2 usa SQLite nel file `gallery/db.sqlite3`. Le migrazioni iniziali creano le tabelle di sistema.
- Il fuso orario è `Europe/Rome`. La prima visita usa l’italiano e la scelta esplicita IT/EN viene ricordata nel browser.
- Al primo avvio Django legge `DJANGO_SECRET_KEY` oppure genera una chiave locale in `gallery/.secret_key`. Git ignora questo file, il database, l’ambiente virtuale e i contenuti caricati.
- La configurazione è destinata allo sviluppo locale, con debug attivo e accesso limitato agli indirizzi locali.

Consulta il [modello dei dati](docs/database.md) per le scelte progettuali.
