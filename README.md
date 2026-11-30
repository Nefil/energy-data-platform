# Energy Data Platform — polski rynek energii

[Architektura, audyt modeli SQL i dowody działania](docs/architecture.md) · [ERD i ziarno faktów](docs/data_model.md#ziarno-i-relacje) · [Modele SQL](dbt_project/models/marts/) · [Raport HTML](docs/raport-2025-01-15.html)

[Raport Power BI: źródła, odświeżanie i zakres weryfikacji](powerbi/README.md)

[Instrukcja uruchomienia i odbioru](docs/odbior.md) opisuje pobranie danych PSE i Energy-Charts (Fraunhofer ISE), publikację w PostgreSQL, harmonogram Airflow i raport Power BI.

Źródło: [raport PSE kse-load](https://api.raporty.pse.pl/api/kse-load). Odczyt działa bez tokena. Filtrujemy po lokalnej dobie `business_date`; `load_actual` to rzeczywiste zapotrzebowanie (MW), `load_fcst` to prognoza. `dtime_utc` oznacza koniec okresu, nie początek. Dla 2025-01-15 źródło zwróciło 96 kwadransów; nie zakładamy stałej liczby rekordów ani pełnego pokrycia każdego dnia.

## Uruchomienie (PowerShell w katalogu pliku .pyproj)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe .\extract_pse.py 2025-01-15
```

W Visual Studio wybierz interpreter `.venv` i ustaw argument skryptu na `2025-01-15`. Wynik JSON na stdout zawiera źródło, datę, czas zakończenia pobierania w UTC, liczbę rekordów i listę rekordów `value` z polami źródłowymi. Pusta lista oznacza brak pomiarów, a nie zerowy pobór mocy. Błąd daje kod zakończenia różny od zera i komunikat na stderr, bez wypisywania niepełnego zestawu.

Klient pobiera strony sekwencyjnie (`$first=50`, następnie `nextLink`). Liczbowego limitu zapytań nie potwierdzono. Dla 429 oraz przejściowych błędów serwera klient ponawia żądanie do trzech razy, uwzględniając `Retry-After`. Nie ponawia 401.

## Zapis w PostgreSQL (PowerShell)

W katalogu projektu zainstaluj zależności jak wyżej. Przy pierwszym uruchomieniu ustaw własne hasło, a przy kolejnych użyj tego samego. Nie zapisuj hasła w repozytorium.

```powershell
$env:POSTGRES_PASSWORD = (Get-Credential -UserName energy -Message 'Hasło lokalnej bazy').GetNetworkCredential().Password
docker compose up -d --wait
.\.venv\Scripts\python.exe -m src.pipeline.load_raw 2025-01-15
docker compose exec postgres psql -U energy -d energy -c "SELECT external_id, payload, fetched_at FROM raw.energy_observations WHERE business_date = '2025-01-15' ORDER BY external_id, id;"
```

Ostatnie polecenie działa bez dostępu do PSE. Tabela przechowuje wszystkie pola rekordu jako JSONB. Powtórzenie niezmienionego pobrania daje `records_loaded: 0`; korekta dopisuje wersję, nie zastępując poprzedniej. `fetched_at` to czas pierwszego pobrania danej wersji. Jedna transakcja obejmuje całą dobę. `docker compose down` zachowuje wolumen; opcja `-v` usuwa dane.

Zamiast Dockera można użyć istniejącego PostgreSQL: wykonaj kolejno `sql/create_tables.sql` i `sql/analytics.sql` w dedykowanej bazie i ustaw `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER` oraz `POSTGRES_PASSWORD`. Testy integracyjne wymagają osobnej bazy testowej z tym samym schematem; ustaw `TEST_DATABASE_URL` w formacie `postgresql+psycopg://user:password@host:port/test_db`, po czym uruchom pytest. Bez tej zmiennej testy bazy zostaną pominięte.

[Wynik odbioru za 2025-01-15](docs/odbior-2025-01-15.csv): 96 kwadransów PSE i 24 dopasowane godziny rynku. Powtórna publikacja z raw nie zmieniła danych. CSV sprawdza widoki źródłowe, nie renderowanie w Power BI Desktop.
