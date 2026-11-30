from app import scheduler
from tests.test_workflow import action,state

def test_existing_board(account):
    action(account,"source",{"kind":"greenhouse","board":"duolingo","interval_minutes":60})
    scheduler.preload_boards()
    scheduler.preload_boards()
    rows=state(account)["sources"]
    assert len(rows) == len(scheduler.STARTER_BOARDS) >= 58
    assert {(r['kind'], r['board']) for r in rows} == set(scheduler.STARTER_BOARDS)
    assert next(r for r in rows if r["board"]=="duolingo")["interval_minutes"]==60
