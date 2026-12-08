def add(a, b):
    return a + b


def subtract(a, b):
    return a - b


class Calculator:
    def __init__(self):
        self.history = []

    def compute(self, a, b):
        result = add(a, b)
        self.history.append(result)
        return result