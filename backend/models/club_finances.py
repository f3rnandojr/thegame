from pydantic import BaseModel


class ClubFinances(BaseModel):
    balance:          int = 0
    wage_budget:      int = 0
    transfer_budget:  int = 0
    monthly_income:   int = 0
    monthly_expenses: int = 0
    monthly_balance:  int = 0
    sponsorship_ids:  list[str] = []
    sales_since_window_reset: int = 0  # acumulado p/ recalculo do transfer_budget europeu na proxima janela
