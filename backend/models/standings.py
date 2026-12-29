from beanie import Document, Indexed


class Standings(Document):
    world_id:       Indexed(str) = "legacy"
    league_id:       str
    season_id:       str
    team_id:         str
    team_name:       str
    played:          int = 0
    won:             int = 0
    drawn:           int = 0
    lost:            int = 0
    goals_for:       int = 0
    goals_against:   int = 0
    goal_difference: int = 0
    points:          int = 0
    position:        int = 0
    form:            list[str] = []  # últimos 5: "W"|"D"|"L"

    class Settings:
        name = "standings"
