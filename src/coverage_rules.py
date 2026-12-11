def coverage(sources):
    states = {item['status'] for item in sources.values()}
    if not states or states == {'error'}:
        return 'failed'
    if states & {'error', 'stale'}:
        return 'partial'
    return 'ok'
