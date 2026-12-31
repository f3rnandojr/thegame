"""Central rules for coach movement, reputation, and season decisions.

Team prestige and coach reputation both use a 0–100 scale.
"""

FAN_DISMISSAL_THRESHOLD = 40
FAN_DISMISSAL_CHANCE = 0.70
RELEGATION_DISMISSAL_BONUS = 0.20

TITLE_REPUTATION_BONUS = 15
PROMOTION_REPUTATION_BONUS = 10
RELEGATION_REPUTATION_PENALTY = -10

MIN_REPUTATION_MARGIN = 10
SERIE_B_ATTRACTIVENESS_PENALTY = 10
MAX_COACH_MOVES_PER_SEASON = 3

# Aceitação de proposta: treinador só aceita se prestige_clube >= reputacao - margem.
COACH_ACCEPTANCE_MARGIN = 25
COACH_ACCEPTANCE_MARGIN_UNEMPLOYED = 35
UNEMPLOYED_SEASONS_THRESHOLD = 1

GOAL_EXCEEDED_REPUTATION_BONUS = 5
GOAL_MISSED_REPUTATION_PENALTY = -5


def coach_accepts_offer(team_prestige: int, coach_reputation: int, unemployed_seasons: int = 0) -> bool:
    margin = (
        COACH_ACCEPTANCE_MARGIN_UNEMPLOYED
        if int(unemployed_seasons or 0) >= UNEMPLOYED_SEASONS_THRESHOLD
        else COACH_ACCEPTANCE_MARGIN
    )
    return max(0, min(100, int(team_prestige or 0))) >= max(0, min(100, int(coach_reputation or 0))) - margin
LOSS_STREAK_ALERT_THRESHOLD = 4

