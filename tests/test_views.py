from datetime import datetime, timezone


def ensure(api, lo, hi):
    assert api.call('POST', '/occurrences/ensure', {'from': lo, 'to': hi}).status_code == 200


def test_empty_and_get_read_only(api, app):
    api.create(rule={'kind':'daily','anchor_date':'2026-12-07'})
    from cadence.db import get_db
    with app.app_context():
        before = get_db().total_changes
        assert api.call('GET','/views/today?date=2027-05-01').json['data']['progress']['rate'] is None
        assert get_db().total_changes == before
    assert api.call('GET','/views/month?month=oops').status_code == 400
    assert api.call('GET','/stats?from=2026-12-07&to=2026-12-01').status_code == 400


def test_timeline_ring_and_filters(api):
    api.create(title='Morning', due_time='09:00', priority='high')
    api.create(title='Afternoon', due_time='14:00')
    api.create(title='Evening', due_time='18:00')
    api.create(title='Untimed')
    row = api.rows()[0]
    api.call('PUT','/occurrences/'+row['id']+'/completion',{'base_ver':row['ver']})
    data = api.call('GET','/views/today?date=2026-12-07').json['data']
    assert data['progress']['total'] == 4 and data['progress']['done'] == 1
    assert [r['title'] for r in data['groups']['Morning']] == ['Morning']
    data = api.call('GET','/views/today?date=2026-12-07&priority=high').json['data']
    assert data['progress']['total'] == 1


def test_move_keeps_month_and_stats_obligation(api, app):
    api.create(title='Original obligation', rule={'kind':'none','anchor_date':'2026-12-01'})
    ensure(api,'2026-12-01','2026-12-07')
    row = api.rows('2026-12-01','2026-12-07')[0]
    row = api.call('PUT','/occurrences/'+row['id']+'/schedule',{'base_ver':row['ver'],'plan_date':'2026-12-07'}).json['data']
    api.call('PUT','/occurrences/'+row['id']+'/completion',{'base_ver':row['ver']})
    month = api.call('GET','/views/month?month=2026-12').json['data']
    assert month['cells'][0]['done'] == 1 and month['cells'][6]['total'] == 0
    stats = api.call('GET','/stats?from=2026-12-01&to=2026-12-07').json['data']
    assert stats['summary']['rate'] == 100 and stats['late_completions'] == 1
    assert stats['current_streak'] == 1
    week = api.call('GET','/views/week?start=2026-12-09').json['data']
    assert week['start'] == '2026-12-07' and week['days'][0]['total'] == 1


def test_skips_ties_categories_and_neutral_days(api):
    cat = api.call('POST','/categories',{'name':'Study'}).json['data']
    api.create(cat_id=cat['id'], rule={'kind':'weekdays','anchor_date':'2026-12-01','weekdays':21})
    ensure(api,'2026-12-01','2026-12-07')
    rows = api.rows('2026-12-01','2026-12-07')
    for row in rows[:2]:
        api.call('PUT','/occurrences/'+row['id']+'/completion',{'base_ver':row['ver']})
    row=rows[2]
    api.call('PUT','/occurrences/'+row['id']+'/skip',{'base_ver':row['ver']})
    data=api.call('GET','/stats?from=2026-12-01&to=2026-12-07').json['data']
    assert data['summary']['total']==3 and data['summary']['skipped']==1
    assert data['best_streak']==2 and data['current_streak']==2
    assert len(data['best_days'])==2 and len(data['worst_days'])==1
    assert data['categories'][0]['name']=='Study'
    assert data['categories'][0]['done']==2
    assert data['days'][0]['neutral'] is True
