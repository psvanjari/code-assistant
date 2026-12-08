from calculator import Calculator, subtract


def run():
    calc = Calculator()
    result = calc.compute(3, 4)
    difference = subtract(10, result)
    return difference


if __name__ == "__main__":
    print(run())