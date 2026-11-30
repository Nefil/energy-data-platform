# Odbiór Energy Data Platform

## Co mierzymy

- **PSE, kse-load**: rzeczywiste zapotrzebowanie krajowe, nie prognozę. Oś UTC w PSE oznacza koniec kwadransa. Energia godzinowa = suma czterech średnich mocy × 0,25 h.
- **Źródło: Energy-Charts – Fraunhofer ISE**, [dokumentacja API i informacje o źródłach danych](https://api.energy-charts.info/). Adapter `public_power` (`country=pl`) oczekuje średnich mocy netto produkcji publicznej w MW; `price` (`bzn=PL`) cen day-ahead w EUR/MWh. Czasy Unix oznaczają początki interwałów. Integracja wymaga potwierdzenia aktualnej dostępności obu raportów dla wybranej historycznej doby. Przed publiczną dystrybucją sprawdź warunki licencji poszczególnych serii i zachowaj atrybucję w publikacji.
- **Rynek**: moc przeliczamy na energię według rzeczywistej długości interwału. Cena godzinowa to średnia ważona czasem, nie obrotem. Udział OZE ma w mianowniku produkcję publiczną raportowanych technologii, nie zapotrzebowanie. Pompowanie nie jest produkcją, produkcji elektrowni szczytowo-pompowych nie zaliczamy do OZE. Odpadów i źródeł niesklasyfikowanych jako odnawialne nie przypisujemy do OZE. Produkcja publiczna minus krajowy popyt **nie jest** bilansem wymiany transgranicznej.
- **Anomalia**: co najmniej 20% bezwzględnej zmiany energii zapotrzebowania względem poprzedniej pełnej godziny. To reguła do przeglądu, nie dowód błędu. Po luce lub przy zerowym mianowniku wynik jest NULL. Typowa zmiana dobowa może wywołać alarm.
- Każde źródło ma własne znaczniki czasu; porównanie odbywa się w UTC. Doba biznesowa jest polska (23/24/25 godzin). Nie akceptujemy niepełnych siatek rynku, nieznanych technologii ani brakujących wartości jako zera. Jeśli najnowsza odpowiedź jest niepoprawna, pozostaje w raw, a raport zachowuje ostatnią **udaną** publikację. Sprawdź `etl.pipeline_runs` i `snapshot_id`, zanim uznasz dane za aktualne.

## Lokalny przebieg od początku

W PowerShell, w katalogu `.pyproj`, przygotuj `.venv`, zależności i `POSTGRES_PASSWORD` według README. Wykonaj:

```powershell
docker compose up -d --wait postgres
Get-Content -Raw sql/create_tables.sql | docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -1 -U energy -d energy
Get-Content -Raw sql/analytics.sql | docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -1 -U energy -d energy
.\.venv\Scripts\python.exe -m src.pipeline.load_raw 2025-01-15
.\.venv\Scripts\python.exe -m src.pipeline.load_analytics 2025-01-15
.\.venv\Scripts\python.exe -m src.pipeline.market 2025-01-15
.\.venv\Scripts\python.exe -m src.pipeline.market 2025-01-15 --replay
```

Sprawdź kod zakończenia każdego polecenia. Ponowienie rynku z `--replay` przy niezmienionym raw powinno zwrócić `hours_written: 0`. Migracje nie wymagają usuwania wolumenu. Przykładowe zapytania do sprawdzenia wyniku:

```sql
SELECT * FROM analytics.fact_energy_daily WHERE business_date = DATE '2025-01-15';
SELECT * FROM analytics.pl_market_report WHERE (hour_start_utc AT TIME ZONE 'Europe/Warsaw')::date = DATE '2025-01-15' ORDER BY hour_start_utc;
SELECT pipeline_name, business_date, status, records_loaded, error_message FROM etl.pipeline_runs ORDER BY started_at DESC LIMIT 20;
```

## Automatyzacja i raport

Do odbioru bez Power BI otwórz [raport HTML](raport-2025-01-15.html) w przeglądarce. Aby odtworzyć go z CSV, z katalogu projektu wykonaj `.\.venv\Scripts\python.exe docs/raport_html.py docs/odbior-2025-01-15.csv`. HTML jest statyczny; przy zmianie danych wygeneruj go ponownie. Kroki dotyczące Power BI poniżej są opcjonalne.

1. `docker compose --profile airflow up -d --build`. Otwórz `localhost:8080`, zaloguj się danymi z pierwszego startu `standalone`, włącz DAG `daily_pse_load`. Sprawdź w historii **zaplanowane**, nie ręczne wykonanie o 06:00 UTC. Data biznesowa obu gałęzi ma wskazywać poprzednią dobę w Polsce. Nie publikuj logów z hasłami.
2. W Power BI Desktop z obsługą PBIR otwórz `powerbi/Energy.pbip`. Parametry Power Query: serwer `127.0.0.1:55432`, baza `energy`. Podaj poświadczenia użytkownika z prawem odczytu widoków, sprawdź zapytania natywne i wybierz **Odśwież**. Porównaj stronę zapotrzebowania z `fact_energy_daily`, a kilka godzin strony rynku z `pl_market_report`. Na stronie rynku są dane Energy-Charts (Fraunhofer ISE) i PSE; przy publikacji podaj oba źródła. Nie zamieniaj NULL na 0.
3. Publikacja online jest opcjonalna i wymaga wybranego obszaru roboczego Power BI oraz skonfigurowanej bramy dla lokalnego PostgreSQL. Nie umieszczaj poświadczeń, lokalnego cache ani danych logowania w Git.

## Odbiór w GitHub Actions

W standardowym przebiegu sprawdź `test` (pytest z PostgreSQL), `windows-calendar` (kalendarz na Windows) i `dag-contract` (Airflow 2.11). Test kontraktu sprawdza zależności czterech zadań DAG-u i datę biznesową na zmianach czasu oraz na przełomie roku. Nie uruchamia schedulera. Opcjonalny `live` wymaga sukcesu `test` i `dag-contract`: poza backfillem weryfikuje natywne zapytania raportu oraz osobne wykonanie utworzone przez scheduler. [Instrukcja odbioru Power BI](../powerbi/README.md) rozróżnia kontrole bazy, modelu i Desktop.

Po wysłaniu zmian standardowy `Energy Platform CI` testuje kod i schematy na niezależnym PostgreSQL 17 bez publicznego API. Na domyślnej gałęzi: **Actions → Energy Platform CI → Run workflow → live_acceptance** uruchamia również historyczny backfill Airflow, pobranie z rzeczywistych API, kontrolę 96 kwadransów i 24 godzin oraz powtórną publikację z raw. Historyczny backfill sprawdza kod DAG-u, nie dowodzi wykonania przez zegar schedulera. Ten job korzysta z osobnych, jednorazowych wolumenów runnera, nie z lokalnej bazy.

Zachowaj link do zielonego uruchomienia CI, datę i identyfikator zaplanowanego wykonania Airflow oraz artefakt `powerbi-acceptance-2025-01-15`. Mimo historycznej nazwy po udanym odbiorze zawiera on CSV i gotowy raport HTML do otwarcia w przeglądarce. Jeśli walidacja danych się nie powiedzie, CSV służy do diagnozy i raport HTML nie powstaje.

Po powtórnej publikacji job `live` porównuje widoki źródłowe raportu dla każdej oczekiwanej godziny. Artefakt `powerbi-acceptance-2025-01-15` zawiera CSV z godzinami UTC, energią, szczytem, ceną, udziałem OZE i wynikiem `report_ok`. Przy błędzie porównania zachowuje także niezgodne wiersze. W Desktop porównaj te wartości z odświeżonym raportem na tej samej wersji danych; CSV nie potwierdza działania samego Desktop. Zapytanie `sql/acceptance_report.sql` przyjmuje parametr psql `day` i uwzględnia krótszą i dłuższą dobę w Polsce.
