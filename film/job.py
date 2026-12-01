import sys
SHOTS = [('s1', 210), ('s2', 240), ('s3', 240), ('s4', 240), ('s5', 210), ('s6', 150)]
jobs = []
for s, n in SHOTS:
    for a in range(0, n, 30): jobs.append((s, a, min(a + 29, n - 1), n))
if sys.argv[1] == 'count': print(len(jobs))
else:
    s, a, b, n = jobs[int(sys.argv[1])]; print(s, a, b, n)
