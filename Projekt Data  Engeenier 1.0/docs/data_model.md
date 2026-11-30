# Hurtownia energii PL: audyt i projekt modelu

Modele w `dbt_project/` budują schemat `warehouse` bez zastępowania tabel `raw` i `analytics`. Lokalnie, w osobnym środowisku Python 3.12: w katalogu `dbt_project` wykonaj `python -m pip install -r requirements.txt`, ustaw `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER` i `POSTGRES_PASSWORD`, następnie uruchom `dbt build --profiles-dir .`. Użytkownik bazy musi móc czytać źródła i tworzyć obiekty w schemacie docelowym. `dbt docs generate --profiles-dir .` generuje katalog i graf zależności.

DAG `daily_pse_load` uruchamia zadanie `build_warehouse` po obu udanych publikacjach. `warehouse.report_market_hour` służy do analiz godzinowych popytu, produkcji i cen w UTC; podczas odbioru `live` jego eksport `warehouse-report.csv` trafia do artefaktu obok dotychczasowego raportu HTML. `dim_date.is_weekend` nie uwzględnia świąt. Nie wprowadzamy SCD2 bez źródła biznesowej historii.

## Audyt schematu

| Obiekt | Co oznacza wiersz | Konsekwencja dla dbt |
|---|---|---|
| `raw.energy_observations` | Unikalny dokument JSONB w obrębie `(source, business_date)`; `id` identyfikuje wersję, nie kwadrans. | `external_id` nie jest kluczem unikalnym. Zachować regułę ostatniej obserwacji (`last_seen_at`, `last_position`, `id`, z fallbackiem do `fetched_at`). Nie przywracać starej wartości po odrzuceniu nowszej korekty. |
| `analytics.fact_load_quarter` | Zweryfikowany kwadrans: `(source, end_utc)`, moc średnia w MW. | Pierwsze źródło dbt dla popytu; nie powielać walidacji Pythona w SQL. |
| `raw.market_snapshots` | Para dokumentów `power` i `price` dla doby; unikalne `(business_date, fingerprint)`. | Snapshot zapisuje się przed walidacją. Wybierać `snapshot_id` z udanej publikacji, nie `max(id)` z raw. |
| `analytics.pl_market_hour` | Jedna godzina UTC, produkcja ogółem, OZE, cena oraz FK do snapshotu. | Wystarcza dla cen, ale nie dla produkcji według technologii. |
| `etl.pipeline_runs` | Jedna próba wykonania, UUID. | Źródło monitoringu, nie wymiar czasu ani tabela zużycia. |

## Ziarno i relacje

| Fakt | Klucz biznesowy (unikalny) | Miary i zasady |
|---|---|---|
| `fact_energy_load` | dostawca danych + początek kwadransa UTC | `load_mw`; `consumption_mwh = load_mw × 0,25`. Sumować energię, nie moc. Początek = `end_utc − 15 min`. |
| `fact_energy_production` | początek godziny UTC + technologia wytwarzania (obszar PL) | `generation_mwh`: suma mocy próbek × długość interwału w godzinach. Rozwinąć `power.production_types` wyłącznie z opublikowanego snapshotu; wykluczyć szeregi pomocnicze. Zachować `snapshot_id`. |
| `fact_energy_prices` | strefa cenowa PL + początek godziny UTC | Godzinowa cena day-ahead w EUR/MWh; może być ujemna. Nie sumować; średnia po czasie to nie cena ważona wolumenem. |

```mermaid
erDiagram
	dim_date ||--o{ fact_energy_load : data
	dim_date ||--o{ fact_energy_production : data
	dim_date ||--o{ fact_energy_prices : data
	dim_time ||--o{ fact_energy_load : pora
	dim_time ||--o{ fact_energy_production : pora
	dim_time ||--o{ fact_energy_prices : pora
	dim_energy_source ||--o{ fact_energy_production : technologia
```

`dim_date`: jeden wiersz na datę w Polsce; ciągły kalendarz, rok, miesiąc, dzień tygodnia i `is_weekend`. Dzień pon.–pt. nie zawsze jest dniem roboczym: do takiej analizy potrzebny jest jeszcze kalendarz świąt. `dim_time`: 96 pozycji lokalnego zegara (0–95); w faktach godzinowych używamy minut 00. Obie FK wyliczać z początku przedziału w `Europe/Warsaw`. Jesienią dwie godziny 02:00 wskazują tę samą porę dnia, lecz pozostają różnymi faktami dzięki UTC. `dim_energy_source`: jeden stabilny kod na technologię i flaga OZE; PSE i Energy-Charts to dostawcy danych, nie technologie.

## Pierwszy przyrost i kryteria odbioru

1. W osobnym schemacie zbudować przez `dbt build` staging publikowanych kwadransów i cen, pośrednią agregację popytu do godziny oraz wymiary czasu i dwa odpowiadające im fakty. Na początku przebudowa pełna; przy przejściu na incremental synchronizować całe zmienione doby, włącznie z usuwaniem unieważnionych faktów.
2. Sprawdzić `not_null`, unikalność złożonych kluczy, relacje do wymiarów i kompletność 92/96/100 kwadransów. Brak danych nie jest zerem. Porównać wyniki z `analytics.fact_energy_daily` i `analytics.pl_market_hour`; dla utrwalonej wersji danych z 2025-01-15 oczekujemy 524210,53275 MWh i 24803,262 MW szczytu.
3. W kolejnym przyroście rozwinąć produkcję według technologii. Użyć tych samych mapowań nazw co adapter rynku. Dla każdej godziny suma wszystkich technologii i suma OZE muszą odtworzyć odpowiednio `generation_mwh` i `renewable_mwh` z publikacji. Nieznana technologia lub brak pomiaru mają zatrzymać publikację, nie tworzyć zera.
4. Do analizy ceny względem popytu najpierw zgrupować cztery kwadranse w pełną godzinę, następnie łączyć 1:1 po UTC ze strefą PL. Nie łączyć wielu technologii wprost z kwadransami — mnożyłoby to energię. Udział OZE za okres = suma energii OZE / suma produkcji, nie średnia procentów godzinowych.
5. Dopiero po uzgodnieniu wyników uruchamiać dbt w Airflow po sukcesie obu gałęzi publikacji. HTML pozostaje dostępnym raportem; Power BI jest opcjonalny. SCD typu 2 odłożyć do momentu, gdy pojawi się rzeczywiście zmienny atrybut i źródło historii jego obowiązywania.
