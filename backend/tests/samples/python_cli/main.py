import sys

from expenses.report import monthly_total
from expenses.storage import add_expense, find_by_category


def main():
    command = sys.argv[1]
    if command == "add":
        add_expense(sys.argv[2], float(sys.argv[3]))
    elif command == "total":
        print(monthly_total(sys.argv[2]))
    elif command == "find":
        print(find_by_category(sys.argv[2]))


if __name__ == "__main__":
    main()
