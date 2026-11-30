import os

from sqlalchemy import URL


def postgres_url():
    return URL.create('postgresql+psycopg', username=os.getenv('PGUSER', 'energy'),
                      password=os.getenv('POSTGRES_PASSWORD'), host=os.getenv('PGHOST', '127.0.0.1'),
                      port=os.getenv('PGPORT', '55432'), database=os.getenv('PGDATABASE', 'energy'))
