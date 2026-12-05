from desk.access import Denied
from desk.policy import require_tool
from desk.scenario import FIELDS


def check(destination, fields):
    try:
        require_tool("staging", "staging-worker",
                     destination, 3, fields)
        return "allowed"
    except Denied as error:
        return str(error)


if __name__ == "__main__":
    print(check("test-desk", FIELDS))
    print(check("internal-desk", FIELDS))
    print(check("test-desk", dict(FIELDS, attachment="x")))
