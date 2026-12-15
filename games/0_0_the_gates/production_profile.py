"""Explicit volume contracts. Never mistake a qualification pilot for production."""
PROFILE_100K = 'user-approved-100k-shared-20261203'
PROFILE_MYSTERY = 'user-approved-100k-mystery-no-bonus-20261214'


def minimum_records(plan):
    if plan.get('buildProfile') in (PROFILE_100K,PROFILE_MYSTERY):
        minimum = 100000
        expected = {'zero':20000,'base':20000,'feature':20000,
                    'normal':100000,'super':100000,'hidden':20000}
        if plan.get('buildProfile')==PROFILE_MYSTERY:expected['mystery_none']=20000
        if plan.get('poolCounts') != expected:
            raise ValueError('Reduced shared-plan profile pool counts differ')
    else:
        minimum = 500000
    if plan.get('minimumBooksPerMode', minimum) != minimum:
        raise ValueError('Volume floor differs from explicit approved profile')
    counts = plan['modeCounts']
    if set(counts) != {'BASE','CHANCE','FEATURE','BONUS','SUPER','MYSTERY','MYSTERY_EXTREME'}:
        raise ValueError('Wrong seven-mode volume contract')
    if min(counts.values()) < minimum:
        raise ValueError('Published support below approved minimum')
    if plan.get('buildProfile') in (PROFILE_100K,PROFILE_MYSTERY):
        expected_counts = {'BASE':260000,'CHANCE':260000,'FEATURE':240000,
                           'BONUS':100000,'SUPER':100000,
                           'MYSTERY':220000,'MYSTERY_EXTREME':220000}
        if plan.get('buildProfile')==PROFILE_MYSTERY:expected_counts['MYSTERY_EXTREME']=140000
        if counts != expected_counts:
            raise ValueError('Shared-plan mode counts differ')
    return minimum
