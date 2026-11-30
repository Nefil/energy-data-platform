# Architektura i przegląd hurtowni PL

```mermaid
flowchart LR
 P[PSE kse-load] --> R[(raw.energy_observations)] --> Q[(analytics.fact_load_quarter)]
 E[Energy-Charts: public_power i price] --> S[(raw.market_snapshots)] --> H[(analytics.pl_market_hour)]
 Q --> ST[dbt staging]
 H --> ST
 S --> IP[dbt int_production]
 ST --> IP
 ST --> F[warehouse: fakty i wymiary]
 IP --> F
 F --> W[report_market_hour] --> BI[Power BI: Rynek PL]
 Q --> A[widoki analytics]
 H --> A
 A --> BI
 A --> C[CSV odbiorowy] --> HTML[Raport offline HTML]
```

[ERD: trzy fakty i trzy współdzielone wymiary](data_model.md#ziarno-i-relacje). [Definicje źródeł i typy PostgreSQL](../sql/analytics.sql). Airflow steruje zadaniami, nie przechowuje pomiarów: `load_raw → publish_and_check → build_warehouse`; niezależne `publish_market` również musi zakończyć się sukcesem przed `build_warehouse`.

## Ślad jednego pomiaru: 15 stycznia 2025, Polska

1. W `kse-load` kwadrans kończący się o **00:15 CET** ma `dtime_utc = 2025-01-14 23:15:00`. Python zachowuje cały rekord w `raw.energy_observations`. Powtórzenie nie tworzy duplikatu; zachowujemy informację, którą wersję ostatnio widziano.
2. Walidator wybiera ostatnią obserwację, sprawdza dobę, siatkę czasu i `load_actual`. Zatwierdzony rekord trafia do `analytics.fact_load_quarter`. [Staging popytu](../dbt_project/models/staging/stg_load.sql) odejmuje 15 minut: `start_utc = 23:00 UTC`, `date_key = 2025-01-15`, `time_key = 0`.
3. [Fakt popytu](../dbt_project/models/marts/fact_energy_load.sql) przelicza średnią moc na energię: `MW × 0,25 h`. Wiersz zasilający wykres nie jest jednym kwadransem: dopiero cztery poprawne kwadranse dają **17 882,6685 MWh** w pierwszej godzinie. Brakujący kwadrans oznacza NULL, nie zero.
4. [Widok raportowy](../dbt_project/models/marts/report_market_hour.sql) łączy tę godzinę po UTC z **20 747,45 MWh** produkcji i ceną **108,49 EUR/MWh**. Te wartości można odnaleźć w [pierwszym wierszu odbiorowego CSV](odbior-2025-01-15.csv). Partycja `Rynek PL` w [modelu Power BI](../powerbi/Energy.SemanticModel/model.bim) importuje wynik. Strony popytu nadal korzystają z widoków `analytics`; [raport HTML](raport-2025-01-15.html) to niezależna migawka z CSV, nie render Power BI.

## Przegląd SQL: gdzie jest ziarno i co chroni klucze

| Fakt | Unikalność w mart | Relacje i ryzyko |
|---|---|---|
| [Popyt](../dbt_project/models/marts/fact_energy_load.sql) | `source, start_utc` | Data i pora **początku** kwadransa; szczyt = MAX(MW), nie suma. |
| [Produkcja](../dbt_project/models/marts/fact_energy_production.sql) | `hour_start_utc, technology` dla PL | FK logiczne do daty, pory i technologii. `snapshot_id` to pochodzenie, nie część klucza. [Rozwinięcie JSON](../dbt_project/models/intermediate/int_production.sql) używa snapshotu przypisanego do opublikowanej godziny. PK `pl_market_hour.hour_start_utc` zapobiega mieszaniu wersji. |
| [Ceny](../dbt_project/models/marts/fact_energy_prices.sql) | `bidding_zone, hour_start_utc` | Datę bierze z publikacji, porę z UTC. Cena może być ujemna i nie jest addytywna. Przy rozszerzeniu na kolejne kraje trzeba zmienić również złączenia widoku godzinowego. |

- Wymiary: [kalendarz](../dbt_project/models/marts/dim_date.sql), [96 pozycji zegara](../dbt_project/models/marts/dim_time.sql), [technologie](../dbt_project/models/marts/dim_energy_source.sql). To **konstelacja trzech faktów**; nie jedna tabela o mieszanym ziarnie. Wymiary używają kluczy naturalnych, bez sztucznych ID. Jesienne dwie godziny 02:00 mają tę samą etykietę zegara, ale inny UTC. Nie łączyć faktów po samej lokalnej dacie i porze.
- Fizyczne PK/FK w `raw` i `analytics` wynikają z DDL. **W martach dbt relacje są sprawdzane testami, nie wymuszane ograniczeniami SQL przy każdym INSERT.** [Grain](../dbt_project/tests/fact_grains.sql) sprawdza duplikaty, [schema.yml](../dbt_project/models/schema.yml) bada klucze wymiarów i osierocone fakty. Sam test grupowania nie dowodzi braku pojedynczego NULL w kluczu.
- [Uzgodnienie](../dbt_project/tests/reconcile_report.sql) porównuje dostępność godzin, popyt, cenę i energię z widokiem referencyjnym. Nie jest niezależnym audytem poprawności API ani testem udziałów za dowolny zakres. Udział OZE licz z sum energii, nie przez średnią procentów. Najpierw agreguj technologie do godziny; bezpośrednie złączenie z kwadransami zwielokrotniłoby popyt.
- Modele są pełną przebudową, nie archiwum wszystkich opublikowanych stanów martu. Historię źródła zachowuje raw. To uzasadniony zakres dla jednego rynku; nie ma tu SCD2 ani kalendarza polskich świąt.

## Dowody działania

[Pełny odbiór po przeniesieniu do korzenia](https://github.com/Nefil/energy-data-platform/actions/runs/46510046120) · [Kolumny i typy z PostgreSQL](evidence/warehouse-columns.csv)

![Graf daily_pse_load wygenerowany z obiektu DAG przez renderer Airflow](evidence/daily_pse_load.svg)

[Zielony pełny odbiór](https://github.com/Nefil/energy-data-platform/actions/runs/46505633723) obejmuje testy PostgreSQL, Windows, kontraktu DAG i dane z rzeczywistych API. [Log zadania live](https://github.com/Nefil/energy-data-platform/actions/runs/46505633723/job/142155372253) zawiera `scheduled__2026-11-29T06:00:00+00:00` ze statusem `success`, a nie tylko ręczny backfill. Runner został następnie usunięty.

W przebiegach `live_acceptance` artefakt `powerbi-acceptance-2025-01-15` oprócz dwóch CSV z danymi i HTML zawiera `daily_pse_load.svg` (graf z renderera Airflow, nie zrzut interfejsu) oraz `warehouse-columns.csv` (kolumny i typy z `information_schema`). Ich kopie powyżej nie wygasają z artefaktem. [Definicja strony rynku Power BI](../powerbi/Energy.Report/definition/pages/Market/) jest wersjonowana; zrzutu z odświeżonego Power BI Desktop nie uzyskano. Do prezentacji bez Desktop pobierz i otwórz plik HTML w przeglądarce.
