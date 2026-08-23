from src import clob_api, gamma_api


class ApiClient:
    def fetch_markets(self, limit: int = 100) -> list:
        return gamma_api.fetch_markets(limit=limit)

    def get_book(self, token_id: str) -> dict:
        return clob_api.get_book(token_id)

    def get_prices_history(self, token_id: str) -> list:
        return clob_api.get_prices_history(token_id)
