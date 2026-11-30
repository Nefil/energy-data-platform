# Raport Energy: użycie i odbiór

**Bez Desktop:** pobierz [migawkę HTML](../docs/raport-2025-01-15.html) i otwórz plik w przeglądarce. To prezentacja doby 2025-01-15, nie odświeżany raport PBIP. [Graf Airflow i schemat bazy](../docs/architecture.md#dowody-działania) powstały w środowisku testowym.

## Co pokazują strony

| Strona | Dane importowane do modelu | Interpretacja |
|---|---|---|
| `PseLoad` | `Godziny` i `Doby` z `analytics.fact_energy_hourly` i `analytics.fact_energy_daily` | Szczyt to maksimum mocy w MW. Energię w MWh pokazujemy tylko dla pełnego okresu. Pokrycie = liczba poprawnych kwadransów / liczba oczekiwana dla polskiej doby. |
| `Market` | `Rynek PL` z `warehouse.report_market_hour`, flaga zmiany z `analytics.pl_market_report` | Godzina UTC, publiczna produkcja i popyt w MWh, udział OZE w produkcji, cena w EUR/MWh. Różnica produkcji i popytu nie jest bilansem handlu. Flaga oznacza zmianę popytu o co najmniej 20% względem poprzedniej pełnej godziny; brak porównania to NULL. |

## Odświeżenie PBIP (opcjonalne)

1. Przygotuj dane i wykonaj `dbt build` według [instrukcji modelu](../docs/data_model.md). Samo utworzenie tabel `analytics` nie wystarcza do odświeżenia strony rynku. Konto do raportu potrzebuje `CONNECT` do bazy, `USAGE` w schematach `analytics` i `warehouse` oraz `SELECT` na czterech widokach wymienionych powyżej, nie uprawnień zapisu.
2. W Power BI Desktop obsługującym PBIP/PBIR otwórz `Energy.pbip`; ustaw parametry `Serwer` i `Baza` (domyślnie `127.0.0.1:55432` i `energy`). Wprowadź dane logowania **w Desktop**, zaakceptuj sprawdzone zapytania natywne i wybierz **Odśwież**. Model pracuje w trybie Import, nie DirectQuery.
3. Porównaj dzień i zakres godzin z CSV z **tego samego pobrania**. W zapisanej próbce doba PL 2025-01-15 ma 96/96 kwadransów, 524 210,53275 MWh i szczyt 24 803,262 MW. Jej pierwsza godzina to 2025-01-14 23:00 UTC. Korekta źródła może zmienić późniejsze odczyty.

## Co sprawdzamy automatycznie

- `python -m pytest -q tests/test_powerbi_project.py`: składnia JSON projektu, powiązanie raportu z modelem i odwołania wizualizacji do kolumn oraz miar.
- Przebieg `live_acceptance`, krok **Verify native Power BI import queries against the acceptance day**: po backfillu i `dbt build` wykonuje [SQL z trzech partycji](Energy.SemanticModel/model.bim) na PostgreSQL i sprawdza nazwy kolumn, 24 znaczniki UTC, wartości godzinowe, 96 kwadransów i energię dobową. [Skrypt weryfikacji](../tests/verify_bi_imports.py) działa w jednorazowym stosie Compose z jedną opublikowaną dobą i `acceptance-report.csv` w korzeniu repozytorium.
- Te kontrole **nie uruchamiają** silnika DAX, Power Query ani interfejsu Desktop. Nie stanowią dowodu renderowania, poprawnego logowania konektora ani publikacji w Power BI Service. Zrzut z Desktop można dołączyć dopiero po ręcznym odświeżeniu; nie jest wymagany do użycia wersji HTML.
