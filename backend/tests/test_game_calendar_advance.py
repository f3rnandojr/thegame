from datetime import datetime
from types import SimpleNamespace

from routes.game_route import resolve_next_calendar_date


def test_resolve_next_calendar_date_moves_to_next_schedule():
    state = SimpleNamespace(current_season=2026, current_day=1, preseason_days=10)
    leagues = [
        SimpleNamespace(
            season='2026',
            rounds=[
                SimpleNamespace(
                    matches=[
                        SimpleNamespace(scheduled_date=datetime(2026, 4, 1)),
                        SimpleNamespace(scheduled_date=datetime(2026, 4, 8)),
                    ]
                )
            ],
        )
    ]

    target = resolve_next_calendar_date(state, leagues)

    assert target == datetime(2026, 4, 1)
