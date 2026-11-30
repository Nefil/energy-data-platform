from datetime import date
from urllib.parse import urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


ENDPOINT = 'https://api.raporty.pse.pl/api/kse-load'


def open_session():
    retry = Retry(total=3, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods={'GET'}, respect_retry_after_header=True, raise_on_status=False)
    session = requests.Session()
    session.mount('https://', HTTPAdapter(max_retries=retry))
    return session


def fetch_day(session, day: date, page_size=50):
    url = ENDPOINT
    params = {'$filter': f"business_date eq '{day.isoformat()}'", '$first': page_size}
    seen = set()
    records = []
    while True:
        if url in seen:
            raise ValueError('Pętla paginacji PSE.')
        seen.add(url)
        response = session.get(url, params=params, timeout=(5, 30), allow_redirects=False)
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError(f'Nieoczekiwany status PSE: {response.status_code}')
        data = response.json()
        page = data.get('value') if isinstance(data, dict) else None
        if not isinstance(page, list) or not all(isinstance(row, dict) for row in page):
            raise ValueError('Niepoprawna strona PSE: oczekiwano listy rekordów value.')
        records.extend(page)
        link = data.get('nextLink')
        if link is None:
            return records
        if not isinstance(link, str) or not link.strip():
            raise ValueError('Niepoprawny nextLink PSE.')
        url = urljoin(url, link)
        target = urlsplit(url)
        if (target.scheme, target.netloc, target.path) != ('https', 'api.raporty.pse.pl', '/api/kse-load'):
            raise ValueError('Odsyłacz poza raport PSE.')
        params = None
