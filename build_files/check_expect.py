"""What a build check found wrong: expect() adds to problems when its condition is false."""

problems = []


def expect(ok, problem):
    if not ok:
        problems.append(problem)
