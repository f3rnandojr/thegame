// Cadencia de pagamento de salario por pais do clube (espelha
// backend/services/wage_service.py e services/europe_lab_service.py):
// clubes europeus pagam por semana, os demais por mes. Player.salary e
// sempre gravado como mensal em euro no banco -- so a exibicao/entrada muda.
export const EUROPE_COUNTRIES = ['Inglaterra', 'Alemanha', 'Itália', 'Espanha', 'França']

export const WEEKLY_WAGE_FACTOR = 12 / 52 // mensal -> semanal

export function isWeeklyWageCountry(country) {
  return EUROPE_COUNTRIES.includes(country)
}

export function wageLabel(country) {
  return isWeeklyWageCountry(country) ? '/semana' : '/mês'
}

// Valor gravado (mensal) -> valor exibido (semanal na Europa, mensal no resto).
export function displayWage(monthlyValue, country) {
  const value = Number(monthlyValue || 0)
  return isWeeklyWageCountry(country) ? Math.round(value * WEEKLY_WAGE_FACTOR) : value
}

// Valor digitado pelo usuario (na unidade exibida) -> mensal, para gravar.
export function wageToMonthly(enteredValue, country) {
  const value = Number(enteredValue || 0)
  return isWeeklyWageCountry(country) ? Math.round(value / WEEKLY_WAGE_FACTOR) : value
}
